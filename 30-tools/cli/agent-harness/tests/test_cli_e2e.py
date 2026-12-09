"""E2E del CLI contra el motor sintético, por los dos transportes reales.

No requiere TIA Portal, Openness ni .NET: el objetivo es verificar el contrato que
consume el agente (sobres, códigos, compuertas, sesión persistente). La verificación
contra TIA real está descrita en ``TEST.md`` como pendiente de host.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from click.testing import CliRunner

from cli_anything.tia import tia_cli
from cli_anything.tia.utils import daemon as daemon_mod

HARNESS = Path(__file__).resolve().parents[1]
MOCK_SERVER = Path(__file__).resolve().parent / "mock_mcp_server.py"


def run(*args: str):
    return CliRunner().invoke(tia_cli.cli, list(args))


def payload(result) -> dict:
    return json.loads(result.output)


# -- transporte mock --------------------------------------------------------

def test_doctor_reports_ready_environment():
    result = run("--json", "--transport", "mock", "doctor")
    assert result.exit_code == 0
    data = payload(result)["data"]
    assert data["ok"] is True
    assert data["openness"]["opennessVersion"] == "V20"


def test_tree_returns_real_paths():
    result = run("--json", "--transport", "mock", "tree")
    assert result.exit_code == 0
    data = payload(result)["data"]
    assert data["tree"]["name"] == "Project_RocaRoibas"
    assert any(child["path"] == "PLC_1" for child in data["tree"]["children"])


def test_blocks_and_tags_expose_safety_flags():
    blocks = payload(run("--json", "--transport", "mock", "blocks"))["data"]
    tags = payload(run("--json", "--transport", "mock", "tags"))["data"]
    assert blocks["count"] == 3
    assert all("isFailsafe" in block for block in blocks["blocks"])
    assert tags["count"] == 3
    assert all("isSafety" in tag for tag in tags["tags"])


def test_block_read_unknown_path_is_a_tool_error():
    result = run("--json", "--transport", "mock", "block", "read", "--path", "PLC_1/Nope")
    assert result.exit_code == 1
    assert payload(result)["error"]["code"] == "TIA_TOOL_ERROR"


def test_compile_then_save_is_allowed():
    compiled = run("--json", "--transport", "mock", "compile")
    assert compiled.exit_code == 0
    assert payload(compiled)["data"]["saveAllowed"] is True
    saved = run("--json", "--transport", "mock", "save", "--apply")
    assert saved.exit_code == 0
    assert payload(saved)["data"]["applied"] is True


def test_save_is_blocked_when_last_compile_failed(monkeypatch):
    # Seam del motor sintético: la compilación no queda en 0/0.
    monkeypatch.setenv("TIA_CLI_MOCK_FORCE_ERRORS", "2")
    failed = run("--json", "--transport", "mock", "compile")
    assert failed.exit_code == 1
    assert payload(failed)["data"]["saveAllowed"] is False
    save = run("--json", "--transport", "mock", "save", "--apply")
    assert save.exit_code == 3
    error = payload(save)["error"]
    assert error["code"] == "TIA_GATE_BLOCKED"
    assert error["details"]["lastCompile"]["errors"] == 2


def test_call_refuses_mutating_tool_without_apply():
    result = run("--json", "--transport", "mock", "call", "SaveProject")
    assert result.exit_code == 3
    assert payload(result)["error"]["code"] == "TIA_GATE_BLOCKED"


def test_download_requires_second_key_for_hardware():
    blocked = run("--json", "--transport", "mock", "download", "--target", "PLC_1516", "--apply")
    assert blocked.exit_code == 3
    # B3: todas las descargas están bloqueadas en esta versión, incluso PLCSIM.
    simulated = run("--json", "--transport", "mock", "download", "--target", "PLCSIM", "--apply")
    assert simulated.exit_code == 3


def test_skill_points_to_readable_file():
    result = run("--json", "--transport", "mock", "skill")
    path = Path(payload(result)["data"]["path"])
    assert path.is_file()
    assert "name:" in path.read_text(encoding="utf-8")


# -- transporte stdio contra un servidor MCP real ---------------------------

def test_stdio_transport_talks_jsonrpc_to_a_subprocess():
    result = run("--json", "--transport", "stdio", "--server-cmd", sys.executable,
                 "--server-arg", str(MOCK_SERVER), "tree")
    assert result.exit_code == 0, result.output
    assert payload(result)["data"]["tree"]["name"] == "Project_RocaRoibas"


def test_stdio_tools_roster_and_schema():
    roster = payload(run("--json", "--transport", "stdio", "--server-cmd", sys.executable,
                         "--server-arg", str(MOCK_SERVER), "tools", "list"))
    names = {tool["name"] for tool in roster["data"]["tools"]}
    assert {"Doctor", "GetProjectTree", "CompileSoftware"} <= names
    schema = payload(run("--json", "--transport", "stdio", "--server-cmd", sys.executable,
                         "--server-arg", str(MOCK_SERVER), "tools", "schema", "GetBlocks"))
    assert schema["data"]["name"] == "GetBlocks"


def test_stdio_with_missing_binary_is_a_transport_error():
    result = run("--json", "--transport", "stdio", "--server-cmd", "no-existe-tia.exe", "tree")
    assert result.exit_code == 4
    assert payload(result)["error"]["code"] == "TIA_TRANSPORT"


# -- daemon -----------------------------------------------------------------

def test_daemon_keeps_one_session_across_commands():
    env = os.environ.copy()
    proc = subprocess.Popen(
        [sys.executable, "-m", "cli_anything.tia.tia_cli", "daemon", "serve",
         "--transport", "mock"],
        cwd=str(HARNESS), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if daemon_mod.status().get("running"):
                break
            time.sleep(0.2)
        else:
            raise AssertionError("el daemon no arrancó: " + (proc.stderr.read() if proc.stderr else ""))

        first = run("--json", "--transport", "daemon", "tree")
        second = run("--json", "--transport", "daemon", "blocks")
        assert first.exit_code == 0, first.output
        assert second.exit_code == 0, second.output
        assert payload(second)["data"]["count"] == 3
        assert payload(first)["meta"]["transport"] == "daemon"

        # Instancia única: un segundo daemon no debe arrancar.
        second = subprocess.run(
            [sys.executable, "-m", "cli_anything.tia.tia_cli", "daemon", "serve", "--transport", "mock"],
            cwd=str(HARNESS), env=env, capture_output=True, text=True, timeout=30,
        )
        assert second.returncode == 0
        assert "ya hay un daemon" in second.stdout

        assert daemon_mod.stop() is True
        proc.wait(timeout=15)
    finally:
        if proc.poll() is None:
            proc.kill()
