"""Tests del plano de control (v0.2): binding, registro, apply/verify y export."""

from __future__ import annotations

import json

import pytest
from click.testing import CliRunner

from cli_anything.tia import tia_cli
from cli_anything.tia.core import registry, session
from cli_anything.tia.utils import binding as binding_mod
from cli_anything.tia.utils.tia_backend import MockTiaBackend


def run(*args: str):
    return CliRunner().invoke(tia_cli.cli, list(args))


def payload(result) -> dict:
    return json.loads(result.output)


def make_backup(tmp_path) -> None:
    project = tmp_path / "Demo.ap20"
    project.write_bytes(b"ap20")
    session.make_backup(str(project), str(tmp_path / "backups"))


def write_proposal(tmp_path, operations: list[dict]):
    path = tmp_path / "proposal.json"
    path.write_text(json.dumps({"schemaVersion": 1, "operations": operations}), encoding="utf-8")
    return path


# -- binding ----------------------------------------------------------------

def test_binding_resolves_the_plc_not_the_hmi():
    result = run("--json", "--transport", "mock", "bind")
    assert result.exit_code == 0
    data = payload(result)["data"]
    assert data["softwarePath"] == "PLC_1/Software"
    assert data["kind"] == "plc"


def test_binding_kind_hmi_resolves_hmi_software():
    result = run("--json", "--transport", "mock", "bind", "--kind", "hmi")
    data = payload(result)["data"]
    assert data["softwarePath"] == "HMI_1/Software"


def test_binding_refuses_to_guess_between_two_plcs(monkeypatch):
    monkeypatch.setenv("TIA_CLI_MOCK_TWO_PLCS", "1")
    result = run("--json", "--transport", "mock", "bind")
    assert result.exit_code == 1
    assert payload(result)["error"]["code"] == "TIA_BINDING_AMBIGUOUS"
    assert len(payload(result)["error"]["details"]["candidates"]) == 2


def test_explicit_software_wins():
    result = run("--json", "--transport", "mock", "bind", "--software", "PLC_9/Software")
    assert payload(result)["data"]["source"] == "explicit"


def test_candidates_ignore_untyped_strings():
    payload_ = {"devices": [{"name": "X", "path": "a/b", "note": "PLC_1/Software"}]}
    # Sin tipo declarado, sólo vale la heurística: aquí no hay device PLC tipado.
    assert binding_mod.candidates(payload_) == ["PLC_1/Software"]


# -- registro y cobertura ---------------------------------------------------

def test_registry_verbs_are_resolvable_against_live_roster():
    result = run("--json", "--transport", "mock", "capabilities", "--check")
    assert result.exit_code == 0, result.output
    data = payload(result)["data"]
    assert data["declared"] >= 50
    assert data["available"] == data["declared"]
    assert data["verifiedMissing"] == []


def test_capabilities_detects_roster_drift(monkeypatch):
    monkeypatch.setenv("TIA_CLI_MOCK_OMIT_TOOLS", "GetTags")
    result = run("--json", "--transport", "mock", "capabilities", "--check")
    assert result.exit_code == 1
    data = payload(result)["data"]
    assert "tag list" in data["missing"]
    assert "tag list" in data["verifiedMissing"]


def test_verb_missing_from_roster_fails_closed(monkeypatch):
    monkeypatch.setenv("TIA_CLI_MOCK_OMIT_TOOLS", "GetTags")
    result = run("--json", "--transport", "mock", "tag", "list")
    assert result.exit_code == 1
    assert payload(result)["error"]["code"] == "TIA_TOOL_ERROR"


def test_verb_requires_its_argument_with_code_2():
    result = run("--json", "--transport", "mock", "block", "source")
    assert result.exit_code == 2
    error = payload(result)["error"]
    assert error["code"] == "TIA_USAGE"
    assert "blockPath" in error["details"]["missing"]


def test_every_verb_has_a_level_and_tools():
    reg = registry.load()
    for verb in registry.iter_verbs(reg):
        assert verb.level in {"read", "write", "online", "danger"}, verb.key
        assert verb.tools, verb.key
        assert verb.args is not None


# -- compuertas de los verbos ----------------------------------------------

def test_write_verb_preview_is_gate_3_with_would_call():
    result = run("--json", "--transport", "mock", "tag", "create", "--path", "Default tag table",
                 "--args", '{"name": "Nueva"}')
    assert result.exit_code == 3
    data = payload(result)["data"]
    assert data["applied"] is False
    assert data["preview"]["tool"] == "CreateTag"


def test_write_verb_requires_backup(tmp_path):
    result = run("--json", "--transport", "mock", "tag", "create", "--path", "Default tag table",
                 "--args", '{"name": "Nueva"}', "--apply")
    assert result.exit_code == 3
    assert payload(result)["error"]["code"] == "TIA_GATE_BLOCKED"


def test_write_verb_succeeds_with_backup(tmp_path):
    make_backup(tmp_path)
    result = run("--json", "--transport", "mock", "tag", "create", "--path", "Default tag table",
                 "--args", '{"name": "Nueva", "dataType": "Bool"}', "--apply")
    assert result.exit_code == 0, result.output
    assert payload(result)["data"]["result"]["created"] is True
    listed = payload(run("--json", "--transport", "mock", "tag", "list"))["data"]["result"]["tags"]
    assert any(tag["name"] == "Nueva" for tag in listed)


def test_online_gate_blocks_go_online_without_confirmation():
    result = run("--json", "--transport", "mock", "online", "go-online", "--apply")
    assert result.exit_code == 3
    assert "confirm-online" in payload(result)["error"]["message"].lower().replace("_", "-")


def test_write_is_blocked_while_project_is_online(tmp_path):
    make_backup(tmp_path)
    assert run("--transport", "mock", "online", "go-online", "--confirm-online", "--apply").exit_code == 0
    blocked = run("--json", "--transport", "mock", "tag", "create", "--path", "Default tag table",
                  "--args", '{"name": "Otra"}', "--apply")
    assert blocked.exit_code == 3
    assert "ONLINE" in payload(blocked)["error"]["message"]
    # Limpieza del estado online persistido del mock.
    assert run("--transport", "mock", "online", "go-offline", "--confirm-online", "--apply").exit_code == 0


# -- apply ------------------------------------------------------------------

def test_apply_preview_does_not_execute(tmp_path):
    proposal = write_proposal(tmp_path, [{"id": "a", "tool": "CreateTag", "level": "write",
                                          "args": {"softwarePath": "{softwarePath}",
                                                   "name": "DesdeApply"}}])
    result = run("--json", "--transport", "mock", "apply", str(proposal))
    assert result.exit_code == 3
    assert payload(result)["data"]["applied"] is False
    tags = payload(run("--json", "--transport", "mock", "tag", "list"))["data"]["result"]["tags"]
    assert not any(tag["name"] == "DesdeApply" for tag in tags)


def test_apply_requires_backup_for_write_operations(tmp_path):
    proposal = write_proposal(tmp_path, [{"id": "a", "tool": "CreateTag", "level": "write",
                                          "args": {"softwarePath": "{softwarePath}", "name": "X"}}])
    result = run("--json", "--transport", "mock", "apply", str(proposal), "--apply")
    assert result.exit_code == 3
    assert "backup" in payload(result)["error"]["message"].lower()


def test_apply_executes_writes_evidence_and_verifies(tmp_path):
    make_backup(tmp_path)
    imported = tmp_path / "FB_Extra.xml"
    imported.write_text('// FB_Extra\n"Motor_Run" := TRUE;\n', encoding="utf-8")
    proposal = write_proposal(tmp_path, [
        {"id": "create", "tool": "CreateTag", "level": "write",
         "args": {"softwarePath": "{softwarePath}", "name": "Tag_Aplicado", "dataType": "Bool"}},
        {"id": "import", "tool": "ImportBlock", "level": "write",
         "args": {"softwarePath": "{softwarePath}", "importPath": str(imported),
                  "groupPath": "PLC_1/Program blocks"},
         "expect": {"path": "PLC_1/Program blocks/FB_Extra", "contains": "FB_Extra"}},
    ])
    result = run("--json", "--transport", "mock", "apply", str(proposal), "--apply")
    assert result.exit_code == 0, result.output
    data = payload(result)["data"]
    assert data["status"] == "ok"
    assert [op["status"] for op in data["operations"]] == ["ok", "ok"]
    evidence = json.loads(open(data["evidence"], encoding="utf-8").read())
    assert evidence["status"] == "ok"
    assert len(evidence["operations"]) == 2
    last_apply = session.load_state()["lastApply"]
    assert "PLC_1/Program blocks/FB_Extra" in last_apply["hashes"]


def test_apply_stops_on_verification_failure(tmp_path):
    make_backup(tmp_path)
    imported = tmp_path / "FB_Roto.xml"
    imported.write_text("// otra cosa", encoding="utf-8")
    proposal = write_proposal(tmp_path, [
        {"id": "import", "tool": "ImportBlock", "level": "write",
         "args": {"softwarePath": "{softwarePath}", "importPath": str(imported),
                  "groupPath": "PLC_1/Program blocks"},
         "expect": {"path": "PLC_1/Program blocks/FB_Roto", "contains": "NO_ESTA"}},
        {"id": "never", "tool": "SaveProject", "level": "write", "args": {}},
    ])
    result = run("--json", "--transport", "mock", "apply", str(proposal), "--apply")
    assert result.exit_code == 1
    data = payload(result)["data"]
    assert data["status"] == "verification_failed"
    assert len(data["operations"]) == 1  # fail-stop: la segunda no se intenta


def test_verify_detects_missing_content():
    result = run("--json", "--transport", "mock", "verify",
                 "--path", "PLC_1/Program blocks/FB_Motor", "--contains", "NO_EXISTE")
    assert result.exit_code == 1
    assert payload(result)["data"]["ok"] is False


# -- export y deriva --------------------------------------------------------

def test_export_writes_manifest_and_checks_clean(tmp_path):
    out = tmp_path / "src"
    first = run("--json", "--transport", "mock", "export", "--out", str(out))
    assert first.exit_code == 0, first.output
    assert (out / "export-manifest.json").is_file()
    clean = run("--json", "--transport", "mock", "export", "--out", str(out), "--check")
    assert clean.exit_code == 0, clean.output
    assert payload(clean)["data"]["ok"] is True


def test_export_check_detects_local_edit(tmp_path):
    out = tmp_path / "src"
    run("--transport", "mock", "export", "--out", str(out))
    target = out / "blocks" / "FB_Motor.xml"
    target.write_text(target.read_text(encoding="utf-8") + "editado", encoding="utf-8")
    checked = run("--json", "--transport", "mock", "export", "--out", str(out), "--check")
    assert checked.exit_code == 1
    data = payload(checked)["data"]
    assert {"file": "blocks/FB_Motor.xml", "state": "modified"} in data["localEdits"]


def test_export_check_detects_project_drift_after_write(tmp_path):
    make_backup(tmp_path)
    out = tmp_path / "src"
    run("--transport", "mock", "export", "--out", str(out))
    imported = tmp_path / "FB_Motor.xml"
    imported.write_text("// FB_Motor modificado en el proyecto\n", encoding="utf-8")
    written = run("--json", "--transport", "mock", "block", "import", "--path", str(imported),
                  "--args", '{"groupPath": "PLC_1/Program blocks"}', "--apply")
    assert written.exit_code == 0, written.output
    checked = run("--json", "--transport", "mock", "export", "--out", str(out), "--check")
    assert checked.exit_code == 1
    assert payload(checked)["data"]["projectDrift"] == ["blocks/FB_Motor.xml"]


def test_export_check_without_manifest_is_not_found(tmp_path):
    result = run("--json", "--transport", "mock", "export", "--out", str(tmp_path / "vacio"), "--check")
    assert result.exit_code == 1
    assert payload(result)["error"]["code"] == "TIA_NOT_FOUND"
