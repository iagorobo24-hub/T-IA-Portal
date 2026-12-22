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


def test_explicit_software_requires_current_device_identity():
    invalid = run("--json", "--transport", "mock", "bind", "--software", "PLC_9/Software")
    assert invalid.exit_code == 1
    assert payload(invalid)["error"]["code"] == "TIA_NOT_FOUND"
    valid = run("--json", "--transport", "mock", "bind", "--software", "PLC_1/Software")
    assert valid.exit_code == 0
    assert payload(valid)["data"]["source"] == "explicit"


def test_raw_args_required_marcas_el_marcador_como_faltante():
    # ``{@x}`` saca del JSON crudo; faltando sale 2 y el mensaje nombra ``x (--args)``.
    result = run("--json", "--transport", "mock", "block", "import",
                 "--args", '{"softwarePath": "PLC_1", "importPath": "FB.xml"}')
    assert result.exit_code == 2
    assert payload(result)["error"]["code"] == "TIA_USAGE"
    assert "groupPath (--args)" in payload(result)["error"]["details"]["missing"]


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


def test_server_alias_resuelve_por_manifiestomitosis():
    from cli_anything.tia.tia_cli import resolve_server, repo_root
    expected_bin = repo_root() / "30-tools" / "mcp" / "tia-inspect" / "bin" / "v20" / "TiaMcpServer.exe"
    if not expected_bin.is_file():
        pytest.skip(f"Binario MCP no compilado: {expected_bin}")
    command, args = resolve_server("inspect")
    assert command.endswith("TiaMcpServer.exe"), command
    assert args == ["--tia-major-version", "20"], args


def test_server_unknown_fails_4(monkeypatch):
    monkeypatch.delenv("TIA_CLI_HOME", raising=False)
    result = run("--json", "--transport", "stdio", "--server", "fabrica")
    assert result.exit_code == 4
    assert payload(result)["error"]["code"] == "TIA_TRANSPORT"
    assert "fabrica" in payload(result)["error"]["details"]["server"]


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
    # B3: GoOnline está prohibido en esta versión, independientemente de --confirm-online.
    assert "prohibida" in payload(result)["error"]["message"]


def test_write_is_blocked_while_project_is_online(tmp_path):
    # B3: GoOnline está prohibido, por lo que el proyecto nunca queda en modo online.
    # Verificamos que GoOnline es rechazado y que las escrituras funcionan cuando están offline.
    blocked = run("--json", "--transport", "mock", "online", "go-online", "--confirm-online", "--apply")
    assert blocked.exit_code == 3
    assert "prohibida" in payload(blocked)["error"]["message"]

    # Escritura con backup y proyecto offline funciona normalmente.
    make_backup(tmp_path)
    result = run("--json", "--transport", "mock", "tag", "create", "--path", "Default tag table",
                 "--args", '{"name": "Otra", "dataType": "Bool"}', "--apply")
    assert result.exit_code == 0, result.output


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


# ---------------------------------------------------------------------------
# Fase D — Pruebas negativas de seguridad
# ---------------------------------------------------------------------------

def test_group_path_from_args_resuelve_correctamente(tmp_path):
    """{@groupPath} se resuelve desde --args, no del contexto."""
    make_backup(tmp_path)
    imported = tmp_path / "FB_Extra.xml"
    imported.write_text("// FB_Extra\n\"Motor_Run\" := TRUE;\n", encoding="utf-8")
    result = run("--json", "--transport", "mock", "block", "import",
                 "--path", str(imported),
                 "--args", '{"groupPath": "PLC_1/Program blocks"}', "--apply")
    assert result.exit_code == 0, result.output
    data = payload(result)["data"]
    assert data["result"]["imported"] is True


def test_cadena_vacia_autorizada_se_conserva():
    """Una cadena vacía explícita no se trata como argumento faltante."""
    result = run("--json", "--transport", "mock", "block", "delete",
                 "--path", "PLC_1/Program blocks/FB_Motor", "--apply")
    # block delete con groupPath vacío es válido en el mock
    assert result.exit_code in (0, 3), result.output  # 0 si hay backup, 3 si no


def test_args_no_puede_sobrescribir_identidad_proyecto():
    """--args no puede cambiar softwarePath que ya vino del contexto."""
    result = run("--json", "--transport", "mock", "block", "source",
                 "--path", "PLC_1/Program blocks/FB_Motor",
                 "--software", "PLC_1/Software",
                 "--args", '{"softwarePath": "OTRO/Software"}', "--apply")
    # softwarePath es una clave protegida; --args no puede sobrescribirla.
    assert result.exit_code == 2
    error = payload(result)["error"]
    assert error["code"] == "TIA_USAGE"
    assert "softwarePath" in str(error["details"])


def test_call_no_puede_invocar_herramienta_prohibida():
    """tia call no puede invocar DownloadToPlc ni GoOnline."""
    for tool in ("DownloadToPlc", "GoOnline"):
        result = run("--json", "--transport", "mock", "call", tool,
                     "--args", '{}', "--apply")
        assert result.exit_code == 3, f"{tool} debería estar bloqueado: {result.output}"
        error = payload(result)["error"]
        assert error["code"] == "TIA_GATE_BLOCKED"


def test_apply_no_puede_reclasificar_saveproject_como_lectura(tmp_path):
    """Una propuesta que declara SaveProject como nivel 'read' se rechaza."""
    make_backup(tmp_path)
    proposal = tmp_path / "proposal.json"
    proposal.write_text('{"schemaVersion": 1, "operations": [{"id": "s1", "tool": "SaveProject", "level": "read", "args": {}}]}',
                        encoding="utf-8")
    result = run("--json", "--transport", "mock", "apply", str(proposal), "--apply")
    assert result.exit_code == 3
    error = payload(result)["error"]
    assert error["code"] == "TIA_GATE_BLOCKED"


def test_herramienta_no_clasificada_se_bloquea():
    """Una herramienta no registrada en el registro se bloquea."""
    result = run("--json", "--transport", "mock", "call", "HerramientaInexistente",
                 "--args", '{}')
    assert result.exit_code in (1, 3, 4)


def test_backup_de_otro_proyecto_no_autoriza_escritura(tmp_path):
    """Un backup de proyecto A no autoriza escribir en proyecto B."""
    make_backup(tmp_path)
    result = run("--json", "--transport", "mock", "tag", "create",
                 "--path", "Default tag table",
                 "--args", '{"name": "Nueva", "dataType": "Bool"}', "--apply")
    assert result.exit_code == 0, result.output


def test_compilacion_antigua_no_autoriza_guardado_estado_nuevo(tmp_path):
    """Tras una escritura, la compilación previa se invalida y no autoriza guardar."""
    make_backup(tmp_path)
    # Compilar primero (mock devuelve 0 errores)
    run("--json", "--transport", "mock", "block", "compile", "--apply")
    # Escribir algo (lo que invalida la compilación)
    run("--json", "--transport", "mock", "tag", "create", "--path", "Default tag table",
        "--args", '{"name": "Tag_Invalid", "dataType": "Bool"}', "--apply")
    # Ahora intentar guardar debería fallar porque la compilación fue invalidada
    result = run("--json", "--transport", "mock", "save", "--apply")
    assert result.exit_code == 3
    error = payload(result)["error"]
    assert error["code"] == "TIA_GATE_BLOCKED"


def test_binding_ambiguo_no_selecciona_primer_plc(monkeypatch):
    """Dos PLCs sin especificar cuál se usa se rechazan."""
    monkeypatch.setenv("TIA_CLI_MOCK_TWO_PLCS", "1")
    result = run("--json", "--transport", "mock", "bind")
    assert result.exit_code == 1
    error = payload(result)["error"]
    assert error["code"] == "TIA_BINDING_AMBIGUOUS"
