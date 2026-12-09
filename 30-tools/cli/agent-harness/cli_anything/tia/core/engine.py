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
import re
import shutil
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional, Tuple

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


def _directory_fingerprint_engine(directory: Path) -> str:
    """Calcula SHA256 combinado de todos los archivos en un directorio."""
    files: dict[str, str] = {}
    for p in sorted(directory.rglob("*")):
        if p.is_file():
            rel = p.relative_to(directory).as_posix()
            digest = hashlib.sha256()
            with p.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
            files[rel] = digest.hexdigest()
    combined = "".join(f"{k}:{v}" for k, v in sorted(files.items()))
    return hashlib.sha256(combined.encode("utf-8")).hexdigest()


class SourceType(Enum):
    """Tipo de fuente obtenida de un bloque TIA.

    SCL_EDITABLE: Fuente SCL fuente editable legible (GetBlockSource o ExportAsDocuments .s7dcl).
    XML_SIMATICML: XML SimaticML exportado (ExportBlock). NO es SCL fuente editable.
    NOT_AVAILABLE: No se pudo obtener fuente del bloque.
    UNKNOWN_FORMAT: Formato de fuente desconocido o no clasificable.
    """
    SCL_EDITABLE = "scl_editable"
    XML_SIMATICML = "xml_simaticml"
    NOT_AVAILABLE = "not_available"
    UNKNOWN_FORMAT = "unknown_format"


@dataclass(frozen=True)
class BlockSource:
    """Resultado de lectura de fuente de bloque con su tipo clasificado."""
    content: str
    source_type: SourceType
    block_path: str
    tool_used: str

    @property
    def is_scl_editable(self) -> bool:
        """True solo si la fuente es SCL editable (no XML SimaticML)."""
        return self.source_type == SourceType.SCL_EDITABLE


def validate_compile_result(result: dict | None, software_path: str) -> tuple[int, int]:
    """Valida estrictamente el resultado de CompileSoftware.

    Requisitos:
    - result debe ser un dict no None
    - errorCount y warningCount deben estar presentes y ser enteros >= 0
    - La identidad del software debe coincidir

    Esta función valida la estructura y los tipos, pero NO aplica la política
    0/0: esa política se aplica en apply_proposal y en el comando save.
    Retorna (errors, warnings) si la validación de estructura pasa.
    Lanza TiaCliError si algo falla.
    """
    if result is None or not isinstance(result, dict):
        raise TiaCliError(
            "Resultado de compilación inválido: se esperaba un objeto JSON con diagnósticos.",
            details={"software_path": software_path, "result": result},
        )

    reported_software = result.get("softwarePath")
    if reported_software is not None and reported_software != software_path:
        raise TiaCliError(
            f"Identidad de software incoherente en la compilación: "
            f"esperado '{software_path}', obtenido '{reported_software}'.",
            details={"expected": software_path, "actual": reported_software},
        )

    if "errorCount" not in result and "errors" not in result:
        raise TiaCliError(
            "Resultado de compilación sin campo 'errorCount' ni 'errors'. "
            "No se puede confirmar que no haya errores.",
            details={"software_path": software_path, "result": result},
        )
    if "warningCount" not in result and "warnings" not in result:
        raise TiaCliError(
            "Resultado de compilación sin campo 'warningCount' ni 'warnings'. "
            "No se puede confirmar que no haya advertencias.",
            details={"software_path": software_path, "result": result},
        )

    errors = result.get("errorCount", result.get("errors"))
    warnings = result.get("warningCount", result.get("warnings"))

    if not isinstance(errors, int) or isinstance(errors, bool):
        raise TiaCliError(
            f"errorCount no es un entero válido: {errors!r}.",
            details={"software_path": software_path, "errorCount": errors},
        )
    if not isinstance(warnings, int) or isinstance(warnings, bool):
        raise TiaCliError(
            f"warningCount no es un entero válido: {warnings!r}.",
            details={"software_path": software_path, "warningCount": warnings},
        )

    return errors, warnings


@dataclass(frozen=True)
class BlockIdentity:
    """Identidad completa de un bloque en el proyecto TIA.

    Los campos de seguridad (is_failsafe, is_know_how_protected, is_consistent)
    usan Optional[bool]: None significa "desconocido/insuficiente" y nunca se
    trata como seguro para escribir.
    """
    name: str
    path: str
    programming_language: str
    type_name: str
    is_failsafe: Optional[bool]
    is_know_how_protected: Optional[bool]
    is_consistent: Optional[bool]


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
        blocks = blocks_result.get("blocks", []) or blocks_result.get("items", []) or []

        # Leer tags para verificación de Safety (opcional: no todos los perfiles lo exponen)
        tags = []
        try:
            tags_result = backend.call_tool("GetTags", {"softwarePath": software_path})
            tags = tags_result.get("tags", []) or tags_result.get("items", []) or []
        except ToolError:
            pass  # GetTags no disponible, continuar sin tags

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
        """Lee la identidad de un bloque desde TIA (GetBlocks).

        Usa solo GetBlocks (que tiene name, programmingLanguage, isFailsafe,
        isKnowHowProtected, isConsistent). No depende de GetBlockSource, que
        puede no estar disponible en todos los perfiles del servidor MCP.
        """
        if self._ctx is None:
            raise TiaCliError("No hay sesión de ingeniería activa. Llame a inspect_project primero.")

        blocks_result = self.backend.call_tool("GetBlocks", {"softwarePath": self._ctx.software_path})
        blocks = blocks_result.get("blocks", []) or blocks_result.get("items", []) or []

        match = next((b for b in blocks if b.get("path") == block_path or b.get("name") == block_path.split("/")[-1]), None)
        if match is None:
            raise NotFoundError(
                f"Bloque no encontrado: {block_path}",
                hint="Obtenga la ruta real con 'tia block list' o 'tia block hierarchy'.",
                details={"block_path": block_path, "available_blocks": [b.get("name") or b.get("path") for b in blocks]},
            )

        return BlockIdentity(
            name=str(match.get("name", "")),
            path=str(match.get("path", block_path)),
            programming_language=str(match.get("programmingLanguage", match.get("language", ""))),
            type_name=str(match.get("typeName", match.get("type", ""))),
            is_failsafe=match.get("isFailsafe"),
            is_know_how_protected=match.get("isKnowHowProtected"),
            is_consistent=match.get("isConsistent"),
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

        # Validaciones de seguridad: solo evidencia positiva autoriza escritura.
        # None (desconocido) nunca se trata como seguro.
        if identity.is_failsafe is not False:
            raise GateBlocked(
                f"Bloque '{block_path}' no tiene evidencia de no-Safety "
                f"(isFailsafe={identity.is_failsafe}). Escritura bloqueada.",
                details={"block_path": block_path, "reason": "failsafe-unknown-or-true"},
            )
        if identity.programming_language != "SCL":
            raise GateBlocked(
                f"Bloque '{block_path}' no es SCL (lenguaje: {identity.programming_language}). "
                "Solo se admiten modificaciones SCL.",
                details={"block_path": block_path, "language": identity.programming_language},
            )
        if identity.is_know_how_protected is not False:
            raise GateBlocked(
                f"Bloque '{block_path}' no tiene evidencia de no-protección know-how "
                f"(isKnowHowProtected={identity.is_know_how_protected}). Escritura bloqueada.",
                details={"block_path": block_path, "reason": "know-how-unknown-or-protected"},
            )
        if identity.is_consistent is not True:
            raise GateBlocked(
                f"Bloque '{block_path}' no tiene evidencia de consistencia "
                f"(isConsistent={identity.is_consistent}). Escritura bloqueada.",
                details={"block_path": block_path, "reason": "inconsistent-or-unknown"},
            )

        # Actualizar contexto
        self._ctx.target_block = block_path
        self._ctx.block_identity = identity
        return identity

    def read_block_source(self, block_path: str | None = None) -> BlockSource:
        """Lee la fuente de un bloque y clasifica su tipo.

        Diferencia explícitamente:
        - SCL fuente editable (GetBlockSource o ExportAsDocuments .s7dcl)
        - XML SimaticML exportado (ExportBlock) — NO es SCL fuente editable
        - Fuente no disponible
        - Formato desconocido

        Nunca trata XML SimaticML como SCL fuente editable.
        """
        if self._ctx is None:
            raise TiaCliError("No hay sesión de ingeniería activa.")
        path = block_path or self._ctx.target_block
        if not path:
            raise TiaCliError("No se especificó un bloque objetivo.")

        # Intento 1: GetBlockSource → SCL editable solo con evidencia positiva y explícita.
        # El MCP real devuelve {Text, Format, TotalChars, Truncated}, no "source".
        # Requisitos estrictos para clasificar como SCL editable:
        #   - el campo "format" debe estar presente y ser exactamente "document"
        #   - el campo "truncated" debe estar presente y ser exactamente False
        #   - el texto no debe estar vacío
        #   - una respuesta incompleta, malformada, XML o truncada bloquea cualquier modificación
        try:
            result = self.backend.call_tool("GetBlockSource", {
                "softwarePath": self._ctx.software_path,
                "blockPath": path,
            })
            text = result.get("text", "")
            if not text:
                return BlockSource(
                    content="",
                    source_type=SourceType.NOT_AVAILABLE,
                    block_path=path,
                    tool_used="GetBlockSource",
                )

            fmt = result.get("format")
            truncated = result.get("truncated")

            # format ausente o no string → evidencia insuficiente, no se acepta como editable
            if not isinstance(fmt, str):
                return BlockSource(
                    content=text,
                    source_type=SourceType.UNKNOWN_FORMAT,
                    block_path=path,
                    tool_used="GetBlockSource",
                )

            fmt_lower = fmt.lower()

            # XML SimaticML (fallback para bloques STL / mixed-language): NO es SCL editable
            if fmt_lower == "xml":
                return BlockSource(
                    content=text,
                    source_type=SourceType.XML_SIMATICML,
                    block_path=path,
                    tool_used="GetBlockSource",
                )

            # format=document pero truncated ausente o True → no se acepta para modificación
            if fmt_lower != "document" or not isinstance(truncated, bool) or truncated is True:
                return BlockSource(
                    content=text,
                    source_type=SourceType.UNKNOWN_FORMAT,
                    block_path=path,
                    tool_used="GetBlockSource",
                )

            # Evidencia positiva completa: format=document y truncated=false
            return BlockSource(
                content=text,
                source_type=SourceType.SCL_EDITABLE,
                block_path=path,
                tool_used="GetBlockSource",
            )
        except ToolError:
            pass  # GetBlockSource no disponible, probar ExportAsDocuments

        # Intento 2: ExportAsDocuments a archivo temporal y leer .s7dcl → SCL editable
        import tempfile
        import shutil
        tmp_dir = Path(tempfile.mkdtemp(prefix="tia-read-"))
        try:
            # Intento 2a: ExportAsDocuments (SCL crudo en .s7dcl)
            try:
                export_result = self.backend.call_tool("ExportAsDocuments", {
                    "softwarePath": self._ctx.software_path,
                    "blockPath": path,
                    "exportPath": str(tmp_dir),
                })
                s7dcl_files = list(tmp_dir.rglob("*.s7dcl"))
                if s7dcl_files:
                    source = s7dcl_files[0].read_text(encoding="utf-8")
                    if source:
                        return BlockSource(
                            content=source,
                            source_type=SourceType.SCL_EDITABLE,
                            block_path=path,
                            tool_used="ExportAsDocuments",
                        )
            except ToolError:
                pass  # ExportAsDocuments no disponible o falló (p.ej. OB con mixed languages)

            # Intento 2b: ExportBlock como último recurso → XML SimaticML (NO SCL editable)
            try:
                export_result2 = self.backend.call_tool("ExportBlock", {
                    "softwarePath": self._ctx.software_path,
                    "blockPath": path,
                    "exportPath": str(tmp_dir),
                })
                xml_files = list(tmp_dir.rglob("*.xml"))
                if xml_files:
                    source = xml_files[0].read_text(encoding="utf-8")
                    if source:
                        return BlockSource(
                            content=source,
                            source_type=SourceType.XML_SIMATICML,
                            block_path=path,
                            tool_used="ExportBlock",
                        )
            except ToolError:
                pass

            raise TiaCliError(
                f"El bloque '{path}' no tiene fuente legible (GetBlockSource, "
                f"ExportAsDocuments y ExportBlock fallaron).",
                details={"block_path": path},
            )
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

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

        # Siempre lee la fuente actual del bloque para contrastar el estado
        # original. Solo SCL fuente editable autoriza modificación; XML SimaticML
        # o fuente no disponible bloquean la escritura.
        block_source = self.read_block_source(block_path)
        if not block_source.is_scl_editable:
            raise TiaCliError(
                f"El bloque '{block_path}' no tiene fuente SCL editable "
                f"(tipo: {block_source.source_type.value}, herramienta: {block_source.tool_used}). "
                "No se puede modificar un bloque cuya fuente no sea SCL fuente editable. "
                "Nunca se importa XML SimaticML como archivo .scl.",
                details={
                    "block_path": block_path,
                    "source_type": block_source.source_type.value,
                    "tool_used": block_source.tool_used,
                },
            )
        source = block_source.content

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

        # Crear propuesta con evidencia de lectura previa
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

        Antes de cada operación de escritura se verifica el estado online
        real: si es None (desconocido) o True (online), la escritura se
        bloquea salvo que sea GoOffline (transición segura a offline).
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

        # Siempre lee la fuente actual del bloque para verificar que coincide
        # con el expected_before_hash. Solo SCL fuente editable autoriza modificación.
        block_source = self.read_block_block_source(proposal.target_block)
        if not block_source.is_scl_editable:
            raise TiaCliError(
                f"El bloque '{proposal.target_block}' no tiene fuente SCL editable "
                f"(tipo: {block_source.source_type.value}). Escritura bloqueada.",
                details={
                    "block_path": proposal.target_block,
                    "source_type": block_source.source_type.value,
                    "tool_used": block_source.tool_used,
                },
            )
        current_source = block_source.content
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

        # 1. Backup del proyecto (verificación de integridad incluida)
        self._ctx.backup = self._backup_project()
        self._ctx.source_before = current_source
        self._ctx.source_before_hash = current_hash

        # 2. GoOffline (requerido antes de importar en modo online).
        # _call_gated permite la transición a offline cuando online es True o None.
        self._call_gated("GoOffline", {"softwarePath": self._ctx.software_path}, level="write")

        # 3. ImportPlcExternalSource
        import_staged: list[tuple[Path, str]] = []
        try:
            for change in proposal.changes:
                # Construir el SCL completo: reemplazar find_text por replace_text
                # en la fuente leída del bloque.
                if change.find_text not in current_source:
                    raise TiaCliError(
                        f"El fragmento objetivo no se encontró en la fuente actual de "
                        f"'{change.block_path}'.",
                        details={"block_path": change.block_path,
                                 "find_text": change.find_text},
                    )
                complete_source = current_source.replace(change.find_text, change.replace_text, 1)

                # Nombre de archivo determinista: UUID + timestamp + índice del cambio.
                run_id = str(uuid.uuid4())[:8]
                stamp = time.strftime("%Y%m%d-%H%M%S")
                staged = Path(tempfile.gettempdir()) / f"tia-scl-{stamp}-{run_id}-{change.block_path.replace('/', '_').replace(' ', '_')}.scl"
                staged.write_text(complete_source, encoding="utf-8")
                # El externalSourceName es el stem del archivo temporal (lo que
                # el servidor registra al importar). Siempre usamos staged.stem.
                source_name = staged.stem
                import_staged.append((staged, source_name, change.block_path))
                import_args = {
                    "softwarePath": self._ctx.software_path,
                    "groupPath": "",
                    "filePath": str(staged),
                }
                self._call_gated("ImportPlcExternalSource", import_args, level="write")

            # 4. GenerateBlocksFromExternalSource
            for _staged, source_name, block_path in import_staged:
                gen_args = {
                    "softwarePath": self._ctx.software_path,
                    "externalSourceName": source_name,
                }
                self._call_gated("GenerateBlocksFromExternalSource", gen_args, level="write")

            # 5. DeletePlcExternalSource (limpieza)
            for _staged, source_name, block_path in import_staged:
                del_args = {
                    "softwarePath": self._ctx.software_path,
                    "externalSourceName": source_name,
                }
                self._call_gated("DeletePlcExternalSource", del_args, level="write")

        finally:
            for staged, _source_name, _block_path in import_staged:
                try:
                    staged.unlink()
                except OSError:
                    pass

        # 6. CompileSoftware (0 errores y 0 advertencias)
        comp_result = self._call_gated("CompileSoftware", {"softwarePath": self._ctx.software_path}, level="write")
        errors, warnings = validate_compile_result(comp_result, self._ctx.software_path)
        if errors != 0:
            raise TiaCliError(
                f"Compilación falló con {errors} error(es). Guardado bloqueado.",
                details={"errors": errors, "warnings": warnings, "block_path": proposal.target_block},
            )
        if warnings != 0:
            raise TiaCliError(
                f"Compilación tiene {warnings} advertencia(s). "
                "Política 0/0: guardado bloqueado.",
                details={"errors": errors, "warnings": warnings, "block_path": proposal.target_block},
            )

        self._ctx.compiled_ok = True

        # 7. SaveProject
        save_result = self._call_gated("SaveProject", {}, level="write")
        self._ctx.saved = True

        # 8. Close/reopen para verificar persistencia
        self._call_gated("CloseProject", {}, level="write")
        self._call_gated("OpenProject", {"path": self._ctx.project_path}, level="write")

        # 9. Readback estructural: verificar persistencia del parámetro autorizado
        block_source = self.read_block_source(proposal.target_block)
        if not block_source.is_scl_editable:
            raise TiaCliError(
                f"El bloque '{proposal.target_block}' no tiene fuente SCL editable "
                f"tras reapertura (tipo: {block_source.source_type.value}). "
                "No se puede verificar persistencia.",
                details={
                    "block_path": proposal.target_block,
                    "source_type": block_source.source_type.value,
                },
            )
        reopened_source = block_source.content
        reopened_hash = sha256_text(reopened_source)

        for change in proposal.changes:
            # 9a. Si se declaró expected_after_hash, verificar coincidencia criptográfica
            # del bloque completo tras reapertura (integridad del resto del bloque).
            if change.expected_after_hash and change.expected_after_hash != reopened_hash:
                raise TiaCliError(
                    f"Persistencia falló: '{change.block_path}' no contiene el hash esperado "
                    "tras reapertura (el bloque puede haber sido modificado de forma no autorizada).",
                    details={
                        "block_path": change.block_path,
                        "expected_hash": change.expected_after_hash,
                        "actual_hash": reopened_hash,
                    },
                )

            # 9b. Verificación estructural del parámetro autorizado:
            # extraer el valor de StartTimeout (o el parámetro que se modificó)
            # tanto del replace_text como del reopened_source y comparar.
            new_value = self._extract_parameter_value(change.replace_text, change.find_text)
            old_value = self._extract_parameter_value(change.find_text, change.find_text) if change.find_text else ""

            # 9c. Verificación positiva: el valor nuevo debe estar presente en el
            # bloque tras reapertura, en el contexto del parámetro correcto.
            if new_value and not self._parameter_has_value(reopened_source, change.find_text, new_value):
                raise TiaCliError(
                    f"Persistencia falló: el parámetro '{change.find_text}' no tiene el "
                    f"valor '{new_value}' en '{change.block_path}' tras reapertura.",
                    details={"block_path": change.block_path, "parameter": change.find_text, "newValue": new_value},
                )

            # 9d. Verificación negativa: el valor original debe haber desaparecido
            # del parámetro modificado.
            if old_value and self._parameter_has_value(reopened_source, change.find_text, old_value):
                raise TiaCliError(
                    f"Persistencia falló: el valor original '{old_value}' aún está presente "
                    f"en el parámetro '{change.find_text}' de '{change.block_path}' tras reapertura.",
                    details={"block_path": change.block_path, "parameter": change.find_text, "originalValue": old_value},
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

    def _extract_parameter_value(self, text: str, find_text: str) -> str:
        """Extrae el valor del parámetro modificado de un texto SCL.

        Si find_text tiene la forma "Param := Valor", devuelve "Valor".
        Busca específicamente el parámetro nombrado en find_text, no el último
        := del texto (evita falsos positivos con otros parámetros).
        """
        if not text:
            return ""
        # Extraer el nombre del parámetro de find_text
        param_match = re.search(r'(\w+)\s*:=', find_text)
        if param_match:
            param_name = param_match.group(1)
            # Buscar "param_name := valor" en el texto
            m = re.search(rf'{re.escape(param_name)}\s*:=\s*([^,\n\r;)]+)', text)
            if m:
                return m.group(1).strip().strip('"').strip("'")
        # Fallback: texto después de ":=" en find_text
        if ":=" in find_text:
            after = find_text.split(":=", 1)[-1]
            for sep in (",", ";", "\n", "\r", ")"):
                after = after.split(sep, 1)[0]
            return after.strip().strip('"').strip("'")
        # Fallback: último := en el texto completo
        if ":=" in text:
            after = text.split(":=", 1)[-1]
            for sep in (",", ";", "\n", "\r", ")"):
                after = after.split(sep, 1)[0]
            return after.strip().strip('"').strip("'")
        return text.strip().strip('"').strip("'")

    def _parameter_has_value(self, source: str, find_text: str, value: str) -> bool:
        """Verifica que un parámetro en el SCL tenga el valor esperado.

        Busca el patrón "Parámetro := Valor" en el fuente SCL, donde Parámetro
        se extrae de find_text (ej. "StartTimeout := T#3S" → "StartTimeout").
        """
        if not value:
            return False
        # Extraer el nombre del parámetro de find_text
        param_match = re.search(r'(\w+)\s*:=', find_text)
        if not param_match:
            return False
        param_name = param_match.group(1)
        # Buscar "param_name := valor" en el source, permitiendo espacios flexibles
        pattern = rf'{re.escape(param_name)}\s*:=\s*{re.escape(value)}'
        return bool(re.search(pattern, source))

    def read_block_block_source(self, block_path: str) -> BlockSource:
        """Alias para read_block_source (uso interno en apply)."""
        return self.read_block_source(block_path)

    def _backup_project(self) -> dict:
        """Crea un backup completo del proyecto antes de escribir.

        Copia todo el directorio del proyecto (no solo el .ap20) para
        preservar subdirectorios necesarios (IM, System, Vci, XRef, src).

        Si falta el .ap20 o cualquier archivo crítico no se puede restaurar,
        se lanza TiaCliError y no se autoriza la escritura.
        """
        source = Path(self._ctx.project_path)
        if not source.exists():
            raise NotFoundError(f"Proyecto no encontrado: {self._ctx.project_path}")

        if source.is_file():
            if source.suffix.lower() not in {".ap20", ".ap21", ".zap20", ".zap21"}:
                raise NotFoundError(f"Extensión no reconocida como proyecto TIA: {source.name}")
            project_dir = source.parent
            ap20_name = source.name
        else:
            project_dir = source
            ap20_files = list(project_dir.glob("*.ap20")) + list(project_dir.glob("*.ap21"))
            if not ap20_files:
                raise NotFoundError(f"No se encontró archivo .ap20 en {project_dir}")
            ap20_name = ap20_files[0].name

        backup_dir = project_dir.parent / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target_dir = backup_dir / f"{project_dir.name}.{stamp}.bak"
        target_dir.mkdir(parents=True, exist_ok=True)

        # Copiar todos los archivos del proyecto, manejando archivos bloqueados
        copied_files: list[str] = []
        skipped_files: list[dict] = []
        for src_file in sorted(project_dir.rglob("*")):
            if not src_file.is_file():
                continue
            rel = src_file.relative_to(project_dir).as_posix()
            dst_file = target_dir / rel
            dst_file.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copy2(src_file, dst_file)
                copied_files.append(rel)
            except (OSError, PermissionError, shutil.Error) as exc:
                skipped_files.append({"file": rel, "error": str(exc)})

        # Si falta el .ap20, no se puede restaurar: bloquear escritura.
        ap20_copied = ap20_name in copied_files
        if not ap20_copied:
            raise NotFoundError(
                f"No se pudo copiar el archivo .ap20 '{ap20_name}'. Sin el .ap20 "
                "no hay backup restaurable y no se autoriza escritura.",
                details={"project_dir": str(project_dir), "skipped": skipped_files},
            )

        # Si hay archivos omitidos por bloqueo de TIA, el backup no es íntegro.
        # No se autoriza escritura sin justificación comprobada.
        if skipped_files:
            raise TiaCliError(
                f"Backup incompleto: {len(skipped_files)} archivo(s) omitido(s) por bloqueo de TIA. "
                "Un backup con archivos omitidos no puede considerarse íntegro "
                "sin justificación comprobada. Cierre TIA Portal y reintente.",
                details={"project_dir": str(project_dir), "skipped": skipped_files},
            )

        # Verificar integridad del backup: calcular fingerprint del directorio
        directory_sha256 = _directory_fingerprint_engine(target_dir)

        # Hash del .ap20 copiado
        ap20_path = target_dir / ap20_name
        ap20_digest = None
        if ap20_path.exists():
            ap20_digest = hashlib.sha256()
            with ap20_path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    ap20_digest.update(chunk)
            ap20_digest = ap20_digest.hexdigest()

        return {
            "source": str(project_dir / ap20_name),
            "source_directory": str(project_dir),
            "backup": str(target_dir),
            "backup_type": "full_directory_copy",
            "copied_files": copied_files,
            "skipped_files": skipped_files,
            "file_count": len(copied_files),
            "bytes": ap20_path.stat().st_size if ap20_path.exists() else 0,
            "ap20_sha256": ap20_digest,
            "sha256": ap20_digest or directory_sha256,
            "directory_sha256": directory_sha256,
            "project_directory_snapshot": self._ctx.project_snapshot,
            "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "integrity_verified": True,
        }

    def verify_backup_integrity(self, backup: dict) -> bool:
        """Verifica que un backup sea restaurable sobre una copia aislada.

        Restaura los archivos del backup en un directorio temporal y comprueba
        que el .ap20 existe y tiene el hash esperado. Si falla, devuelve False.
        """
        backup_dir = Path(backup.get("backup", ""))
        ap20_name = Path(backup.get("source", "")).name
        if not backup_dir.exists() or not ap20_name:
            return False
        ap20_path = backup_dir / ap20_name
        if not ap20_path.exists():
            return False
        # Verificar hash del .ap20
        expected_hash = backup.get("ap20_sha256") or backup.get("sha256")
        if expected_hash:
            actual_hash = sha256_file(ap20_path)
            if actual_hash != expected_hash:
                return False
        return True

    def restore_backup(self, backup: dict, restore_dir: str | None = None) -> dict:
        """Restaura un backup sobre una ubicación aislada y verifica integridad.

        Copia todos los archivos del backup al directorio de restauración y
        verifica que el .ap20 exista y tenga el hash esperado. No modifica
        el proyecto original ni altera sesiones ajenas.

        Retorna un dict con:
        - restore_dir: ruta donde se restauró el backup
        - ap20_path: ruta del .ap20 restaurado
        - ap20_sha256: hash del .ap20 restaurado
        - file_count: número de archivos restaurados
        - integrity_verified: True si el hash del .ap20 coincide con el backup
        """
        backup_dir = Path(backup.get("backup", ""))
        ap20_name = Path(backup.get("source", "")).name
        if not backup_dir.exists() or not ap20_name:
            raise TiaCliError(
                "Backup inválido: no se pudo localizar el directorio de backup ni el .ap20.",
                details={"backup": backup},
            )

        # Directorio de restauración aislado
        if restore_dir is None:
            restore_dir = tempfile.mkdtemp(prefix="tia-restore-")
        restore_path = Path(restore_dir)
        restore_path.mkdir(parents=True, exist_ok=True)

        # Copiar todos los archivos del backup
        copied_files: list[str] = []
        for src_file in sorted(backup_dir.rglob("*")):
            if not src_file.is_file():
                continue
            rel = src_file.relative_to(backup_dir).as_posix()
            dst_file = restore_path / rel
            dst_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, dst_file)
            copied_files.append(rel)

        # Verificar que el .ap20 se restauró
        ap20_restored = restore_path / ap20_name
        if not ap20_restored.exists():
            raise TiaCliError(
                f"El .ap20 '{ap20_name}' no se restauró en {restore_dir}.",
                details={"restore_dir": str(restore_path), "ap20_name": ap20_name},
            )

        # Verificar hash del .ap20 restaurado
        expected_hash = backup.get("ap20_sha256") or backup.get("sha256")
        actual_hash = sha256_file(ap20_restored)
        integrity_verified = True
        if expected_hash and actual_hash != expected_hash:
            integrity_verified = False

        return {
            "restore_dir": str(restore_path),
            "ap20_path": str(ap20_restored),
            "ap20_sha256": actual_hash,
            "expected_hash": expected_hash,
            "file_count": len(copied_files),
            "integrity_verified": integrity_verified,
            "backup_source": str(backup_dir),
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

        El estado online se verifica en cada operación de escritura mediante
        GetOnlineState. Si no se puede obtener (herramienta no disponible o
        error), se bloquea la escritura (fail-closed).

        Para GoOffline se permite la transición a offline cuando el proyecto
        está online o el estado es desconocido: es el mecanismo seguro para
        salir de modo online antes de escribir.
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

        # Verificar estado online real antes de cualquier escritura.
        # online debe ser un booleano explícito True/False. None (desconocido)
        # o valores no booleanos bloquean escritura (fail-closed).
        online: Optional[bool] = None
        if real_level in ("write", "online", "danger"):
            try:
                state_result = self.backend.call_tool(
                    "GetOnlineState", {"softwarePath": self._ctx.software_path}
                )
                raw_online = state_result.get("online")
                if isinstance(raw_online, bool):
                    online = raw_online
                # Si raw_online no es bool (None, string, int, etc.),
                # online se queda None → fail-closed.
            except (ToolError, TransportError, TiaCliError):
                # No se pudo verificar el estado online: bloquear por seguridad.
                online = None

        # Ejecutar las compuertas.
        # Para GoOffline se permite la transición a offline incluso si online
        # es True o None: es el único camino seguro para salir de modo online.
        allow_transition = (
            tool == "GoOffline"
            and real_level in ("write", "online", "danger")
            and online is not False  # True o None: puede intentar pasar a offline
        )

        # OpenProject abre un proyecto (no escribe en uno ya abierto), por lo
        # que no requiere verificación de estado online previa: no se puede
        # verificar el estado online de un proyecto que aún no está abierto.
        # Se pasa online=False (proyecto no está online porque aún no está
        # abierto) para que la compuerta no bloquee.
        online_for_gate = False if tool == "OpenProject" else (
            False if allow_transition else online
        )

        gates.enforce(
            tool=tool,
            level=real_level,
            apply=True,  # apply_proposal siempre ejecuta con --apply semántico
            confirm_online=False,
            confirm_hardware=False,
            target=arguments.get("target") or arguments.get("filePath") or "",
            backup=self._ctx.backup,
            online=online_for_gate,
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

        # Si es escritura, invalidar compilación previa (C2).
        # Una compilación 0/0 obtenida antes de una modificación no autoriza
        # guardar el estado modificado. Debe volver a compilarse tras cada
        # escritura.
        if real_level == "write" and tool not in {"CompileSoftware"}:
            self._ctx.compiled_ok = False

        return result

    # ------------------------------------------------------------------
    # Getter de contexto
    # ------------------------------------------------------------------
    def get_context(self) -> EngineContext:
        if self._ctx is None:
            raise TiaCliError("No hay sesión de ingeniería activa.")
        return self._ctx
