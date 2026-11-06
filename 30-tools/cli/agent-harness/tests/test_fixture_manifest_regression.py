"""Regresión del contrato de manifiestos de fixture (``.tia-agent-fixture.json``).

Contexto del defecto
--------------------
La aceptación E2E de modificación de bloque SCL existente quedó bloqueada porque los
manifiestos que se generaban tenían:

* ``sourceProjectPath`` dentro de ``FixtureRoot`` (el generador lo prohíbe),
* ``projectPath`` y ``backupProjectPath`` apuntando al mismo directorio,
* ``projectSnapshotSha256`` vacío o desincronizado con el contenido real,
* y en algún caso el backup no era una copia exacta del clon.

Esos manifiestos no los produce ``New-TiaFixtureManifest.ps1``: los producía un flujo
manual. Estas pruebas fijan el contrato del generador y del validador **ejecutándolos de
verdad** (PowerShell 7), para que un cambio futuro que vuelva a permitir manifiestos
inválidos rompa la suite en lugar de bloquear el E2E horas después.

No abren TIA Portal, no tocan Openness y no requieren el grupo de usuarios de Siemens.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[4]
WORKSPACE_ROOT = REPO_ROOT.parent

_GENERATOR_CANDIDATES = [
    Path(os.environ["TIA_FIXTURE_MANIFEST_SCRIPT"]) if os.environ.get("TIA_FIXTURE_MANIFEST_SCRIPT") else None,
    WORKSPACE_ROOT / "TIA-Claude" / "30-tools" / "scripts" / "New-TiaFixtureManifest.ps1",
    REPO_ROOT / "30-tools" / "scripts" / "New-TiaFixtureManifest.ps1",
]
_ASSERTER_CANDIDATES = [
    Path(os.environ["TIA_FIXTURE_ASSERT_SCRIPT"]) if os.environ.get("TIA_FIXTURE_ASSERT_SCRIPT") else None,
    WORKSPACE_ROOT / "TIA-Claude" / "30-tools" / "scripts" / "Assert-TiaFixtureManifest.ps1",
    REPO_ROOT / "30-tools" / "scripts" / "Assert-TiaFixtureManifest.ps1",
]


def _first_existing(candidates):
    for candidate in candidates:
        if candidate is not None and candidate.is_file():
            return candidate
    return None


GENERATOR = _first_existing(_GENERATOR_CANDIDATES)
ASSERTER = _first_existing(_ASSERTER_CANDIDATES)
PWSH = shutil.which("pwsh") or shutil.which("powershell")

pytestmark = pytest.mark.skipif(
    GENERATOR is None or ASSERTER is None or PWSH is None,
    reason="Se requiere pwsh y los scripts New-/Assert-TiaFixtureManifest.ps1 del workspace.",
)


# --------------------------------------------------------------------------------------
# Fingerprint independiente (misma definición que los scripts PowerShell)
# --------------------------------------------------------------------------------------

def directory_fingerprint(directory: Path) -> str:
    """SHA256 de ``relative\\tfilehash`` ordenado por ruta, en UTF-8 y con ``\\n``.

    Réplica exacta de ``Get-TiaDirectoryFingerprint``. Se implementa aquí a propósito:
    si el script cambia de algoritmo, la comparación con el manifiesto falla y nos enteramos.
    """
    directory = Path(directory)
    lines = []
    for path in directory.rglob("*"):
        if not path.is_file():
            continue
        full = str(path)
        key = full[len(str(directory)):]
        rel = key.lstrip("\\/")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append((key, f"{rel}\t{digest}"))
    lines.sort(key=lambda item: item[0])
    payload = "\n".join(line for _, line in lines)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------------------
# Helpers de ejecución
# --------------------------------------------------------------------------------------

def _run_pwsh(script: Path, *args: str) -> subprocess.CompletedProcess:
    command = [PWSH, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script), *args]
    return subprocess.run(command, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")


def _generate(root: Path, project: Path, backup: Path, source: Path, *, confirmed: bool = True):
    args = [
        "-FixtureRoot", str(root),
        "-ProjectPath", str(project),
        "-BackupProjectPath", str(backup),
        "-SourceProjectPath", str(source),
    ]
    if confirmed:
        args.append("-ConfirmedDisposable")
    return _run_pwsh(GENERATOR, *args)


def _assert(root: Path) -> subprocess.CompletedProcess:
    return _run_pwsh(ASSERTER, "-FixtureRoot", str(root))


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


@pytest.fixture()
def fixture_layout(tmp_path: Path) -> dict:
    """Fixture bien formado: clon y backup idénticos, fuente fuera de la raíz."""
    root = tmp_path / "fixture"
    project = root / "Demo" / "Demo.ap20"
    backup = root / "backup" / "Demo" / "Demo.ap20"
    source = tmp_path / "source" / "Demo" / "Demo.ap20"

    for base in (project, backup, source):
        _write(base, b"AP20\x00binary-payload" * 8)
        _write(base.parent / "IM" / "data.idx", b"index-bytes" * 4)
        _write(base.parent / "System" / "PEData.plf", b"pe-data" * 3)

    return {"root": root, "project": project, "backup": backup, "source": source}


# --------------------------------------------------------------------------------------
# Camino feliz
# --------------------------------------------------------------------------------------

def test_generator_produces_manifest_with_real_hashes(fixture_layout):
    result = _generate(**fixture_layout)
    assert result.returncode == 0, result.stderr

    manifest = json.loads((fixture_layout["root"] / ".tia-agent-fixture.json").read_text(encoding="utf-8"))

    assert manifest["schemaVersion"] == 1
    assert manifest["disposable"] is True
    assert manifest["projectPath"] == str(fixture_layout["project"].resolve())
    assert manifest["backupProjectPath"] == str(fixture_layout["backup"].resolve())
    assert manifest["sourceProjectPath"] == str(fixture_layout["source"].resolve())

    # Los hashes son reales y coinciden con una implementación independiente.
    expected = directory_fingerprint(fixture_layout["project"].parent)
    assert manifest["projectSnapshotSha256"] == expected
    assert manifest["backupSnapshotSha256"] == expected
    assert len(expected) == 64


def test_validator_accepts_generated_manifest(fixture_layout):
    assert _generate(**fixture_layout).returncode == 0
    result = _assert(fixture_layout["root"])
    assert result.returncode == 0, result.stderr
    assert "projectSnapshotSha256" in result.stdout


# --------------------------------------------------------------------------------------
# Rechazos que causaron el bloqueo E2E
# --------------------------------------------------------------------------------------

def test_source_inside_fixture_root_is_rejected(fixture_layout):
    """Causa raíz del bloqueo: ``sourceProjectPath`` dentro de ``FixtureRoot``."""
    inside_source = fixture_layout["root"] / "Demo" / "Demo.ap20"
    result = _generate(
        fixture_layout["root"], fixture_layout["project"], fixture_layout["backup"], inside_source
    )
    assert result.returncode != 0
    assert "outside FixtureRoot" in result.stderr


def test_project_and_backup_must_be_distinct(fixture_layout):
    result = _generate(
        fixture_layout["root"], fixture_layout["project"], fixture_layout["project"], fixture_layout["source"]
    )
    assert result.returncode != 0
    assert "must be distinct" in result.stderr


def test_missing_backup_is_rejected(fixture_layout):
    missing = fixture_layout["root"] / "backup" / "Demo" / "Nope.ap20"
    result = _generate(fixture_layout["root"], fixture_layout["project"], missing, fixture_layout["source"])
    assert result.returncode != 0
    assert "Backup project file does not exist" in result.stderr


def test_backup_that_differs_from_clone_is_rejected(fixture_layout):
    """Un backup no idéntico al clon no autoriza la fixture."""
    _write(fixture_layout["backup"].parent / "IM" / "extra.idx", b"divergent")
    result = _generate(**fixture_layout)
    assert result.returncode != 0
    assert "do not match" in result.stderr


def test_non_v20_extension_is_rejected(tmp_path: Path):
    root = tmp_path / "fixture"
    project = root / "Demo" / "Demo.ap19"
    backup = root / "backup" / "Demo" / "Demo.ap19"
    source = tmp_path / "source" / "Demo" / "Demo.ap19"
    for base in (project, backup, source):
        _write(base, b"payload")
    result = _generate(root, project, backup, source)
    assert result.returncode != 0
    assert ".ap20" in result.stderr


def test_existing_manifest_is_not_overwritten(fixture_layout):
    assert _generate(**fixture_layout).returncode == 0
    result = _generate(**fixture_layout)
    assert result.returncode != 0
    assert "already exists" in result.stderr


def test_generator_requires_explicit_disposable_confirmation(fixture_layout):
    result = _generate(**fixture_layout, confirmed=False)
    assert result.returncode != 0
    assert "ConfirmedDisposable" in result.stderr
    assert not (fixture_layout["root"] / ".tia-agent-fixture.json").exists()


# --------------------------------------------------------------------------------------
# Detección de manifiesto obsoleto (hash desincronizado tras escritura)
# --------------------------------------------------------------------------------------

def test_validator_detects_stale_snapshot_after_project_mutation(fixture_layout):
    """Tras escribir en TIA el directorio cambia: el manifiesto debe dejar de valer."""
    assert _generate(**fixture_layout).returncode == 0
    assert _assert(fixture_layout["root"]).returncode == 0

    _write(fixture_layout["project"].parent / "IM" / "data.idx", b"mutated-by-tia" * 2)

    result = _assert(fixture_layout["root"])
    assert result.returncode != 0
    assert "does not match the manifest" in result.stderr


def test_validator_rejects_empty_snapshot_hash(fixture_layout):
    assert _generate(**fixture_layout).returncode == 0
    manifest_path = fixture_layout["root"] / ".tia-agent-fixture.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["projectSnapshotSha256"] = ""
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = _assert(fixture_layout["root"])
    assert result.returncode != 0
    assert "missing or malformed" in result.stderr


def test_validator_rejects_source_inside_fixture_root(fixture_layout):
    """Defensa en profundidad: el validador también bloquea la causa raíz."""
    assert _generate(**fixture_layout).returncode == 0
    manifest_path = fixture_layout["root"] / ".tia-agent-fixture.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["sourceProjectPath"] = str(fixture_layout["project"])
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = _assert(fixture_layout["root"])
    assert result.returncode != 0
    assert "outside FixtureRoot" in result.stderr or "must be distinct" in result.stderr


# --------------------------------------------------------------------------------------
# Propiedades del algoritmo de fingerprint (sin PowerShell)
# --------------------------------------------------------------------------------------

def test_fingerprint_is_order_independent_and_content_sensitive(tmp_path: Path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    _write(a / "z.dat", b"1")
    _write(a / "nested" / "y.dat", b"2")
    _write(b / "nested" / "y.dat", b"2")
    _write(b / "z.dat", b"1")

    assert directory_fingerprint(a) == directory_fingerprint(b)

    _write(b / "z.dat", b"1 ")
    assert directory_fingerprint(a) != directory_fingerprint(b)


def test_fingerprint_matches_powershell_implementation(fixture_layout):
    """El fingerprint Python y el del generador deben coincidir byte a byte."""
    assert _generate(**fixture_layout).returncode == 0
    manifest = json.loads((fixture_layout["root"] / ".tia-agent-fixture.json").read_text(encoding="utf-8"))
    assert directory_fingerprint(fixture_layout["backup"].parent) == manifest["backupSnapshotSha256"]
