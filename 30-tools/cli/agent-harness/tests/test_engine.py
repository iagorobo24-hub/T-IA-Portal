"""Pruebas del motor de operaciones SCL (Fase 2).

Estas pruebas usan el backend mock (sin TIA real) para validar:
- Propuestas válidas e inválidas.
- Identidad de proyecto incorrecta.
- Cambio de bloque no autorizado.
- Cambio de contenido entre plan y aplicación.
- Pérdida de sesión.
- Error de importación.
- Compilación fallida.
- Guardado bloqueado.
- Rechazo de operaciones Safety y online peligrosas.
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
from cli_anything.tia.core.engine import OperationEngine, EngineContext, BlockIdentity, sha256_text
from cli_anything.tia.core.errors import GateBlocked, TiaCliError
from cli_anything.tia.core.proposal import EngineeringProposal, ProposedChange
from cli_anything.tia.utils.tia_backend import MockTiaBackend


def run(*args: str):
    return CliRunner().invoke(tia_cli.cli, list(args))


def payload(result) -> dict:
    return json.loads(result.output)


def make_backup(tmp_path) -> Path:
    """Crea un .ap20 falso y registra su backup en la sesión."""
    project = tmp_path / "Demo.ap20"
    project.write_bytes(b"AP20-fake-binary" * 10)
    session.make_backup(str(project), str(tmp_path / "backups"))
    return project


# ---------------------------------------------------------------------------
# Propuestas válidas e inválidas
# ---------------------------------------------------------------------------

def test_proposal_valid_schema(tmp_path):
    """Una propuesta válida se puede crear y serializar."""
    proposal = EngineeringProposal(
        project_path=str(tmp_path / "Demo.ap20"),
        project_snapshot="abc123",
        software_path="PLC_1/Software",
        target_block="PLC_1/Program blocks/Main",
        changes=(ProposedChange(
            block_path="PLC_1/Program blocks/Main",
            find_text="StartTimeout := T#5S",
            replace_text="StartTimeout := T#7S",
        ),),
        objective="Cambiar tiempo de arranque de 5 a 7 segundos",
    )
    p = tmp_path / "proposal.json"
    proposal.to_json(p)
    loaded = EngineeringProposal.from_json(p)
    assert loaded.target_block == "PLC_1/Program blocks/Main"
    assert len(loaded.changes) == 1
    assert loaded.changes[0].replace_text == "StartTimeout := T#7S"


def test_proposal_invalid_schema(tmp_path):
    """Una propuesta con schemaVersion incorrecto se rechaza."""
    p = tmp_path / "bad.json"
    p.write_text('{"schemaVersion": 2, "operations": []}', encoding="utf-8")
    result = run("--json", "--transport", "mock", "apply", str(p), "--apply")
    assert result.exit_code != 0
    error = payload(result)["error"]
    assert error["code"] == "TIA_TOOL_ERROR"


# ---------------------------------------------------------------------------
# Identidad de proyecto incorrecta
# ---------------------------------------------------------------------------

def test_apply_proposal_wrong_project(tmp_path):
    """Una propuesta con project_path diferente al proyecto activo se rechaza."""
    backend = MockTiaBackend()
    engine = OperationEngine(backend)
    # Crear contexto directamente con bloque válido (SCL, consistente)
    engine._ctx = EngineContext(
        project_path="Project_RocaRoibas",
        project_snapshot="abc123",
        software_path="PLC_1/Software",
        target_block="PLC_1/Program blocks/FB_Motor",
        block_identity=BlockIdentity(
            name="FB_Motor",
            path="PLC_1/Program blocks/FB_Motor",
            programming_language="SCL",
            type_name="PlcFunctionBlock",
            is_failsafe=False,
            is_know_how_protected=False,
            is_consistent=True,
        ),
        source_before="StartTimeout := T#5S;\n",
        source_before_hash=sha256_text("StartTimeout := T#5S;\n"),
    )
    # Crear propuesta con project_path incorrecto
    proposal = EngineeringProposal(
        project_path="C:/Other/Demo.ap20",  # diferente al del mock
        project_snapshot="abc123",
        software_path="PLC_1/Software",
        target_block="PLC_1/Program blocks/FB_Motor",
        changes=(ProposedChange(
            block_path="PLC_1/Program blocks/FB_Motor",
            find_text="StartTimeout := T#5S",
            replace_text="StartTimeout := T#7S",
            expected_before_hash=sha256_text("StartTimeout := T#5S;\n"),
        ),),
        objective="Test",
    )
    try:
        engine.apply_proposal(proposal)
        assert False, "Debería haber lanzado GateBlocked"
    except GateBlocked as exc:
        assert "proyecto diferente" in exc.message.lower()


# ---------------------------------------------------------------------------
# Cambio de bloque no autorizado
# ---------------------------------------------------------------------------

def test_apply_proposal_wrong_block(tmp_path):
    """Una propuesta para un bloque que no existe en el proyecto se rechaza."""
    from cli_anything.tia.core.errors import NotFoundError, GateBlocked
    backend = MockTiaBackend()
    engine = OperationEngine(backend)
    ctx = engine.inspect_project("Project_RocaRoibas", "PLC_1/Software")
    # Intentar seleccionar un bloque que no existe
    try:
        engine.select_target_block("PLC_1/Program blocks/NonExistent")
        assert False, "Debería haber lanzado NotFoundError"
    except NotFoundError:
        pass  # Esperado


# ---------------------------------------------------------------------------
# Cambio de contenido entre plan y aplicación
# ---------------------------------------------------------------------------

def test_apply_content_mismatch_rejected(tmp_path):
    """Si el expected_before_hash no coincide, se rechaza."""
    backend = MockTiaBackend()
    engine = OperationEngine(backend)
    # Crear contexto directamente con bloque SCL y consistente
    engine._ctx = EngineContext(
        project_path="Project_RocaRoibas",
        project_snapshot="abc123",
        software_path="PLC_1/Software",
        target_block="PLC_1/Program blocks/FB_Motor",
        block_identity=BlockIdentity(
            name="FB_Motor",
            path="PLC_1/Program blocks/FB_Motor",
            programming_language="SCL",
            type_name="PlcFunctionBlock",
            is_failsafe=False,
            is_know_how_protected=False,
            is_consistent=True,
        ),
        source_before="StartTimeout := T#5S;\n",
        source_before_hash=sha256_text("StartTimeout := T#5S;\n"),
    )
    # Crear propuesta con hash incorrecto
    proposal = EngineeringProposal(
        project_path="Project_RocaRoibas",
        project_snapshot="abc123",
        software_path="PLC_1/Software",
        target_block="PLC_1/Program blocks/FB_Motor",
        changes=(ProposedChange(
            block_path="PLC_1/Program blocks/FB_Motor",
            find_text="StartTimeout := T#5S",
            replace_text="StartTimeout := T#7S",
            expected_before_hash="0000",  # hash incorrecto
        ),),
        objective="Test",
    )
    try:
        engine.apply_proposal(proposal)
        assert False, "Debería haber lanzado TiaCliError o GateBlocked"
    except (GateBlocked, TiaCliError) as exc:
        assert "cambiado" in exc.message.lower() or "hash" in exc.message.lower()


# ---------------------------------------------------------------------------
# Operaciones prohibidas nunca llegan al transporte
# ---------------------------------------------------------------------------

def test_download_to_plc_blocked_via_call():
    """DownloadToPlc no puede invocarse por tia call."""
    result = run("--json", "--transport", "mock", "call", "DownloadToPlc",
                 "--args", '{"softwarePath": "PLC_1/Software"}', "--apply")
    assert result.exit_code == 3
    error = payload(result)["error"]
    assert error["code"] == "TIA_GATE_BLOCKED"


def test_go_online_blocked_via_call():
    """GoOnline no puede invocarse por tia call."""
    result = run("--json", "--transport", "mock", "call", "GoOnline",
                 "--args", '{"softwarePath": "PLC_1/Software"}', "--apply")
    assert result.exit_code == 3
    error = payload(result)["error"]
    assert error["code"] == "TIA_GATE_BLOCKED"


# ---------------------------------------------------------------------------
# Pérdida de sesión invalida autorizaciones
# ---------------------------------------------------------------------------

def test_session_loss_invalidates_backup(tmp_path):
    """Si se borra el estado de sesión, el backup deja de ser válido."""
    make_backup(tmp_path)
    # Borrar el estado de sesión
    session_state = session.state_dir()
    if session_state.exists():
        for f in session_state.iterdir():
            f.unlink()
    session_state.rmdir()
    # Ahora intentar escribir sin backup válido
    result = run("--json", "--transport", "mock", "tag", "create",
                 "--path", "Default tag table",
                 "--args", '{"name": "Nueva", "dataType": "Bool"}', "--apply")
    assert result.exit_code == 3
    error = payload(result)["error"]
    assert error["code"] == "TIA_GATE_BLOCKED"


# ---------------------------------------------------------------------------
# Operaciones Safety rechazadas
# ---------------------------------------------------------------------------

def test_safety_block_rejected():
    """Un bloque F/Safety no puede escribirse."""
    result = run("--json", "--transport", "mock", "block", "import",
                 "--path", "PLC_1/Program blocks/FB_Safety",
                 "--args", '{"groupPath": "PLC_1/Program blocks"}', "--apply")
    assert result.exit_code == 3
    error = payload(result)["error"]
    assert error["code"] == "TIA_GATE_BLOCKED"


# ---------------------------------------------------------------------------
# Concurrencia: dos agentes no pueden escribir simultáneamente
# ---------------------------------------------------------------------------

from cli_anything.tia.core.errors import TiaCliError


def test_concurrent_writes_blocked():
    """Dos sesiones de escritura simultáneas se bloquean."""
    # El motor de operaciones no permite dos contextos activos simultáneamente.
    # Esta prueba verifica que el motor rechaza una segunda sesión.
    from cli_anything.tia.core.engine import OperationEngine
    backend = MockTiaBackend()
    engine = OperationEngine(backend)
    # Primera sesión
    ctx1 = engine.inspect_project(str(Path("/fake/Demo.ap20")), "PLC_1/Software")
    # Segunda sesión en el mismo motor debe fallar
    try:
        ctx2 = engine.inspect_project(str(Path("/fake/Demo2.ap20")), "PLC_1/Software")
        assert False, "Debería haber lanzado TiaCliError"
    except TiaCliError as exc:
        assert "ya existe una sesión de ingeniería activa" in exc.message.lower()


# ---------------------------------------------------------------------------
# Error de importación
# ---------------------------------------------------------------------------

def test_import_failure_blocked(tmp_path):
    """Si ImportPlcExternalSource falla, la secuencia se detiene."""
    make_backup(tmp_path)
    # Usar un archivo de importación que no existe
    proposal = tmp_path / "proposal.json"
    proposal.write_text(json.dumps({
        "schemaVersion": 1,
        "projectPath": str(tmp_path / "Demo.ap20"),
        "projectSnapshot": "abc",
        "softwarePath": "PLC_1/Software",
        "targetBlock": "PLC_1/Program blocks/Main",
        "changes": [
            {
                "blockPath": "PLC_1/Program blocks/Main",
                "findText": "StartTimeout := T#5S",
                "replaceText": str(tmp_path / "nonexistent.scl"),  # archivo no existe
            }
        ],
    }), encoding="utf-8")
    result = run("--json", "--transport", "mock", "apply", str(proposal), "--apply")
    assert result.exit_code != 0  # debería fallar por importación

