"""Auditoría: cruza el registro con los rosters y esquemas reales de los MCP.

Se usa desde la CLI para el informe de fase y desde ``test_contract_real.py`` como
guardarraíl permanente. Los volcados viven en ``70-runs/`` (gitignored), por eso se
buscan en varias ubicaciones y el test se salta si no están.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

REG = Path(__file__).resolve().parents[1] / "cli_anything" / "tia" / "capabilities.json"

ROSTERS_INSPECT = [
    "acceptance/plcsim-inspect-write-tools-20260925.json",
    "e2e/20260928-objective-resume-hardware-compile/isolated-fixture/read-tools-list-after-clean-build.json",
]
ROSTERS_CREATE = ["e2e/20260928-objective-resume-hardware-compile/tia-create-full-roster-20260928.json"]
SCHEMAS = "simulation/mcp-tool-schemas-all.json"

PLACEHOLDER = re.compile(r"^\{(@)?([a-zA-Z][a-zA-Z0-9_]*)(\?)?\}$")


def repo_root() -> Path | None:
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "30-tools" / "mcp" / "servers.json").is_file():
            return candidate
    return None


def find_dumps() -> Path | None:
    """Directorio 70-runs con los volcados reales, o None si no está disponible."""
    candidates: list[Path] = []
    if os.environ.get("TIA_CLI_DUMPS"):
        candidates.append(Path(os.environ["TIA_CLI_DUMPS"]))
    root = repo_root()
    if root:
        candidates.append(root / "70-runs")
        candidates.append(root.parent / "T-IA-Portal" / "70-runs")
    candidates.append(Path.cwd() / "70-runs")
    for candidate in candidates:
        if (candidate / SCHEMAS).is_file() and any((candidate / r).is_file() for r in ROSTERS_CREATE):
            return candidate
    return None


def find_tools(node):
    if isinstance(node, dict):
        if isinstance(node.get("tools"), list) and node["tools"] and isinstance(node["tools"][0], dict):
            return {t.get("name") for t in node["tools"]}
        for value in node.values():
            found = find_tools(value)
            if found:
                return found
    if isinstance(node, list):
        for value in node:
            found = find_tools(value)
            if found:
                return found
    return None


def load_rosters(base: Path, paths: list[str]) -> set[str]:
    names: set[str] = set()
    for rel in paths:
        try:
            data = json.loads((base / rel).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        names |= find_tools(data) or set()
    return names


def load_schemas(base: Path) -> dict[str, dict]:
    data = json.loads((base / SCHEMAS).read_text(encoding="utf-8"))
    return {t["name"]: t.get("inputSchema") or {} for t in data.get("tools", []) if "name" in t}


def contract_problems(declared: dict, schema: dict) -> list[str]:
    props = set((schema.get("properties") or {}).keys())
    required = set(schema.get("required") or [])
    plain = {k for k in declared if not PLACEHOLDER.match(str(declared[k]))}
    provided = set(plain)
    # Cuando un argumento declara un placeholder (ej. "projectName": "{project}"),
    # el nombre real del parámetro MCP es la clave del argumento, no el nombre
    # interno del placeholder. Usamos la clave para comprobar contra el esquema.
    for key, value in declared.items():
        if PLACEHOLDER.match(str(value)):
            provided.add(key)
    problems = []
    unknown = plain - props
    if unknown:
        problems.append(f"args inexistentes en el esquema: {sorted(unknown)}")
    missing = required - provided
    if missing:
        problems.append(f"requeridos sin valor: {sorted(missing)}")
    return problems


def collect(base: Path) -> dict:
    reg = json.loads(REG.read_text(encoding="utf-8"))
    insp = load_rosters(base, ROSTERS_INSPECT)
    cre = load_rosters(base, ROSTERS_CREATE)
    schemas = load_schemas(base)
    report = {"total": 0, "resolved": 0, "conform": 0, "unresolved": [], "wrong": [],
              "unchecked": [], "inspectTools": len(insp), "createTools": len(cre),
              "schemas": len(schemas)}
    for domain, spec in (reg.get("domains") or {}).items():
        for name, verb in (spec.get("verbs") or {}).items():
            report["total"] += 1
            tools = verb.get("tools") or []
            present = [t for t in tools if t in insp or t in cre]
            if not present:
                report["unresolved"].append(f"{domain} {name}: ninguna de {tools}")
                continue
            report["resolved"] += 1
            tool = next((t for t in present if t in schemas), None)
            if tool is None:
                report["unchecked"].append(f"{domain} {name}: {present}")
                continue
            problems = contract_problems(verb.get("args") or {}, schemas[tool])
            if problems:
                report["wrong"].append(f"{domain} {name} [{tool}]: " + "; ".join(problems))
            else:
                report["conform"] += 1
    return report


def main() -> int:
    base = find_dumps()
    if base is None:
        print("No se encontraron los volcados reales de 70-runs/ (usa TIA_CLI_DUMPS).")
        return 2
    report = collect(base)
    print(f"volcados: {base}")
    print(f"herramientas: inspect={report['inspectTools']} create={report['createTools']} "
          f"esquemas={report['schemas']}")
    print(f"verbos={report['total']} resueltos={report['resolved']} "
          f"conformes={report['conform']} discrepantes={len(report['wrong'])} "
          f"sin_esquema={len(report['unchecked'])} sin_herramienta={len(report['unresolved'])}")
    for label, items in (("x sin herramienta", report["unresolved"]),
                         ("! discrepante", report["wrong"]),
                         ("? sin esquema", report["unchecked"])):
        for item in items:
            print(f"  {label}: {item}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
