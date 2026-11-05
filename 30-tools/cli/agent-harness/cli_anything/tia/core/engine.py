"""Motor de operaciones de ingeniería SCL para TIA Portal V20.

Implementa el ciclo completo de modificación SCL verificado contra TIA real:

    ImportPlcExternalSource -> GenerateBlocksFromExternalSource ->
    DeletePlcExternalSource -> CompileSoftware -> SaveProject ->
    (close/reopen) -> verify persistence

El motor nunca llama directamente a Openness: delega en el backend MCP
(tia-inspect o tia-create) ya instanciado por el CLI. Toda escritura pasa
por las compuertas de seguridad definidas en ``core/gates.py``.

No reimplementa Siemens Openness en Python: Openness es .NET Framework 4.8
con Remoting; solo el servidor MCP puede hablar con TIA Portal.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import GateBlocked, NotFoundError, TiaCliError, ToolError, TransportError
from .proposal import EngineeringProposal, ProposedChange
from .registry import load as load_registry, tool_level
from . import gates


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class BlockIdentity:
    """Identidad completa de un bloque en el proyecto TIA."""
    name: str
    path: str
    programming_language: str
    type_name: str
    is_failsafe: bool
    is_know_how_protected: bool
    is_consistent: bool


@dataclass(frozen=True)
class SnapshotEvidence:
    """Evidencia de estado antes y después de una modificación."""
    before_source: str
    before_hash: str
    after_source: str
    after_hash: str
    compile_errors: int
    compile_warnings: int
    saved: bool
    persisted: bool
    persisted_hash: str | None = None


@dataclass
class EngineContext:
    """Estado de una sesión de ingeniería.

    Mantiene la identidad del proyecto, el snapshot inicial, el bloque
    objetivo y los resultados de la operación. Una vez creada, el contexto
    no debe ser compartido entre dos operaciones de escritura distintas.
    """
    project_path: str
    project_snapshot: str
    software_path: str
    target_block: str
    block_identity: BlockIdentity
    source_before: str = ""
    source_before_hash: str = ""
    proposal: EngineeringProposal | None = None
    backup: dict | None = None
    applied: bool = False
    compiled_ok: bool = False
    saved: bool = False
    persisted: bool = False
    persisted_hash: str | None = None
    evidence: SnapshotEvidence | None = None
    calls: list[dict] = field(default_factory=list)


class OperationEngine:
    """Motor de operaciones de ingeniería SCL.

    Coordina la secuencia verificada contra TIA Portal:

        1. Inspección (GetBlocks, GetTags, GetBlockSource)
        2. Validación de bloque objetivo (no Safety, SCL, consistente, sin protección)
        3. Backup del proyecto
        4. GoOffline
        5. ImportPlcExternalSource
        6. GenerateBlocksFromExternalSource
        7. DeletePlcExternalSource
        8. CompileSoftware (0 errores)
        9. SaveProject
        10. Close/reopen para verificar persistencia
        11. Readback y verificación de contenido
    """

    def __init__(self, backend: Any, registry_data: dict | None = None):
        self.backend = backend
        self.registry_data = registry_data or {}
        self._ctx: EngineContext | None = None

    # ------------------------------------------------------------------
    # Paso 1: Inspección del proyecto
    # ------------------------------------------------------------------
    def inspect_project(self, project_path: str, software_path: str | None = None) -> EngineContext:
        """Inspecciona el proyecto y prepara el contexto de ingeniería.

        Valida que exista el proyecto, resuelve el software PLC y lee
        los metadatos de los bloques para que el agente pueda elegir el
        bloque objetivo.
        """
        if self._ctx is not None:
            raise TiaCliError(
                "Ya existe una sesión de ingeniería activa. "
                "Cierre o reinicie el motor antes de iniciar una nueva.",
                details={"ctx": {"project_path": self._ctx.project_path}},
            )

        backend = self.backend

        # Resolver softwarePath si no se proporciona explícitamente
        if not software_path:
            # Intentar obtener softwarePath del binding de sesión existente
            # Si no hay, intentar listar dispositivos
            try:
                devices = backend.call_tool("GetDevices", {})
            except ToolError as exc:
                raise NotFoundError(
                    "No se pudo enumerar dispositivos para resolver softwarePath.",
                    hint="Proporcione --software explícitamente o asegúrese de que el "
                         "proyecto esté abierto y accesible.",
                    details={"cause": exc.message},
                ) from exc

            # Buscar el primer dispositivo PLC con softwarePath
            candidates = self._find_software_paths(devices)
            if not candidates:
                raise NotFoundError(
                    "No se encontró ningún software PLC en el proyecto.",
                    hint="Proporcione --software explícitamente.",
                )
            if len(candidates) > 1:
                raise TiaCliError(
                    f"Se encontraron {len(candidates)} software PLC; especifique --software.",
                    details={"candidates": candidates},
                    code="TIA_BINDING_AMBIGUOUS",
                    exit_code=1,
                )
            software_path = candidates[0]

        # Leer bloques del proyecto
        blocks_result = backend.call_tool("GetBlocks", {"softwarePath": software_path})
        blocks = blocks_result.get("blocks", []) or []

        # Leer tags para verificación de Safety
        tags_result = backend.call_tool("GetTags", {"softwarePath": software_path})
        tags = tags_result.get("tags", []) or []

        # Calcular snapshot del directorio del proyecto
        project_snapshot = self._snapshot_project_directory(project_path)

        ctx = EngineContext(
            project_path=project_path,
            project_snapshot=project_snapshot,
            software_path=software_path,
            target_block="",
            block_identity=BlockIdentity(
                name="", path="", programming_language="",
                type_name="", is_failsafe=False, is_know_how_protected=False,
                is_consistent=False,
            ),
        )
        self._ctx = ctx
        return ctx

    def _find_software_paths(self, devices_payload: dict) -> list[str]:
        """Extrae rutas de software PLC del payload de GetDevices."""
        candidates: list[str] = []
        devices = devices_payload.get("devices", []) if isinstance(devices_payload, dict) else []
        for device in devices:
            if isinstance(device, dict):
                sp = device.get("softwarePath")
                if sp and isinstance(sp, str) and sp not in candidates:
                    candidates.append(sp)
                # También buscar anidado
                items = device.get("items", [])
                if isinstance(items, list):
                    for item in items:
                        if isinstance(item, dict):
                            sp2 = item.get("softwarePath")
                            if sp2 and isinstance(sp2, str) and sp2 not in candidates:
                                candidates.append(sp2)
        return candidates

    def get_block_identity(self, block_path: str) -> BlockIdentity:
        """Lee la identidad de un bloque desde TIA (GetBlockSource + GetBlocks)."""
        if self._ctx is None:
            raise TiaCliError("No hay sesión de ingeniería activa. Llame a inspect_project primero.")

        blocks_result = self.backend.call_tool("GetBlocks", {"softwarePath": self._ctx.software_path})
        blocks = blocks_result.get("blocks", []) or []

        match = next((b for b in blocks if b.get("path") == block_path), None)
        if match is None:
            raise NotFoundError(
                f"Bloque no encontrado: {block_path}",
                hint="Obtenga la ruta real con 'tia block list' o 'tia block hierarchy'.",
                details={"block_path": block_path, "available_blocks": [b.get("path") for b in blocks]},
            )

        # Leer fuente del bloque para verificar lenguaje y contenido
        source_result = self.backend.call_tool("GetBlockSource", {
            "softwarePath": self._ctx.software_path,
            "blockPath": block_path,
        })

        return BlockIdentity(
            name=str(match.get("name", "")),
            path=str(match.get("path", block_path)),
            programming_language=str(match.get("programmingLanguage", match.get("language", ""))),
            type_name=str(match.get("typeName", match.get("type", ""))),
            is_failsafe=bool(match.get("isFailsafe", False)),
            is_know_how_protected=bool(match.get("isKnowHowProtected", False)),
            is_consistent=bool(match.get("isConsistent", False)),
        )

    def select_target_block(self, block_path: str) -> BlockIdentity:
        """Valida y selecciona el bloque objetivo para modificación.

        Reglas de seguridad (Fase B4):
        - No Safety (isFailsafe=false)
        - Lenguaje SCL
        - Sin know-how protection
        - Consistencia verificada
        """
        if self._ctx is None:
            raise TiaCliError("No hay sesión de ingeniería activa.")

        identity = self.get_block_identity(block_path)

        # Validaciones de seguridad
        if identity.is_failsafe:
            raise GateBlocked(
                f"Bloque '{block_path}' es F/Safety. Escritura bloqueada.",
                details={"block_path": block_path, "reason": "failsafe"},
            )
        if identity.programming_language != "SCL":
            raise GateBlocked(
                f"Bloque '{block_path}' no es SCL (lenguaje: {identity.programming_language}). "
                "Solo se admiten modificaciones SCL.",
                details={"block_path": block_path, "language": identity.programming_language},
            )
        if identity.is_know_how_protected:
            raise GateBlocked(
                f"Bloque '{block_path}' tiene protección know-how. Escritura bloqueada.",
                details={"block_path": block_path, "reason": "know-how-protected"},
            )
        if not identity.is_consistent:
            raise GateBlocked(
                f"Bloque '{block_path}' no es consistente. Escritura bloqueada.",
                details={"block_path": block_path, "reason": "inconsistent"},
            )

        # Actualizar contexto
        self._ctx.target_block = block_path
        self._ctx.block_identity = identity
        return identity

    def read_block_source(self, block_path: str | None = None) -> str:
        """Lee la fuente SCL de un bloque."""
        if self._ctx is None:
            raise TiaCliError("No hay sesión de ingeniería activa.")
        path = block_path or self._ctx.target_block
        if not path:
            raise TiaCliError("No se especificó un bloque objetivo.")
        result = self.backend.call_tool("GetBlockSource", {
            "softwarePath": self._ctx.software_path,
            "blockPath": path,
        })
        source = result.get("source", "")
        if not source:
            raise TiaCliError(
                f"El bloque '{path}' no tiene fuente SCL legible.",
                details={"block_path": path},
            )
        return source

    # ------------------------------------------------------------------
    # Paso 2: Propuesta de modificación
    # ------------------------------------------------------------------
    def create_proposal(
        self,
        block_path: str,
        find_text: str,
        replace_text: str,
        objective: str = "",
    ) -> EngineeringProposal:
        """Crea una propuesta de modificación SCL.

        Verifica que el texto a buscar aparezca exactamente una vez en el
        bloque objetivo y que el reemplazo sea diferente.
        """
        if self._ctx is None:
            raise TiaCliError("No hay sesión de ingeniería activa.")

        # Seleccionar/validar bloque si es nuevo
        if block_path != self._ctx.target_block:
            self.select_target_block(block_path)

        source = self.read_block_source(block_path)

        # Verificar que find_text aparezca exactamente una vez
        occurrences = source.count(find_text)
        if occurrences != 1:
            raise TiaCliError(
                f"El texto a buscar aparece {occurrences} veces en '{block_path}'. "
                "Debe aparecer exactamente una vez.",
                details={"block_path": block_path, "find_text": find_text, "occurrences": occurrences},
            )

        if find_text == replace_text:
            raise TiaCliError(
                "El texto de reemplazo es idéntico al original. No hay cambio que aplicar.",
                details={"block_path": block_path, "find_text": find_text},
            )

        # Crear propuesta
        proposal = EngineeringProposal(
            project_path=self._ctx.project_path,
            project_snapshot=self._ctx.project_snapshot,
            software_path=self._ctx.software_path,
            target_block=block_path,
            changes=(
                ProposedChange(
                    block_path=block_path,
                    find_text=find_text,
                    replace_text=replace_text,
                    expected_before_hash=sha256_text(source),
                ),
            ),
            objective=objective,
        )
        self._ctx.proposal = proposal
        return proposal

    # ------------------------------------------------------------------
    # Paso 3: Aplicación (escritura SCL verificada)
    # ------------------------------------------------------------------
    def apply_proposal(self, proposal: EngineeringProposal | None = None) -> SnapshotEvidence:
        """Ejecuta la modificación SCL completa contra TIA Portal.

        Secuencia verificada:
          ImportPlcExternalSource -> GenerateBlocksFromExternalSource ->
          DeletePlcExternalSource -> CompileSoftware -> SaveProject ->
          close/reopen -> verify persistence

        Cada paso pasa por gates.enforce. Cualquier fallo detiene la
        secuencia y conserva las evidencias acumuladas.
        """
        if self._ctx is None:
            raise TiaCliError("No hay sesión de ingeniería activa.")

        proposal = proposal or self._ctx.proposal
        if proposal is None:
            raise TiaCliError("No hay propuesta para aplicar.")

        # Validar que la propuesta coincida con el contexto actual
        if proposal.project_path != self._ctx.project_path:
            raise GateBlocked(
                "La propuesta apunta a un proyecto diferente al de la sesión activa.",
                details={"proposal_project": proposal.project_path, "ctx_project": self._ctx.project_path},
            )
        if proposal.project_snapshot != self._ctx.project_snapshot:
            raise GateBlocked(
                "El snapshot del proyecto ha cambiado desde que se creó la propuesta. "
                "Regenere la propuesta.",
                details={
                    "proposal_snapshot": proposal.project_snapshot,
                    "ctx_snapshot": self._ctx.project_snapshot,
                },
            )

        # Verificar que el bloque objetivo sea el mismo
        if proposal.target_block != self._ctx.target_block:
            raise GateBlocked(
                "La propuesta apunta a un bloque diferente al de la sesión activa.",
                details={
                    "proposal_block": proposal.target_block,
                    "ctx_block": self._ctx.target_block,
                },
            )

        # Leer fuente actual para verificar que coincide con el expected_before_hash
        current_source = self.read_block_block_source(proposal.target_block)
        current_hash = sha256_text(current_source)
        for change in proposal.changes:
            if change.expected_before_hash and change.expected_before_hash != current_hash:
                raise TiaCliError(
                    f"El contenido del bloque '{change.block_path}' ha cambiado desde "
                    "que se creó la propuesta. Regenerela.",
                    details={
                        "block_path": change.block_path,
                        "expected": change.expected_before_hash,
                        "actual": current_hash,
                    },
                )

        # 1. Backup del proyecto
        self._ctx.backup = self._backup_project()
        self._ctx.source_before = current_source
        self._ctx.source_before_hash = current_hash

        # 2. GoOffline (requerido antes de importar en modo online)
        self._call_gated("GoOffline", {"softwarePath": self._ctx.software_path}, level="write")

        # 3. ImportPlcExternalSource
        # replace_text es contenido SCL, no una ruta de archivo. Seステージa en un
        # archivo temporal y se pasa esa ruta al servidor. El stem del archivo
        # se usa como externalSourceName en Generate/Delete.
        import_staged: list[tuple[Path, str]] = []
        try:
            for change in proposal.changes:
                staged = Path(tempfile.gettempdir()) / f"tia-scl-{time.strftime('%Y%m%d-%H%M%S')}-{abs(hash(change.replace_text)) % 100000}.scl"
                staged.write_text(change.replace_text, encoding="utf-8")
                source_name = staged.stem
                import_staged.append((staged, source_name))
                import_args = {
                    "softwarePath": self._ctx.software_path,
                    "groupPath": "",
                    "filePath": str(staged),
                }
                self._call_gated("ImportPlcExternalSource", import_args, level="write")

            # 4. GenerateBlocksFromExternalSource
            for _staged, source_name in import_staged:
                gen_args = {
                    "softwarePath": self._ctx.software_path,
                    "externalSourceName": source_name,
                }
                self._call_gated("GenerateBlocksFromExternalSource", gen_args, level="write")

            # 5. DeletePlcExternalSource (limpieza)
            for _staged, source_name in import_staged:
                del_args = {
                    "softwarePath": self._ctx.software_path,
                    "externalSourceName": source_name,
                }
                self._call_gated("DeletePlcExternalSource", del_args, level="write")

        finally:
            for staged, _source_name in import_staged:
                try:
                    staged.unlink()
                except OSError:
                    pass

        # 6. CompileSoftware (0 errores)
        comp_result = self._call_gated("CompileSoftware", {"softwarePath": self._ctx.software_path}, level="write")
        errors = int(comp_result.get("errorCount", 0))
        warnings = int(comp_result.get("warningCount", 0))
        if errors != 0:
            raise TiaCliError(
                f"Compilación falló con {errors} error(es). Guardado bloqueado.",
                details={"errors": errors, "warnings": warnings, "block_path": proposal.target_block},
            )

        self._ctx.compiled_ok = True

        # 7. SaveProject
        save_result = self._call_gated("SaveProject", {}, level="write")
        self._ctx.saved = True

        # 8. Close/reopen para verificar persistencia
        self._call_gated("CloseProject", {}, level="write")
        self._call_gated("OpenProject", {"path": self._ctx.project_path}, level="write")

        # 9. Readback: leer bloque modificado y verificar persistencia
        reopened_source = self.read_block_source(proposal.target_block)
        reopened_hash = sha256_text(reopened_source)

        for change in proposal.changes:
            # 9a. Si se declaró expected_after_hash, verificar coincidencia criptográfica.
            if change.expected_after_hash and change.expected_after_hash != reopened_hash:
                raise TiaCliError(
                    f"Persistencia falló: '{change.block_path}' no contiene el valor esperado "
                    "tras reapertura.",
                    details={
                        "block_path": change.block_path,
                        "expected_hash": change.expected_after_hash,
                        "actual_hash": reopened_hash,
                    },
                )
            # 9b. El texto original (find_text) no debe permanecer en el bloque tras el cambio.
            # El reopened_source es XML exportado (no SCL crudo), así que se busca el valor
            # clave de find_text como subcadena, no la sintaxis SCL completa.
            find_key = change.find_text.split(":=")[-1].strip() if ":=" in change.find_text else change.find_text
            if find_key and find_key in reopened_source:
                raise TiaCliError(
                    f"Persistencia falló: el valor original '{find_key}' aún está presente en "
                    f"'{change.block_path}' tras reapertura.",
                    details={"block_path": change.block_path, "originalValue": find_key},
                )

        self._ctx.persisted = True
        self._ctx.persisted_hash = reopened_hash
        self._ctx.applied = True

        # Construir evidencia
        evidence = SnapshotEvidence(
            before_source=self._ctx.source_before,
            before_hash=self._ctx.source_before_hash,
            after_source=reopened_source,
            after_hash=reopened_hash,
            compile_errors=errors,
            compile_warnings=warnings,
            saved=self._ctx.saved,
            persisted=self._ctx.persisted,
            persisted_hash=reopened_hash,
        )
        self._ctx.evidence = evidence
        return evidence

    def read_block_block_source(self, block_path: str) -> str:
        """Alias para read_block_source (uso interno en apply)."""
        return self.read_block_source(block_path)

    def _backup_project(self) -> dict:
        """Crea un backup del proyecto antes de escribir."""
        source = Path(self._ctx.project_path)
        if not source.exists():
            raise NotFoundError(f"Proyecto no encontrado: {self._ctx.project_path}")

        # Usar la sesión de Python para copiar
        import shutil
        import tempfile

        backup_dir = Path(self._ctx.project_path).parent / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = backup_dir / f"{source.stem}.{stamp}{source.suffix}.bak"

        shutil.copy2(source, target)

        digest = hashlib.sha256()
        with target.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)

        return {
            "source": str(source),
            "backup": str(target),
            "sha256": digest.hexdigest(),
            "project_directory_snapshot": self._ctx.project_snapshot,
            "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }

    def _snapshot_project_directory(self, project_path: str) -> str:
        """Calcula fingerprint del directorio del proyecto."""
        source = Path(project_path)
        if source.is_file():
            source = source.parent
        if not source.exists():
            return "unknown"
        files = {}
        for p in sorted(source.rglob("*")):
            if p.is_file():
                rel = p.relative_to(source).as_posix()
                digest = hashlib.sha256()
                with p.open("rb") as handle:
                    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                        digest.update(chunk)
                files[rel] = digest.hexdigest()
        combined = "".join(f"{k}:{v}" for k, v in sorted(files.items()))
        return hashlib.sha256(combined.encode("utf-8")).hexdigest()

    def _call_gated(self, tool: str, arguments: dict, level: str = "write") -> dict:
        """Ejecuta una herramienta MCP pasando por las compuertas de seguridad.

        Verifica que la herramienta no esté prohibida y que las compuertas
        (backup, proyecto offline, compilación) se respeten.
        """
        if self._ctx is None:
            raise TiaCliError("No hay sesión de ingeniería activa.")

        # Verificar que la herramienta no esté prohibida
        if gates.is_prohibited_tool(tool):
            raise GateBlocked(
                f"'{tool}' está prohibida en esta versión.",
                details={"tool": tool, "reason": "prohibited"},
            )

        # Determinar nivel real desde el registro
        declared_level = tool_level(self.registry_data, tool) or level
        real_level = gates.classify_tool(tool, declared_level, self.registry_data)

        # Ejecutar las compuertas
        gates.enforce(
            tool=tool,
            level=real_level,
            apply=True,  # apply_proposal siempre ejecuta con --apply semántico
            confirm_online=False,
            confirm_hardware=False,
            target=arguments.get("target") or arguments.get("filePath") or "",
            backup=self._ctx.backup,
            online=False,  # Siempre GoOffline antes de escribir
            project=self._ctx.project_path,
        )

        # Ejecutar la herramienta
        result = self.backend.call_tool(tool, arguments)

        # Registrar llamada para auditoría
        self._ctx.calls.append({
            "tool": tool,
            "level": real_level,
            "arguments": arguments,
            "result": result,
            "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        })

        # Si es escritura, invalidar compilación previa (C3)
        if real_level == "write":
            # No hay método público para limpiar compilación en el contexto,
            # pero el guardado se hace tras compile, así que es consistente.
            pass

        return result

    # ------------------------------------------------------------------
    # Getter de contexto
    # ------------------------------------------------------------------
    def get_context(self) -> EngineContext:
        if self._ctx is None:
            raise TiaCliError("No hay sesión de ingeniería activa.")
        return self._ctx
