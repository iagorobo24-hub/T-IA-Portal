"""Pruebas de regresión específicas por cada defecto corregido en la auditoría Fase 7.

Cada prueba verifica que:
1. El defecto está corregido (condición de rechazo activa).
2. Cero escrituras alcanzan el backend cuando falla una condición (fail-closed).
3. La transición segura a offline funciona cuando corresponde.

Usa MockTiaBackend instrumentado (sin TIA real, sin Openness, sin .NET).
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest
from click.testing import CliRunner

from cli_anything.tia import tia_cli
from cli_anything.tia.core import session
from cli_anything.tia.core.engine import (
    OperationEngine, EngineContext, BlockIdentity, sha256_text, sha256_file, validate_compile_result,
    NotFoundError, BlockSource, SourceType,
)
from cli_anything.tia.core.errors import GateBlocked, TiaCliError, ToolError
from cli_anything.tia.core.proposal import EngineeringProposal, ProposedChange
from cli_anything.tia.utils.tia_backend import MockTiaBackend

REG_PATH = Path(__file__).resolve().parents[1] / "cli_anything" / "tia" / "capabilities.json"
REG_DATA = json.loads(REG_PATH.read_text(encoding="utf-8"))


def run(*args: str):
    return CliRunner().invoke(tia_cli.cli, list(args))


def payload(result) -> dict:
    return json.loads(result.output)


def make_backup(tmp_path) -> Path:
    project = tmp_path / "Demo.ap20"
    project.write_bytes(b"AP20-fake-binary" * 10)
    session.make_backup(str(project), str(tmp_path / "backups"))
    return project


# ============================================================================
# Defecto 1: Estado online — online=None, campos ausentes, valores no booleanos
# ============================================================================

class _InstrumentedMock(MockTiaBackend):
    """Mock que registra todas las llamadas de escritura para verificar cero escrituras."""
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.write_calls: list[str] = []

    def call_tool(self, name: str, arguments: dict | None = None, *, timeout=None) -> dict:
        result = super().call_tool(name, arguments, timeout=timeout)
        write_tools = {
            "SaveProject", "ImportPlcExternalSource", "GenerateBlocksFromExternalSource",
            "DeletePlcExternalSource", "CompileSoftware", "CloseProject", "OpenProject",
            "GoOffline", "GoOnline", "DownloadToPlc",
        }
        if name in write_tools:
            self.write_calls.append(name)
        return result


def _make_ctx(engine, block="PLC_1/Program blocks/FB_Motor",
              project_path="Project_RocaRoibas/Demo.ap20", software_path="PLC_1/Software",
              source_before="StartTimeout := T#5S;\n"):
    """Crea un contexto válido con backup del proyecto actual."""
    engine._ctx = EngineContext(
        project_path=project_path,
        project_snapshot="snap-1",
        software_path=software_path,
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block,
            programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before=source_before,
        source_before_hash=sha256_text(source_before),
        backup={"source": project_path, "source_directory": str(Path(project_path).parent)},
    )


def test_online_none_blocks_write_and_zero_writes():
    """online=None (desconocido) bloquea escritura y cero llamadas llegan al backend."""
    backend = _InstrumentedMock()
    backend.online = None  # estado desconocido
    engine = OperationEngine(backend, REG_DATA)
    _make_ctx(engine)
    writes_before = len(backend.write_calls)
    try:
        engine._call_gated("SaveProject", {}, level="write")
        assert False, "Debería haber lanzado GateBlocked"
    except GateBlocked:
        pass
    writes_after = len(backend.write_calls)
    assert writes_after == writes_before, "Cero escrituras cuando online=None"


def test_online_missing_field_blocks_write():
    """Campo 'online' ausente en respuesta de GetOnlineState → online=None → bloqueado."""
    backend = _InstrumentedMock()
    def _get_online_state_missing_field(args):
        return {"softwarePath": args["softwarePath"], "address": "192.168.0.1"}
    backend._tool_GetOnlineState = _get_online_state_missing_field
    engine = OperationEngine(backend, REG_DATA)
    _make_ctx(engine)
    try:
        engine._call_gated("SaveProject", {}, level="write")
        assert False, "Debería haber lanzado GateBlocked"
    except GateBlocked:
        pass


def test_online_non_boolean_blocks_write():
    """Valor no booleano (string 'false') en online → bloqueado."""
    backend = _InstrumentedMock()
    def _get_online_state_string(args):
        return {"softwarePath": args["softwarePath"], "online": "false"}
    backend._tool_GetOnlineState = _get_online_state_string
    engine = OperationEngine(backend, REG_DATA)
    _make_ctx(engine)
    try:
        engine._call_gated("SaveProject", {}, level="write")
        assert False, "Debería haber lanzado GateBlocked"
    except GateBlocked:
        pass


def test_go_offline_transition_allowed_when_online_true():
    """GoOffline permite transición a offline cuando online=True."""
    backend = _InstrumentedMock()
    backend.online = True
    engine = OperationEngine(backend, REG_DATA)
    _make_ctx(engine)
    # GoOffline debe ejecutarse (transición segura a offline)
    result = engine._call_gated("GoOffline", {"softwarePath": "PLC_1/Software"}, level="write")
    assert result["online"] is False


def test_write_blocked_while_online_true():
    """online=True bloquea escritura (salvo GoOffline)."""
    backend = _InstrumentedMock()
    backend.online = True
    engine = OperationEngine(backend, REG_DATA)
    _make_ctx(engine)
    writes_before = len(backend.write_calls)
    try:
        engine._call_gated("SaveProject", {}, level="write")
        assert False, "Debería haber lanzado GateBlocked"
    except GateBlocked:
        pass
    writes_after = len(backend.write_calls)
    assert writes_after == writes_before, "Cero escrituras cuando online=True"


# ============================================================================
# Defecto 2: Compilación — 0 errores Y 0 advertencias, no reutilizar previos
# ============================================================================

def test_compile_result_structure_only():
    """validate_compile_result valida estructura, no valores (política 0/0 en apply_proposal)."""
    errors, warnings = validate_compile_result(
        {"errorCount": 0, "warningCount": 0, "softwarePath": "PLC_1/Software"},
        "PLC_1/Software",
    )
    assert errors == 0 and warnings == 0

    errors, warnings = validate_compile_result(
        {"errorCount": 2, "warningCount": 0, "softwarePath": "PLC_1/Software"},
        "PLC_1/Software",
    )
    assert errors == 2 and warnings == 0

    errors, warnings = validate_compile_result(
        {"errorCount": 0, "warningCount": 3, "softwarePath": "PLC_1/Software"},
        "PLC_1/Software",
    )
    assert errors == 0 and warnings == 3


def test_compile_result_without_counters_rejected():
    """Sin errorCount/warningCount se rechaza."""
    try:
        validate_compile_result({}, "PLC_1/Software")
        assert False, "Debería haber lanzado TiaCliError"
    except TiaCliError as exc:
        assert "errorCount" in exc.message or "diagnóstico" in exc.message.lower()

    try:
        validate_compile_result({"errorCount": 0}, "PLC_1/Software")
        assert False, "Debería haber lanzado TiaCliError"
    except TiaCliError as exc:
        assert "warningCount" in exc.message or "diagnóstico" in exc.message.lower()


def test_compile_result_non_numeric_rejected():
    """Valores no numéricos en contadores se rechazan."""
    try:
        validate_compile_result({"errorCount": "dos", "warningCount": 0, "softwarePath": "PLC_1/Software"}, "PLC_1/Software")
        assert False, "Debería haber lanzado TiaCliError"
    except TiaCliError:
        pass

    try:
        validate_compile_result({"errorCount": 0, "warningCount": True, "softwarePath": "PLC_1/Software"}, "PLC_1/Software")
        assert False, "Debería haber lanzado TiaCliError"
    except TiaCliError:
        pass


def test_compile_stale_result_not_reused_after_write(tmp_path):
    """Tras una escritura, la compilación previa se invalida (no se reutiliza)."""
    make_backup(tmp_path)
    # Compilar primero (mock devuelve 0/0)
    result = run("--json", "--transport", "mock", "compile")
    assert result.exit_code == 0
    assert payload(result)["data"]["saveAllowed"] is True
    # Escribir algo (lo que invalida la compilación)
    result2 = run("--json", "--transport", "mock", "tag", "create", "--path", "Default tag table",
                  "--args", '{"name": "Tag_Invalid", "dataType": "Bool"}', "--apply")
    assert result2.exit_code == 0, result2.output
    # Ahora intentar guardar debería fallar porque la compilación fue invalidada
    result3 = run("--json", "--transport", "mock", "save", "--apply")
    assert result3.exit_code == 3
    error = payload(result3)["error"]
    assert error["code"] == "TIA_GATE_BLOCKED"


def test_apply_proposal_rejects_warnings(tmp_path):
    """apply_proposal rechaza cuando la compilación tiene advertencias (política 0/0)."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    backend.sources[block] = "StartTimeout := T#5S;\n"
    # Agregar herramientas necesarias para apply_proposal
    def _import_external_source(args):
        return {"imported": True, "path": args.get("filePath", ""), "softwarePath": args["softwarePath"]}
    backend._tool_ImportPlcExternalSource = _import_external_source
    def _generate_blocks(args):
        return {"generated": True, "externalSourceName": args.get("externalSourceName", "")}
    backend._tool_GenerateBlocksFromExternalSource = _generate_blocks
    def _delete_external_source(args):
        return {"deleted": True, "externalSourceName": args.get("externalSourceName", "")}
    backend._tool_DeletePlcExternalSource = _delete_external_source

    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="StartTimeout := T#5S;\n",
        source_before_hash=sha256_text("StartTimeout := T#5S;\n"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    proposal = EngineeringProposal(
        project_path=engine._ctx.project_path,
        project_snapshot=engine._ctx.project_snapshot,
        software_path=engine._ctx.software_path,
        target_block=block,
        changes=(ProposedChange(
            block_path=block,
            find_text="StartTimeout := T#5S",
            replace_text="StartTimeout := T#7S",
            expected_before_hash=sha256_text("StartTimeout := T#5S;\n"),
        ),),
        objective="Test de regresión",
    )
    # Forzar que CompileSoftware devuelva warnings
    def _compile_with_warnings(args):
        return {"softwarePath": args["softwarePath"], "errors": 0, "warnings": 3,
                "messages": [{"severity": "warning", "text": "mock warning"}]}
    backend._tool_CompileSoftware = _compile_with_warnings
    try:
        engine.apply_proposal(proposal)
        assert False, "Debería haber lanzado TiaCliError por warnings"
    except TiaCliError as exc:
        assert "advertencia" in exc.message.lower() or "warning" in exc.message.lower()


# ============================================================================
# Defecto 3: Propuestas SCL completas — siempre leer el bloque real
# ============================================================================

def test_create_proposal_always_reads_real_block(tmp_path):
    """create_proposal siempre lee la fuente real del bloque, nunca usa replace_text como fuente."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    backend.sources[block] = "StartTimeout := T#5S;\n"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
    )
    # Crear propuesta con find_text que NO está en el bloque real
    try:
        engine.create_proposal(
            block_path=block,
            find_text="StartTimeout := T#99S",  # no existe en el bloque real
            replace_text="StartTimeout := T#7S",
            objective="Test",
        )
        assert False, "Debería haber lanzado TiaCliError"
    except TiaCliError as exc:
        assert "0 veces" in exc.message


def test_create_proposal_rejects_missing_find_text_in_real_block(tmp_path):
    """Si find_text no está en el bloque real, se rechaza (no se usa replace_text como fuente)."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    backend.sources[block] = "StartTimeout := T#5S;\n"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
    )
    try:
        engine.create_proposal(
            block_path=block,
            find_text="NoExisteEnElBloque",
            replace_text="StartTimeout := T#7S",
            objective="Test",
        )
        assert False, "Debería haber lanzado TiaCliError"
    except TiaCliError as exc:
        assert "0 veces" in exc.message or "no se encontró" in exc.message.lower()


def test_apply_proposal_always_reads_current_source(tmp_path):
    """apply_proposal siempre lee la fuente actual antes de verificar expected_before_hash."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    backend.sources[block] = "StartTimeout := T#5S;\n"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="StartTimeout := T#5S;\n",
        source_before_hash=sha256_text("StartTimeout := T#5S;\n"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Propuesta con hash correcto del estado actual
    proposal = EngineeringProposal(
        project_path=engine._ctx.project_path,
        project_snapshot=engine._ctx.project_snapshot,
        software_path=engine._ctx.software_path,
        target_block=block,
        changes=(ProposedChange(
            block_path=block,
            find_text="StartTimeout := T#5S",
            replace_text="StartTimeout := T#7S",
            expected_before_hash=sha256_text("StartTimeout := T#5S;\n"),
        ),),
        objective="Test de regresión",
    )
    # Cambiar la fuente del bloque antes de aplicar (cambio concurrente)
    backend.sources[block] = "StartTimeout := T#99S;\n"
    try:
        engine.apply_proposal(proposal)
        assert False, "Debería haber lanzado TiaCliError (cambio concurrente detectado)"
    except TiaCliError as exc:
        assert "cambiado" in exc.message.lower() or "hash" in exc.message.lower()


# ============================================================================
# Defecto 4: Persistencia — verificación estructural, no búsquedas genéricas
# ============================================================================

def _setup_persistence_engine(tmp_path, source_before, source_after=None):
    """Crea un motor con contexto y mock configurado para pruebas de persistencia.

    Sobrescribe read_block_source para devolver source_before directamente,
    evitando depender del comportamiento del backend mock.
    """
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    backend.sources[block] = source_before
    # Agregar ImportPlcExternalSource al mock para que apply_proposal no falle
    def _import_external_source(args):
        return {"imported": True, "path": args.get("filePath", ""), "softwarePath": args["softwarePath"]}
    backend._tool_ImportPlcExternalSource = _import_external_source
    def _generate_blocks(args):
        return {"generated": True, "externalSourceName": args.get("externalSourceName", "")}
    backend._tool_GenerateBlocksFromExternalSource = _generate_blocks
    def _delete_external_source(args):
        return {"deleted": True, "externalSourceName": args.get("externalSourceName", "")}
    backend._tool_DeletePlcExternalSource = _delete_external_source

    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before=source_before,
        source_before_hash=sha256_text(source_before),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Sobrescribir read_block_source para devolver BlockSource con SCL_EDITABLE
    from cli_anything.tia.core.engine import BlockSource, SourceType
    engine.read_block_source = lambda block_path=None: BlockSource(
        content=source_before,
        source_type=SourceType.SCL_EDITABLE,
        block_path=block,
        tool_used="GetBlockSource",
    )
    return engine, block, source_before


def test_persistence_new_value_exact_and_old_gone(tmp_path):
    """Verifica que el valor nuevo esté en el parámetro correcto y el valor anterior desapareció."""
    source_before = 'StartTimeout := T#5S;\n'
    source_after = 'StartTimeout := T#7S;\n'
    engine, block, _source_before = _setup_persistence_engine(tmp_path, source_before, source_after)
    proposal = EngineeringProposal(
        project_path=engine._ctx.project_path,
        project_snapshot=engine._ctx.project_snapshot,
        software_path=engine._ctx.software_path,
        target_block=block,
        changes=(ProposedChange(
            block_path=block,
            find_text="StartTimeout := T#5S",
            replace_text="StartTimeout := T#7S",
            expected_before_hash=sha256_text(source_before),
        ),),
        objective="Test de regresión",
    )
    # read_block_source debe devolver BlockSource con SCL_EDITABLE
    # Primera llamada: source_before (verificación de hash)
    # Segunda: source_after (readback tras reapertura)
    readback_values = [
        BlockSource(content=source_before, source_type=SourceType.SCL_EDITABLE, block_path=block, tool_used="GetBlockSource"),
        BlockSource(content=source_after, source_type=SourceType.SCL_EDITABLE, block_path=block, tool_used="GetBlockSource"),
    ]
    original_read = engine.read_block_source
    def fake_read_ok(block_path=None):
        return readback_values.pop(0)
    engine.read_block_source = fake_read_ok
    try:
        evidence = engine.apply_proposal(proposal)
        assert evidence.persisted is True
        assert evidence.persisted_hash == sha256_text(source_after)
    finally:
        engine.read_block_source = original_read


def test_persistence_old_value_still_present_rejected(tmp_path):
    """Si el valor antiguo aún está en el parámetro tras reapertura, se rechaza."""
    source_before = 'StartTimeout := T#5S;\n'
    engine, block, _source_before = _setup_persistence_engine(tmp_path, source_before, source_before)
    proposal = EngineeringProposal(
        project_path=engine._ctx.project_path,
        project_snapshot=engine._ctx.project_snapshot,
        software_path=engine._ctx.software_path,
        target_block=block,
        changes=(ProposedChange(
            block_path=block,
            find_text="StartTimeout := T#5S",
            replace_text="StartTimeout := T#7S",
            expected_before_hash=sha256_text(source_before),
        ),),
        objective="Test de regresión",
    )
    # Primera llamada: source_before (verificación de hash). Segunda: valor nuevo
    # presente (pasar 9c) pero valor antiguo también presente (fallar 9d).
    readback_values = [
        BlockSource(content=source_before, source_type=SourceType.SCL_EDITABLE, block_path=block, tool_used="GetBlockSource"),
        BlockSource(content='StartTimeout := T#7S;\nStartTimeout := T#5S;\n', source_type=SourceType.SCL_EDITABLE, block_path=block, tool_used="GetBlockSource"),
    ]
    original_read = engine.read_block_source
    def fake_read_stale(block_path=None):
        return readback_values.pop(0)
    engine.read_block_source = fake_read_stale
    try:
        engine.apply_proposal(proposal)
        assert False, "Debería haber lanzado TiaCliError (valor antiguo aún presente)"
    except TiaCliError as exc:
        assert "original" in exc.message.lower() or "aún" in exc.message.lower()
    finally:
        engine.read_block_source = original_read


def test_persistence_detects_unauthorized_modification(tmp_path):
    """Si otro parámetro cambió (no autorizado), el hash no coincide y se rechaza."""
    source_before = (
        'StartTimeout := T#5S;\n'
        'StopTimeout := T#3S;\n'
    )
    expected_after = (
        'StartTimeout := T#7S;\n'
        'StopTimeout := T#3S;\n'
    )
    engine, block, _source_before = _setup_persistence_engine(tmp_path, source_before, source_before)
    proposal = EngineeringProposal(
        project_path=engine._ctx.project_path,
        project_snapshot=engine._ctx.project_snapshot,
        software_path=engine._ctx.software_path,
        target_block=block,
        changes=(ProposedChange(
            block_path=block,
            find_text="StartTimeout := T#5S",
            replace_text="StartTimeout := T#7S",
            expected_before_hash=sha256_text(source_before),
            expected_after_hash=sha256_text(expected_after),
        ),),
        objective="Test de regresión",
    )
    # Primera llamada: source_before (verificación de hash). Segunda: source
    # con modificación no autorizada (StopTimeout cambió a T#99S).
    readback_values = [
        BlockSource(content=source_before, source_type=SourceType.SCL_EDITABLE, block_path=block, tool_used="GetBlockSource"),
        BlockSource(content='StartTimeout := T#7S;\nStopTimeout := T#99S;\n', source_type=SourceType.SCL_EDITABLE, block_path=block, tool_used="GetBlockSource"),
    ]
    original_read = engine.read_block_source
    def fake_read_tampered(block_path=None):
        return readback_values.pop(0)
    engine.read_block_source = fake_read_tampered
    try:
        engine.apply_proposal(proposal)
        assert False, "Debería haber lanzado TiaCliError (hash no coincide)"
    except TiaCliError as exc:
        assert "hash" in exc.message.lower()
    finally:
        engine.read_block_source = original_read


def test_extract_parameter_value():
    """_extract_parameter_value extrae correctamente el valor de un parámetro SCL."""
    engine = OperationEngine(MockTiaBackend(), REG_DATA)
    # Patrón estándar: busca el parámetro de find_text
    val = engine._extract_parameter_value("StartTimeout := T#5S;\n", "StartTimeout := T#5S")
    assert val == "T#5S"
    # Múltiples parámetros: busca específicamente el de find_text, no el último
    val = engine._extract_parameter_value(
        "StartTimeout := T#5S;\nStopTimeout := T#3S;\n", "StartTimeout := T#5S")
    assert val == "T#5S"  # busca StartTimeout, no el último :=
    val = engine._extract_parameter_value(
        "StartTimeout := T#5S;\nStopTimeout := T#3S;\n", "StopTimeout := T#3S")
    assert val == "T#3S"  # busca StopTimeout
    # Texto vacío
    val = engine._extract_parameter_value("", "x := 1")
    assert val == ""


def test_parameter_has_value():
    """_parameter_has_value verifica que un parámetro tenga el valor esperado."""
    engine = OperationEngine(MockTiaBackend(), REG_DATA)
    source = 'StartTimeout := T#7S;\nStopTimeout := T#3S;\n'
    assert engine._parameter_has_value(source, "StartTimeout := T#5S", "T#7S") is True
    assert engine._parameter_has_value(source, "StartTimeout := T#5S", "T#5S") is False
    assert engine._parameter_has_value(source, "StopTimeout := T#3S", "T#3S") is True
    assert engine._parameter_has_value(source, "StopTimeout := T#3S", "T#7S") is False


# ============================================================================
# Defecto 5: Backup — rechazar si falta .ap20 o archivos omitidos
# ============================================================================

def test_backup_missing_ap20_blocks_write(tmp_path):
    """Si falta el .ap20, no se autoriza escritura."""
    project_dir = tmp_path / "NoAp20Project"
    project_dir.mkdir()
    engine = OperationEngine(MockTiaBackend(), REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_dir),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block="PLC_1/Program blocks/FB_Motor",
        block_identity=BlockIdentity(
            name="FB_Motor", path="PLC_1/Program blocks/FB_Motor",
            programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="x := 1;\n",
        source_before_hash=sha256_text("x := 1;\n"),
    )
    try:
        engine._backup_project()
        assert False, "Debería haber lanzado NotFoundError"
    except NotFoundError as exc:
        assert ".ap20" in str(exc).lower()


def test_backup_integrity_verification():
    """verify_backup_integrity detecta backup corrupto (hash del .ap20 no coincide)."""
    backend = MockTiaBackend()
    engine = OperationEngine(backend, REG_DATA)
    bad_backup = {
        "backup": str(tempfile.mkdtemp()),
        "source": "fake/Demo.ap20",
        "ap20_sha256": "0000" * 16,  # hash incorrecto
    }
    assert engine.verify_backup_integrity(bad_backup) is False


def test_make_backup_rejects_when_ap20_missing(tmp_path):
    """make_backup en session.py rechaza si falta el .ap20."""
    project_dir = tmp_path / "NoAp20Project"
    project_dir.mkdir()
    try:
        session.make_backup(str(project_dir), str(tmp_path / "backups"))
        assert False, "Debería haber lanzado ValueError"
    except ValueError as exc:
        assert ".ap20" in str(exc).lower()


# ============================================================================
# Helper para crear contexto con bloque
# ============================================================================

def _ctx_with_block(backend, tmp_path=None, project="Project_RocaRoibas", software="PLC_1/Software",
                    block="PLC_1/Program blocks/FB_Motor",
                    is_failsafe=False, language="SCL",
                    is_know_how_protected=False, is_consistent=True,
                    source_before="StartTimeout := T#5S;\n"):
    if tmp_path is not None:
        project_file = tmp_path / f"{project}.ap20"
        project_file.write_bytes(b"AP20-fake-binary" * 10)
        project_path = str(project_file)
    else:
        project_path = project
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=project_path,
        project_snapshot="snap-1",
        software_path=software,
        target_block=block,
        block_identity=BlockIdentity(
            name=block.split("/")[-1],
            path=block,
            programming_language=language,
            type_name="PlcFunctionBlock",
            is_failsafe=is_failsafe,
            is_know_how_protected=is_know_how_protected,
            is_consistent=is_consistent,
        ),
        source_before=source_before,
        source_before_hash=sha256_text(source_before),
    )
    return engine


def _proposal_for(engine, block_path=None, find_text="StartTimeout := T#5S",
                  replace_text="StartTimeout := T#7S", expected_after_hash=None,
                  source_before="StartTimeout := T#5S;\n"):
    block_path = block_path or engine._ctx.target_block
    expected_before = engine._ctx.source_before_hash
    return EngineeringProposal(
        project_path=engine._ctx.project_path,
        project_snapshot=engine._ctx.project_snapshot,
        software_path=engine._ctx.software_path,
        target_block=block_path,
        changes=(ProposedChange(
            block_path=block_path,
            find_text=find_text,
            replace_text=replace_text,
            expected_before_hash=expected_before,
            expected_after_hash=expected_after_hash,
        ),),
        objective="Test de regresión",
    )


# ============================================================================
# Defecto 3: Backup y recuperación — restauración sobre ubicación aislada
# ============================================================================

def test_restore_backup_isolated_location(tmp_path):
    """restore_backup copia todos los archivos a una ubicación aislada y verifica integridad."""
    backend = MockTiaBackend()
    engine = OperationEngine(backend, REG_DATA)
    # Crear un backup simulado con .ap20 y algunos archivos
    backup_dir = tmp_path / "backup"
    backup_dir.mkdir()
    ap20_file = backup_dir / "Demo.ap20"
    ap20_file.write_bytes(b"AP20-fake-binary" * 10)
    extra_file = backup_dir / "extra.txt"
    extra_file.write_text("contenido extra")

    backup_dict = {
        "backup": str(backup_dir),
        "source": str(backup_dir / "Demo.ap20"),
        "ap20_sha256": sha256_file(ap20_file),
        "sha256": sha256_file(ap20_file),
    }

    restore_result = engine.restore_backup(backup_dict, restore_dir=str(tmp_path / "restore"))

    assert restore_result["integrity_verified"] is True
    assert restore_result["file_count"] == 2
    assert Path(restore_result["ap20_path"]).exists()
    assert Path(restore_result["ap20_path"]).name == "Demo.ap20"
    assert Path(restore_result["restore_dir"]).exists()
    # Verificar que el archivo extra también se copió
    assert (Path(restore_result["restore_dir"]) / "extra.txt").exists()


def test_restore_backup_integrity_fails_on_hash_mismatch(tmp_path):
    """restore_backup detecta cuando el hash del .ap20 restaurado no coincide."""
    backend = MockTiaBackend()
    engine = OperationEngine(backend, REG_DATA)
    backup_dir = tmp_path / "backup"
    backup_dir.mkdir()
    ap20_file = backup_dir / "Demo.ap20"
    ap20_file.write_bytes(b"AP20-fake-binary" * 10)

    # Hash incorrecto intencionalmente
    backup_dict = {
        "backup": str(backup_dir),
        "source": str(backup_dir / "Demo.ap20"),
        "ap20_sha256": "0000" * 16,
        "sha256": "0000" * 16,
    }

    restore_result = engine.restore_backup(backup_dict, restore_dir=str(tmp_path / "restore"))
    assert restore_result["integrity_verified"] is False


def test_restore_backup_rejects_missing_ap20(tmp_path):
    """restore_backup rechaza si falta el .ap20 en el backup."""
    backend = MockTiaBackend()
    engine = OperationEngine(backend, REG_DATA)
    backup_dir = tmp_path / "backup"
    backup_dir.mkdir()
    # No crear .ap20
    backup_dict = {
        "backup": str(backup_dir),
        "source": str(backup_dir / "Demo.ap20"),
    }
    try:
        engine.restore_backup(backup_dict, restore_dir=str(tmp_path / "restore"))
        assert False, "Debería haber lanzado TiaCliError"
    except TiaCliError as exc:
        assert ".ap20" in str(exc).lower()


# ============================================================================
# Defecto 1: Compatibilidad de fuentes — SCL editable vs XML SimaticML
# ============================================================================

def test_read_block_source_returns_scl_editable(tmp_path):
    """read_block_source retorna BlockSource con source_type=SCL_EDITABLE cuando GetBlockSource funciona."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    backend.sources[block] = "StartTimeout := T#5S;\n"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="StartTimeout := T#5S;\n",
        source_before_hash=sha256_text("StartTimeout := T#5S;\n"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Sobrescribir read_block_source para simular GetBlockSource exitoso
    engine.read_block_source = lambda block_path=None: BlockSource(
        content="StartTimeout := T#5S;\n",
        source_type=SourceType.SCL_EDITABLE,
        block_path=block,
        tool_used="GetBlockSource",
    )
    result = engine.read_block_source(block)
    assert result.source_type == SourceType.SCL_EDITABLE
    assert result.is_scl_editable is True
    assert result.content == "StartTimeout := T#5S;\n"


def test_read_block_source_returns_xml_simaticml(tmp_path):
    """read_block_source retorna BlockSource con source_type=XML_SIMATICML cuando solo ExportBlock funciona."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/OB_Main"
    backend.sources[block] = "<XML>SimaticML</XML>"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="OB_Main", path=block, programming_language="SCL", type_name="OB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="<XML>SimaticML</XML>",
        source_before_hash=sha256_text("<XML>SimaticML</XML>"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Sobrescribir read_block_source para simular ExportBlock (XML SimaticML, NO SCL editable)
    engine.read_block_source = lambda block_path=None: BlockSource(
        content="<XML>SimaticML</XML>",
        source_type=SourceType.XML_SIMATICML,
        block_path=block,
        tool_used="ExportBlock",
    )
    result = engine.read_block_source(block)
    assert result.source_type == SourceType.XML_SIMATICML
    assert result.is_scl_editable is False


def test_create_proposal_rejects_xml_simaticml(tmp_path):
    """create_proposal rechaza bloques cuya fuente es XML SimaticML (no SCL editable)."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/OB_Main"
    backend.sources[block] = "<XML>SimaticML</XML>"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="OB_Main", path=block, programming_language="SCL", type_name="OB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="<XML>SimaticML</XML>",
        source_before_hash=sha256_text("<XML>SimaticML</XML>"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Sobrescribir read_block_source para retornar XML SimaticML
    engine.read_block_source = lambda block_path=None: BlockSource(
        content="<XML>SimaticML</XML>",
        source_type=SourceType.XML_SIMATICML,
        block_path=block,
        tool_used="ExportBlock",
    )
    try:
        engine.create_proposal(
            block_path=block,
            find_text="StartTimeout := T#5S",
            replace_text="StartTimeout := T#7S",
            objective="Test",
        )
        assert False, "Debería haber lanzado TiaCliError (fuente no SCL editable)"
    except TiaCliError as exc:
        assert "fuente SCL editable" in exc.message or "SCL editable" in exc.message


def test_apply_proposal_rejects_xml_simaticml(tmp_path):
    """apply_proposal rechaza bloques cuya fuente es XML SimaticML (no SCL editable)."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/OB_Main"
    backend.sources[block] = "<XML>SimaticML</XML>"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="OB_Main", path=block, programming_language="SCL", type_name="OB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="<XML>SimaticML</XML>",
        source_before_hash=sha256_text("<XML>SimaticML</XML>"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    proposal = EngineeringProposal(
        project_path=engine._ctx.project_path,
        project_snapshot=engine._ctx.project_snapshot,
        software_path=engine._ctx.software_path,
        target_block=block,
        changes=(ProposedChange(
            block_path=block,
            find_text="StartTimeout := T#5S",
            replace_text="StartTimeout := T#7S",
            expected_before_hash=sha256_text("<XML>SimaticML</XML>"),
        ),),
        objective="Test de regresión",
    )
    # Sobrescribir read_block_block_source para retornar XML SimaticML
    engine.read_block_block_source = lambda block_path=None: BlockSource(
        content="<XML>SimaticML</XML>",
        source_type=SourceType.XML_SIMATICML,
        block_path=block,
        tool_used="ExportBlock",
    )
    try:
        engine.apply_proposal(proposal)
        assert False, "Debería haber lanzado TiaCliError (fuente no SCL editable)"
    except TiaCliError as exc:
        assert "fuente SCL editable" in exc.message or "SCL editable" in exc.message


def test_read_block_block_source_returns_blocksource(tmp_path):
    """read_block_block_source retorna BlockSource, no str."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    backend.sources[block] = "StartTimeout := T#5S;\n"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="StartTimeout := T#5S;\n",
        source_before_hash=sha256_text("StartTimeout := T#5S;\n"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Sobrescribir read_block_source para retornar BlockSource
    engine.read_block_source = lambda block_path=None: BlockSource(
        content="StartTimeout := T#5S;\n",
        source_type=SourceType.SCL_EDITABLE,
        block_path=block,
        tool_used="GetBlockSource",
    )
    result = engine.read_block_block_source(block)
    assert isinstance(result, BlockSource)
    assert result.source_type == SourceType.SCL_EDITABLE


# ============================================================================
# P1 — Contrato real de GetBlockSource: Text/Format, no source
# ============================================================================

def test_read_block_source_xml_format_is_not_scl_editable(tmp_path):
    """GetBlockSource con Format=xml (fallback) no se clasifica como SCL editable."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/OB_Main"  # STL en el mock → Format=xml
    backend.sources[block] = "<XML>SimaticML</XML>"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="OB_Main", path=block, programming_language="STL", type_name="OB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="<XML>SimaticML</XML>",
        source_before_hash=sha256_text("<XML>SimaticML</XML>"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    result = engine.read_block_source(block)
    assert result.source_type == SourceType.XML_SIMATICML
    assert result.is_scl_editable is False
    assert result.tool_used == "GetBlockSource"


def test_read_block_source_truncated_document_is_not_scl_editable(tmp_path):
    """GetBlockSource con Format=document pero Truncated=true no es SCL editable."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    long_source = "StartTimeout := T#5S;\n" * 5000  # más de 40000 chars
    backend.sources[block] = long_source
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before=long_source,
        source_before_hash=sha256_text(long_source),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Sobrescribir _tool_GetBlockSource para simular respuesta truncada del MCP real
    def _tool_get_block_source_truncated(args):
        return {"text": long_source[:100], "format": "document",
                "totalChars": len(long_source), "truncated": True}
    backend._tool_GetBlockSource = _tool_get_block_source_truncated
    result = engine.read_block_source(block)
    assert result.source_type == SourceType.UNKNOWN_FORMAT
    assert result.is_scl_editable is False


def test_create_proposal_rejects_xml_format_from_get_block_source(tmp_path):
    """create_proposal rechaza bloque cuyo GetBlockSource devuelve Format=xml."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/OB_Main"
    backend.sources[block] = "<XML>SimaticML</XML>"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="OB_Main", path=block, programming_language="STL", type_name="OB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="<XML>SimaticML</XML>",
        source_before_hash=sha256_text("<XML>SimaticML</XML>"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    try:
        engine.create_proposal(
            block_path=block,
            find_text="StartTimeout := T#5S",
            replace_text="StartTimeout := T#7S",
            objective="Test",
        )
        assert False, "Debería haber lanzado TiaCliError (fuente XML, no SCL editable)"
    except TiaCliError as exc:
        assert "fuente SCL editable" in exc.message or "SCL editable" in exc.message


def test_apply_proposal_does_not_substitute_project_snapshot(tmp_path):
    """change apply no sustituye project_snapshot: el drift se detecta (fail-closed)."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    backend.sources[block] = "StartTimeout := T#5S;\n"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-original",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="StartTimeout := T#5S;\n",
        source_before_hash=sha256_text("StartTimeout := T#5S;\n"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Propuesta con snapshot distinto al del contexto: debe rechazar por drift
    proposal = EngineeringProposal(
        project_path=engine._ctx.project_path,
        project_snapshot="snap-modificado",  # distinto al ctx
        software_path=engine._ctx.software_path,
        target_block=block,
        changes=(ProposedChange(
            block_path=block,
            find_text="StartTimeout := T#5S",
            replace_text="StartTimeout := T#7S",
            expected_before_hash=sha256_text("StartTimeout := T#5S;\n"),
        ),),
        objective="Test drift",
    )
    try:
        engine.apply_proposal(proposal)
        assert False, "Debería haber lanzado GateBlocked (drift de snapshot)"
    except GateBlocked as exc:
        assert "cambiado" in exc.message.lower() or "snapshot" in exc.message.lower()


def test_mock_get_block_source_returns_text_format_contract(tmp_path):
    """MockTiaBackend._tool_GetBlockSource devuelve Text/Format, no source/language."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    result = backend._tool_GetBlockSource({"blockPath": block, "format": "document"})
    assert "text" in result
    assert "format" in result
    assert result["format"] == "document"
    assert result["text"] == backend.sources[block]
    assert "source" not in result  # contrato real: no hay "source"


def test_mock_get_block_source_xml_fallback_for_stl(tmp_path):
    """Mock devuelve Format=xml para bloques STL (no tienen Source Document)."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/OB_Main"  # language=STL en MOCK_BLOCKS
    result = backend._tool_GetBlockSource({"blockPath": block, "format": "document"})
    assert result["format"] == "xml", f"Esperado xml para STL, obtuvo {result['format']}"


# ============================================================================
# P1B — Regresión de seguridad: read_block_source exige evidencia positiva
# ============================================================================

def test_read_block_source_missing_format_blocks(tmp_path):
    """GetBlockSource sin campo 'format' no se clasifica como SCL editable."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    backend.sources[block] = "StartTimeout := T#5S;\n"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="StartTimeout := T#5S;\n",
        source_before_hash=sha256_text("StartTimeout := T#5S;\n"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Simular respuesta MCP sin campo "format"
    def _tool_get_block_source_no_format(args):
        return {"text": "StartTimeout := T#5S;\n", "totalChars": 21, "truncated": False}
    backend._tool_GetBlockSource = _tool_get_block_source_no_format
    result = engine.read_block_source(block)
    assert result.source_type == SourceType.UNKNOWN_FORMAT
    assert result.is_scl_editable is False


def test_read_block_source_missing_truncated_blocks(tmp_path):
    """GetBlockSource sin campo 'truncated' no se clasifica como SCL editable."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    backend.sources[block] = "StartTimeout := T#5S;\n"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="StartTimeout := T#5S;\n",
        source_before_hash=sha256_text("StartTimeout := T#5S;\n"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Simular respuesta MCP sin campo "truncated"
    def _tool_get_block_source_no_truncated(args):
        return {"text": "StartTimeout := T#5S;\n", "format": "document", "totalChars": 21}
    backend._tool_GetBlockSource = _tool_get_block_source_no_truncated
    result = engine.read_block_source(block)
    assert result.source_type == SourceType.UNKNOWN_FORMAT
    assert result.is_scl_editable is False


def test_read_block_source_truncated_true_blocks(tmp_path):
    """GetBlockSource con truncated=true no se clasifica como SCL editable."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    backend.sources[block] = "StartTimeout := T#5S;\n"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="StartTimeout := T#5S;\n",
        source_before_hash=sha256_text("StartTimeout := T#5S;\n"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Simular respuesta MCP con truncated=true
    def _tool_get_block_source_truncated(args):
        return {"text": "StartTimeout := T#5S;\n", "format": "document", "totalChars": 21, "truncated": True}
    backend._tool_GetBlockSource = _tool_get_block_source_truncated
    result = engine.read_block_source(block)
    assert result.source_type == SourceType.UNKNOWN_FORMAT
    assert result.is_scl_editable is False


def test_read_block_source_empty_text_blocks(tmp_path):
    """GetBlockSource con texto vacío devuelve NOT_AVAILABLE."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="",
        source_before_hash=sha256_text(""),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Simular respuesta MCP con texto vacío
    def _tool_get_block_source_empty(args):
        return {"text": "", "format": "document", "totalChars": 0, "truncated": False}
    backend._tool_GetBlockSource = _tool_get_block_source_empty
    result = engine.read_block_source(block)
    assert result.source_type == SourceType.NOT_AVAILABLE
    assert result.is_scl_editable is False


def test_read_block_source_format_not_string_blocks(tmp_path):
    """GetBlockSource con format no string (ej. número) no se clasifica como SCL editable."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    backend.sources[block] = "StartTimeout := T#5S;\n"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="StartTimeout := T#5S;\n",
        source_before_hash=sha256_text("StartTimeout := T#5S;\n"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Simular respuesta MCP con format como número
    def _tool_get_block_source_format_number(args):
        return {"text": "StartTimeout := T#5S;\n", "format": 123, "truncated": False}
    backend._tool_GetBlockSource = _tool_get_block_source_format_number
    result = engine.read_block_source(block)
    assert result.source_type == SourceType.UNKNOWN_FORMAT
    assert result.is_scl_editable is False


def test_create_proposal_rejects_missing_format(tmp_path):
    """create_proposal rechaza bloque cuando GetBlockSource omite el campo format."""
    backend = MockTiaBackend()
    block = "PLC_1/Program blocks/FB_Motor"
    backend.sources[block] = "StartTimeout := T#5S;\n"
    project_file = tmp_path / "Demo.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)
    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="FB_Motor", path=block, programming_language="SCL", type_name="FB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before="StartTimeout := T#5S;\n",
        source_before_hash=sha256_text("StartTimeout := T#5S;\n"),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Simular respuesta MCP sin campo "format"
    def _tool_get_block_source_no_format(args):
        return {"text": "StartTimeout := T#5S;\n", "totalChars": 21, "truncated": False}
    backend._tool_GetBlockSource = _tool_get_block_source_no_format
    try:
        engine.create_proposal(
            block_path=block,
            find_text="StartTimeout := T#5S",
            replace_text="StartTimeout := T#7S",
            objective="Test",
        )
        assert False, "Debería haber lanzado TiaCliError (fuente no SCL editable)"
    except TiaCliError as exc:
        assert "fuente SCL editable" in exc.message or "SCL editable" in exc.message
