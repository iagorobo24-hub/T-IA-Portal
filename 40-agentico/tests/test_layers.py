"""Dependencias entre capas y ausencia de material que no debe publicarse."""

from __future__ import annotations

import ast
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src" / "tia_agentico"
_PACKAGE = Path(__file__).resolve().parents[1]


def _is_attestation_engine(name: str) -> bool:
    return name == "human_attestation" or name.startswith("human_attestation.")


def _module_imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.append(node.module)
    return found


def test_layers_only_depend_upwards() -> None:
    for path in (_SRC / "domain").glob("*.py"):
        for name in _module_imports(path):
            assert not name.startswith("tia_agentico.infra"), path.name
            assert not name.startswith("tia_agentico.application"), path.name
            assert not _is_attestation_engine(name), path.name
    for path in (_SRC / "infra").glob("*.py"):
        for name in _module_imports(path):
            assert not name.startswith("tia_agentico.application"), path.name
            assert not _is_attestation_engine(name), path.name
    bridge = (_SRC / "infra" / "human_attestation_bridge.py").read_text(encoding="utf-8")
    tree = ast.parse(bridge)
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            module = getattr(node, "module", None) or ""
            names = [alias.name for alias in getattr(node, "names", [])]
            assert "human_attestation" not in module
            assert "human_attestation" not in names


def test_package_source_does_not_sign_and_has_no_client_material() -> None:
    banned = ("Roca", "Roibas", "BEGIN OPENSSH PRIVATE KEY", "40-projects/")
    files = list(_SRC.rglob("*.py"))
    files.extend(_PACKAGE.glob("*.md"))
    files.extend((_PACKAGE / "docs").glob("*.md"))
    files.extend((_PACKAGE / "examples").glob("*.json"))
    for path in files:
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".py" and "tia_agentico" in str(path):
            assert "ssh-keygen -Y sign" not in text, path.name
            assert '-Y", "sign"' not in text, path.name
        for token in banned:
            assert token not in text, (path.name, token)
