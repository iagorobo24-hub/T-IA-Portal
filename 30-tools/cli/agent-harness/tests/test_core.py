"""Tests de contrato: sobre JSON, códigos de salida, estado y backup."""

from __future__ import annotations

import json

from click.testing import CliRunner

from cli_anything.tia import tia_cli
from cli_anything.tia.core import session
from cli_anything.tia.tia_cli import Cli, envelope


def _json(result) -> dict:
    return json.loads(result.output)


def test_envelope_has_stable_shape():
    cli = Cli(json_mode=True, transport="mock", server="inspect", server_cmd=None,
              server_args=[], timeout=30)
    ok = envelope("tree", data={"x": 1}, started=0, ctx=cli)
    assert ok["ok"] is True
    assert ok["data"] == {"x": 1}
    assert set(ok["meta"]) >= {"schemaVersion", "durationMs", "transport", "repoRoot"}
    bad = envelope("tree", error={"code": "TIA_ERROR", "message": "boom"}, started=0, ctx=cli)
    assert bad["ok"] is False
    assert "data" not in bad


def test_usage_error_exit_code_is_2():
    result = CliRunner().invoke(tia_cli.cli, ["--transport", "no-existe", "tree"])
    assert result.exit_code == 2


def test_save_without_apply_is_blocked_with_code_3():
    result = CliRunner().invoke(tia_cli.cli, ["--json", "--transport", "mock", "save"])
    assert result.exit_code == 3
    payload = _json(result)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "TIA_GATE_BLOCKED"


def test_main_propagates_exit_code_for_console_entry_point(capsys):
    # Regresión: con standalone_mode=False Click *devuelve* el código; ignorarlo
    # convertía un exit 3 en un 0 silencioso para cualquier agente que leyera $?.
    assert tia_cli.main(["--transport", "mock", "save", "--apply"]) == 3
    assert tia_cli.main(["--transport", "daemon", "tree"]) == 4
    out = capsys.readouterr()
    assert "TIA_GATE_BLOCKED" in out.err or "compilación" in out.err


def test_session_roundtrip_and_history_cap():
    for index in range(205):
        session.record(f"cmd{index}", status="ok")
    state = session.load_state()
    assert len(state["history"]) == 200
    assert state["history"][-1]["command"] == "cmd204"
    assert state["schemaVersion"] == session.SCHEMA_VERSION


def test_backup_copies_and_hashes(tmp_path):
    project = tmp_path / "Demo.ap20"
    project.write_bytes(b"AP20-fake-binary" * 10)
    result = session.make_backup(str(project), str(tmp_path / "backups"))
    assert result["bytes"] == len(b"AP20-fake-binary" * 10)
    assert len(result["sha256"]) == 64
    assert (tmp_path / "backups").is_dir()


def test_backup_rejects_non_project_file(tmp_path):
    bogus = tmp_path / "notes.txt"
    bogus.write_text("x", encoding="utf-8")
    try:
        session.make_backup(str(bogus))
    except ValueError as exc:
        assert "Extensión" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("debía rechazar el fichero")
