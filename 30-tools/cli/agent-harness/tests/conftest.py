"""Fixtures comunes: HOME aislado, sys.path y caché de backends limpia por test."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HARNESS = Path(__file__).resolve().parents[1]
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))

from cli_anything.tia import tia_cli  # noqa: E402
from cli_anything.tia.core import session  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Cada test tiene su propio estado de sesión y su propio daemon.json."""
    home = tmp_path / "tia-cli-home"
    monkeypatch.setenv("TIA_CLI_HOME", str(home))
    monkeypatch.delenv("TIA_CLI_TRANSPORT", raising=False)
    monkeypatch.delenv("TIA_CLI_JSON", raising=False)
    monkeypatch.delenv("TIA_CLI_MOCK_OMIT_TOOLS", raising=False)
    monkeypatch.delenv("TIA_CLI_MOCK_FORCE_ERRORS", raising=False)
    tia_cli._BACKENDS.clear()
    tia_cli._ROSTER_CACHE.clear()
    tia_cli._BINDING_CACHE.clear()
    tia_cli._ONLINE_CACHE.clear()
    yield home
    tia_cli._BACKENDS.clear()
    tia_cli._ROSTER_CACHE.clear()
    tia_cli._BINDING_CACHE.clear()
    tia_cli._ONLINE_CACHE.clear()
