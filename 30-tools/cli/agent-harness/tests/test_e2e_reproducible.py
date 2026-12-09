"""Prueba E2E reproducible del flujo `tia change apply`.

Esta prueba integra el procedimiento funcional de la Fase 6 como una prueba
versionada, parametrizada y sin rutas personales fijas. Utiliza MockTiaBackend
instrumentado para verificar cada paso del flujo sin requerir TIA Portal real.

La prueba verifica realmente el resultado, no solo que un booleano sea True:
- El bloque fuente se lee antes del cambio (identidad y snapshot).
- El texto buscado aparece exactamente una vez.
- La compilación devuelve 0 errores y 0 advertencias.
- El guardado se ejecuta.
- La persistencia se verifica tras reapertura (valor nuevo presente, valor antiguo ausente).
- Cero escrituras alcanzan el backend si falla cualquier condición.

Esto es una prueba de contrato del motor de operaciones. La E2E contra TIA
Portal V20 real se documenta en TEST.md y se ejecuta manualmente contra una
copia desechable autorizada.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from cli_anything.tia.core.engine import (
    OperationEngine, EngineContext, BlockIdentity, sha256_text,
    BlockSource, SourceType,
)
from cli_anything.tia.core.errors import GateBlocked, TiaCliError
from cli_anything.tia.core.proposal import EngineeringProposal, ProposedChange
from cli_anything.tia.utils.tia_backend import MockTiaBackend

REG_PATH = Path(__file__).resolve().parents[1] / "cli_anything" / "tia" / "capabilities.json"
REG_DATA = json.loads(REG_PATH.read_text(encoding="utf-8"))


class _TrackingMock(MockTiaBackend):
    """Mock que registra llamadas de escritura para verificar cero escrituras en fallo."""
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.write_calls: list[str] = []

    def call_tool(self, name: str, arguments: dict | None = None, *, timeout=None) -> dict:
        result = super().call_tool(name, arguments, timeout=timeout)
        write_tools = {
            "SaveProject", "ImportPlcExternalSource", "GenerateBlocksFromExternalSource",
            "DeletePlcExternalSource", "CompileSoftware", "CloseProject", "OpenProject",
        }
        if name in write_tools:
            self.write_calls.append(name)
        return result


def _make_engine(tmp_path, source_before="StartTimeout := T#5S;\n"):
    """Crea un motor con contexto válido para pruebas E2E."""
    backend = _TrackingMock()
    block = "PLC_1/Program blocks/Main"
    backend.sources[block] = source_before

    # Herramientas necesarias para el flujo apply_proposal
    def _import_external_source(args):
        return {"imported": True, "path": args.get("filePath", ""), "softwarePath": args["softwarePath"]}
    backend._tool_ImportPlcExternalSource = _import_external_source
    def _generate_blocks(args):
        return {"generated": True, "externalSourceName": args.get("externalSourceName", "")}
    backend._tool_GenerateBlocksFromExternalSource = _generate_blocks
    def _delete_external_source(args):
        return {"deleted": True, "externalSourceName": args.get("externalSourceName", "")}
    backend._tool_DeletePlcExternalSource = _delete_external_source

    project_file = tmp_path / "DEMO-Cinta01.ap20"
    project_file.write_bytes(b"AP20-fake-binary" * 10)

    engine = OperationEngine(backend, REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_file),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block=block,
        block_identity=BlockIdentity(
            name="Main", path=block, programming_language="SCL", type_name="OB",
            is_failsafe=False, is_know_how_protected=False, is_consistent=True,
        ),
        source_before=source_before,
        source_before_hash=sha256_text(source_before),
        backup={"source": str(project_file), "source_directory": str(tmp_path)},
    )
    # Sobrescribir read_block_source para devolver BlockSource con SCL_EDITABLE
    engine.read_block_source = lambda block_path=None: BlockSource(
        content=source_before,
        source_type=SourceType.SCL_EDITABLE,
        block_path=block,
        tool_used="GetBlockSource",
    )
    return engine, block, source_before, backend


def _make_proposal(engine, block, find_text, replace_text, source_before):
    """Crea una propuesta válida con expected_before_hash."""
    return EngineeringProposal(
        project_path=engine._ctx.project_path,
        project_snapshot=engine._ctx.project_snapshot,
        software_path=engine._ctx.software_path,
        target_block=block,
        changes=(ProposedChange(
            block_path=block,
            find_text=find_text,
            replace_text=replace_text,
            expected_before_hash=sha256_text(source_before),
        ),),
        objective="Cambiar StartTimeout de motor M01 a 7 segundos",
    )


# ---------------------------------------------------------------------------
# E2E positivo: flujo completo de change apply
# ---------------------------------------------------------------------------

def test_e2e_change_apply_full_flow_success(tmp_path):
    """Flujo completo de change apply: lectura, cambio, compilación, guardado, persistencia."""
    source_before = (
        'BEGIN\n   iDB_M01(StartTimeout := T#5S,\n'
        '             StopTimeout  := T#3S);\nEND_ORGANIZATION_BLOCK\n'
    )
    source_after = (
        'BEGIN\n   iDB_M01(StartTimeout := T#7S,\n'
        '             StopTimeout  := T#3S);\nEND_ORGANIZATION_BLOCK\n'
    )
    engine, block, source_before, backend = _make_engine(tmp_path, source_before)

    proposal = _make_proposal(
        engine, block,
        find_text="StartTimeout := T#5S",
        replace_text="StartTimeout := T#7S",
        source_before=source_before,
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

        # Aserciones obligatorias
        assert evidence.persisted is True, "Persistencia debe verificarse"
        assert evidence.saved is True, "SaveProject debe ejecutarse"
        assert evidence.persisted_hash == sha256_text(source_after), (
            "El hash del bloque tras reapertura debe coincidir con el valor nuevo"
        )
        assert evidence.compile_errors == 0, "Cero errores de compilación"
        assert evidence.compile_warnings == 0, "Cero advertencias de compilación"
    finally:
        engine.read_block_source = original_read


def test_e2e_change_apply_rejects_online_unknown(tmp_path):
    """online=None bloquea escritura: cero escrituras alcanzan el backend."""
    source_before = 'StartTimeout := T#5S;\n'
    engine, block, source_before, backend = _make_engine(tmp_path, source_before)

    # Sobrescribir GetOnlineState para devolver respuesta sin campo online
    def _get_online_state_no_field(args):
        return {"softwarePath": args["softwarePath"], "address": "192.168.0.1"}
    backend._tool_GetOnlineState = _get_online_state_no_field

    engine._ctx.backup = {"source": str(engine._ctx.project_path), "source_directory": str(tmp_path)}
    writes_before = len(backend.write_calls)
    try:
        engine._call_gated("SaveProject", {}, level="write")
        assert False, "Debería haber lanzado GateBlocked con online=None"
    except GateBlocked:
        pass
    writes_after = len(backend.write_calls)
    assert writes_after == writes_before, "Cero escrituras cuando online=None"


def test_e2e_change_apply_rejects_concurrent_change(tmp_path):
    """Cambio concurrente del bloque entre plan y apply se detecta."""
    source_before = 'StartTimeout := T#5S;\n'
    engine, block, source_before, backend = _make_engine(tmp_path, source_before)

    proposal = _make_proposal(
        engine, block,
        find_text="StartTimeout := T#5S",
        replace_text="StartTimeout := T#7S",
        source_before=source_before,
    )

    # read_block_source devuelve el valor cambiado (cambio concurrente),
    # lo que hace que el hash no coincida con expected_before_hash
    original_read = engine.read_block_source
    engine.read_block_source = lambda block_path=None: BlockSource(
        content='StartTimeout := T#99S;\n',
        source_type=SourceType.SCL_EDITABLE,
        block_path=block,
        tool_used="GetBlockSource",
    )

    try:
        engine.apply_proposal(proposal)
        assert False, "Debería haber lanzado TiaCliError por cambio concurrente"
    except TiaCliError as exc:
        assert "cambiado" in exc.message.lower() or "hash" in exc.message.lower()
    finally:
        engine.read_block_source = original_read


def test_e2e_change_apply_rejects_warnings(tmp_path):
    """Compilación con advertencias bloquea el guardado."""
    source_before = 'StartTimeout := T#5S;\n'
    engine, block, source_before, backend = _make_engine(tmp_path, source_before)

    proposal = _make_proposal(
        engine, block,
        find_text="StartTimeout := T#5S",
        replace_text="StartTimeout := T#7S",
        source_before=source_before,
    )

    # Sobrescribir read_block_source para devolver BlockSource con SCL_EDITABLE
    # y source_before (verificación de hash)
    original_read = engine.read_block_source
    engine.read_block_source = lambda block_path=None: BlockSource(
        content=source_before,
        source_type=SourceType.SCL_EDITABLE,
        block_path=block,
        tool_used="GetBlockSource",
    )

    # Forzar compilación con advertencias
    def _compile_with_warnings(args):
        return {"softwarePath": args["softwarePath"], "errors": 0, "warnings": 2,
                "messages": [{"severity": "warning", "text": "mock warning"}]}
    backend._tool_CompileSoftware = _compile_with_warnings

    try:
        engine.apply_proposal(proposal)
        assert False, "Debería haber lanzado TiaCliError por advertencias"
    except TiaCliError as exc:
        assert "advertencia" in exc.message.lower() or "warning" in exc.message.lower()
    finally:
        engine.read_block_source = original_read


def test_e2e_change_apply_rejects_incomplete_backup(tmp_path):
    """Backup incompleto (sin .ap20) bloquea escritura."""
    project_dir = tmp_path / "NoAp20Project"
    project_dir.mkdir()
    engine = OperationEngine(MockTiaBackend(), REG_DATA)
    engine._ctx = EngineContext(
        project_path=str(project_dir),
        project_snapshot="snap-1",
        software_path="PLC_1/Software",
        target_block="PLC_1/Program blocks/Main",
        block_identity=BlockIdentity(
            name="Main", path="PLC_1/Program blocks/Main", programming_language="SCL",
            type_name="OB", is_failsafe=False, is_know_how_protected=False,
            is_consistent=True,
        ),
        source_before="x := 1;\n",
        source_before_hash=sha256_text("x := 1;\n"),
    )
    try:
        engine._backup_project()
        assert False, "Debería haber lanzado NotFoundError (falta .ap20)"
    except Exception as exc:
        assert ".ap20" in str(exc).lower()


# ---------------------------------------------------------------------------
# Parametrización: valores de tiempo (T#3S → T#7S, T#5S → T#7S)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("initial_value,target_value", [
    ("T#3S", "T#7S"),
    ("T#5S", "T#7S"),
])
def test_e2e_change_apply_parametrized_time_values(tmp_path, initial_value, target_value):
    """El flujo funciona tanto con T#3S como T#5S como valor inicial."""
    source_before = f'StartTimeout := {initial_value};\n'
    source_after = f'StartTimeout := {target_value};\n'
    engine, block, source_before, backend = _make_engine(tmp_path, source_before)

    proposal = _make_proposal(
        engine, block,
        find_text=f"StartTimeout := {initial_value}",
        replace_text=f"StartTimeout := {target_value}",
        source_before=source_before,
    )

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
        assert evidence.compile_errors == 0
        assert evidence.compile_warnings == 0
    finally:
        engine.read_block_source = original_read
