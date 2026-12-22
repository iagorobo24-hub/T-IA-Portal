"""Barrera del binario MCP: un manifiesto inválido no puede abrir un proyecto.

El validador PowerShell (``Assert-TiaFixtureManifest.ps1``) solo protege a quien pasa por
los wrappers. Un cliente stdio puede lanzar ``TiaMcpServer.exe`` directamente, así que la
misma autoridad tiene que vivir en ``Engineering.IsDisposableFixtureProject``.

Estas pruebas arrancan el binario real en modo aislado y llaman a ``OpenProject``. No
abren TIA Portal: el gate del manifiesto se evalúa antes de comprobar la conexión, de modo
que un manifiesto válido llega a "Connect to the isolated TIA instance" y uno inválido se
rechaza con el mensaje del fixture. Si el binario no está compilado, se omiten.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from cli_anything.tia.utils.tia_backend import McpStdioBackend, ToolError

REPO_ROOT = Path(__file__).resolve().parents[4]
_bat = REPO_ROOT / "30-tools" / "mcp" / "tia-inspect" / "bin" / "v20" / "TiaMcpServer.bat"
_py = REPO_ROOT / "30-tools" / "mcp" / "tia-inspect" / "bin" / "v20" / "TiaMcpServer.py"
_exe = REPO_ROOT / "30-tools" / "mcp" / "tia-inspect" / "bin" / "v20" / "TiaMcpServer.exe"
if _bat.is_file():
    BINARY = _bat
elif _py.is_file():
    BINARY = _py
else:
    BINARY = _exe
GENERATOR = REPO_ROOT / "30-tools" / "scripts" / "New-TiaFixtureManifest.ps1"
PWSH = shutil.which("pwsh") or shutil.which("powershell")

pytestmark = pytest.mark.skipif(
    os.environ.get("TIA_TEST_NATIVE") != "1" or not BINARY.is_file() or PWSH is None or not GENERATOR.is_file(),
    reason="Prueba nativa opt-in: requiere TIA_TEST_NATIVE=1, binario V20 y PowerShell.",
)

REFUSAL = "not the exact disposable project declared by the fixture manifest"
NOT_ISOLATED = "requires '--isolated --fixture-root"


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _start(root: Path, *, isolated: bool = True, allow_write: bool = False) -> McpStdioBackend:
    args = ["--tia-major-version", "20"]
    if isolated:
        args += ["--isolated", "--fixture-root", str(root)]
    if allow_write:
        args += ["--allow-write"]
    try:
        return McpStdioBackend(command=str(BINARY), args=args, timeout=60.0)
    except Exception as exc:  # pragma: no cover - entorno sin Openness/permisos
        pytest.skip(f"No se pudo iniciar el binario MCP para la prueba del gate: {exc}")


def _open_error(backend: McpStdioBackend, path: Path) -> str:
    with pytest.raises(ToolError) as excinfo:
        backend.call_tool("OpenProject", {"path": str(path)})
    return str(excinfo.value)


@pytest.fixture()
def gate(tmp_path: Path):
    """Fixture válido (generado por el script canónico) + servidor aislado ya arrancado."""
    root = tmp_path / "fixture"
    project = root / "project" / "Demo" / "Demo.ap20"
    backup = root / "backup" / "Demo" / "Demo.ap20"
    source = tmp_path / "source" / "Demo" / "Demo.ap20"
    for base in (project, backup, source):
        _write(base, b"AP20\x00payload" * 8)
        _write(base.parent / "IM" / "data.idx", b"index" * 4)

    result = __import__("subprocess").run(
        [
            PWSH, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", str(GENERATOR),
            "-FixtureRoot", str(root),
            "-ProjectPath", str(project),
            "-BackupProjectPath", str(backup),
            "-SourceProjectPath", str(source),
            "-ConfirmedDisposable",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        pytest.skip(f"No se pudo generar el fixture de prueba: {result.stderr}")

    manifest_path = root / ".tia-agent-fixture.json"
    original_manifest = manifest_path.read_text(encoding="utf-8")
    backend = _start(root)
    state = {
        "root": root,
        "project": project,
        "backup": backup,
        "source": source,
        "manifest": manifest_path,
        "original_manifest": original_manifest,
    }
    try:
        yield state, backend
    finally:
        backend.close()
        manifest_path.write_text(original_manifest, encoding="utf-8")


def _manifest(state) -> dict:
    return json.loads(state["manifest"].read_text(encoding="utf-8"))


def _save_manifest(state, data: dict) -> None:
    state["manifest"].write_text(json.dumps(data), encoding="utf-8")


def test_valid_manifest_passes_the_gate_without_opening_tia(gate):
    state, backend = gate
    message = _open_error(backend, state["project"])
    assert "Connect to the isolated TIA instance" in message


def test_manifest_is_required(gate):
    state, backend = gate
    state["manifest"].unlink()
    try:
        message = _open_error(backend, state["project"])
    finally:
        state["manifest"].write_text(state["original_manifest"], encoding="utf-8")
    assert "requires '--isolated --fixture-root" in message


def test_malformed_manifest_is_rejected(gate):
    state, backend = gate
    state["manifest"].write_text("{not json", encoding="utf-8")
    try:
        message = _open_error(backend, state["project"])
    finally:
        state["manifest"].write_text(state["original_manifest"], encoding="utf-8")
    assert REFUSAL in message


def test_source_inside_fixture_root_is_rejected(gate):
    state, backend = gate
    inside = state["root"] / "inside.ap20"
    _write(inside, b"inside")
    data = _manifest(state)
    data["sourceProjectPath"] = str(inside)
    _save_manifest(state, data)
    assert REFUSAL in _open_error(backend, state["project"])


def test_source_equal_to_project_is_rejected(gate):
    state, backend = gate
    data = _manifest(state)
    data["sourceProjectPath"] = str(state["project"])
    _save_manifest(state, data)
    assert REFUSAL in _open_error(backend, state["project"])


def test_declared_project_must_match_requested(gate):
    state, backend = gate
    other = state["root"] / "other" / "Other.ap20"
    _write(other, b"other")
    assert REFUSAL in _open_error(backend, other)


def test_missing_project_is_rejected(gate):
    state, backend = gate
    state["project"].rename(state["project"].with_suffix(".gone"))
    try:
        message = _open_error(backend, state["project"])
    finally:
        state["project"].with_suffix(".gone").rename(state["project"])
    assert REFUSAL in message


def test_missing_backup_is_rejected(gate):
    state, backend = gate
    state["backup"].rename(state["backup"].with_suffix(".gone"))
    try:
        message = _open_error(backend, state["project"])
    finally:
        state["backup"].with_suffix(".gone").rename(state["backup"])
    assert REFUSAL in message


def test_backup_outside_fixture_root_is_rejected(gate, tmp_path: Path):
    state, backend = gate
    outside = tmp_path / "outside" / "Demo.ap20"
    _write(outside, b"outside")
    data = _manifest(state)
    data["backupProjectPath"] = str(outside)
    _save_manifest(state, data)
    assert REFUSAL in _open_error(backend, state["project"])


def test_project_and_backup_in_same_location_is_rejected(gate):
    state, backend = gate
    data = _manifest(state)
    data["backupProjectPath"] = data["projectPath"]
    _save_manifest(state, data)
    assert REFUSAL in _open_error(backend, state["project"])


@pytest.mark.parametrize("value", ["", "zz" * 32, "0" * 64])
def test_project_hash_empty_malformed_or_incorrect_is_rejected(gate, value: str):
    state, backend = gate
    data = _manifest(state)
    data["projectSnapshotSha256"] = value
    _save_manifest(state, data)
    assert REFUSAL in _open_error(backend, state["project"])


@pytest.mark.parametrize("value", ["", "zz" * 32, "0" * 64])
def test_backup_hash_empty_malformed_or_incorrect_is_rejected(gate, value: str):
    state, backend = gate
    data = _manifest(state)
    data["backupSnapshotSha256"] = value
    _save_manifest(state, data)
    assert REFUSAL in _open_error(backend, state["project"])


def test_backup_altered_after_authorisation_is_rejected(gate):
    state, backend = gate
    altered = state["backup"].parent / "IM" / "data.idx"
    original = altered.read_bytes()
    altered.write_bytes(b"tampered-after-manifest")
    try:
        message = _open_error(backend, state["project"])
    finally:
        altered.write_bytes(original)
    assert REFUSAL in message


def test_project_altered_after_authorisation_is_rejected(gate):
    state, backend = gate
    altered = state["project"].parent / "IM" / "data.idx"
    original = altered.read_bytes()
    altered.write_bytes(b"tampered-after-manifest")
    try:
        message = _open_error(backend, state["project"])
    finally:
        altered.write_bytes(original)
    assert REFUSAL in message


def test_original_outside_fixture_is_refused(gate):
    state, backend = gate
    assert REFUSAL in _open_error(backend, state["source"])


def test_opening_without_isolation_is_refused(tmp_path: Path):
    root = tmp_path / "fixture"
    root.mkdir()
    project = root / "Demo.ap20"
    _write(project, b"payload")
    backend = _start(root, isolated=False)
    try:
        assert NOT_ISOLATED in _open_error(backend, project)
    finally:
        backend.close()


def test_write_tools_require_explicit_allow_write(gate):
    state, backend = gate
    names = {tool["name"] for tool in backend.list_tools()}
    # CompileSoftware es una herramienta base (no persiste el proyecto); lo que debe
    # desaparecer sin --allow-write es el tipo McpServerWrite completo.
    assert "SaveProject" not in names
    assert "CreateTag" not in names
    assert "DeleteBlock" not in names


def test_write_tools_are_registered_only_with_allow_write(gate):
    state, _ = gate
    backend = _start(state["root"], isolated=True, allow_write=True)
    try:
        names = {tool["name"] for tool in backend.list_tools()}
        assert "SaveProject" in names
        assert "CreateTag" in names
    finally:
        backend.close()