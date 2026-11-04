"""Auditoría F0: cruza el registro con los rosters y esquemas reales de los MCP.

Uso (desde la raíz del worktree):
    .venv/Scripts/python.exe 30-tools/cli/agent-harness/tests/audit_roster.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REG = Path("30-tools/cli/agent-harness/cli_anything/tia/capabilities.json")
BASE = Path("../TIA-Claude/70-runs")

ROSTERS_INSPECT = [
    "acceptance/plcsim-inspect-write-tools-20260925.json",
    "e2e/20260928-objective-resume-hardware-compile/isolated-fixture/read-tools-list-after-clean-build.json",
]
ROSTERS_CREATE = ["e2e/20260928-objective-resume-hardware-compile/tia-create-full-roster-20260928.json"]
SCHEMAS = "simulation/mcp-tool-schemas-all.json"

PLACEHOLDER = re.compile(r"^\{([a-zA-Z][a-zA-Z0-9_]*)(\?)?\}$")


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


def load_rosters(paths):
    names = set()
    for rel in paths:
        path = BASE / rel
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"  ! no se pudo leer {rel}: {exc}")
            continue
        found = find_tools(data) or set()
        print(f"  {rel}: {len(found)} herramientas")
        names |= found
    return names


def load_schemas():
    path = BASE / SCHEMAS
    data = json.loads(path.read_text(encoding="utf-8"))
    return {t["name"]: t.get("inputSchema") or {} for t in data.get("tools", []) if "name" in t}


def declared_args(verb):
    return list((verb.get("args") or {}).keys())


def contract_check(verb, schema):
    """Devuelve (problemas, notas) para el contrato de argumentos."""
    props = set((schema.get("properties") or {}).keys())
    required = set(schema.get("required") or [])
    declared = {k for k in declared_args(verb) if not PLACEHOLDER.match(k)}
    provided = set(declared)
    for key, value in (verb.get("args") or {}).items():
        match = PLACEHOLDER.match(str(value))
        if match:
            provided.add(match.group(1))
    problems, notes = [], []
    unknown = declared - props
    if unknown:
        problems.append(f"args inexistentes en el esquema: {sorted(unknown)}")
    if props - declared:
        notes.append(f"el esquema admite más: {sorted(props - declared)}")
    missing = required - provided
    if missing:
        problems.append(f"requeridos sin valor: {sorted(missing)}")
    return problems, notes


def main() -> int:
    reg = json.loads(REG.read_text(encoding="utf-8"))
    print("== rosters reales ==")
    insp = load_rosters(ROSTERS_INSPECT)
    cre = load_rosters(ROSTERS_CREATE)
    print(f"  UNION inspect={len(insp)} create={len(cre)} solape={len(insp & cre)}")
    schemas = load_schemas()
    print(f"  esquemas de entrada: {len(schemas)}")

    total = resolved = contract_ok = 0
    unresolved, wrong_args, unchecked = [], [], []
    for domain, spec in reg["domains"].items():
        for key, verb in spec["verbs"].items():
            total += 1
            tools = verb.get("tools", [])
            present = [t for t in tools if t in insp or t in cre]
            if not present:
                unresolved.append(f"{domain} {key}: ninguna de {tools}")
                continue
            resolved += 1
            tool = next((t for t in present if t in schemas), None)
            if tool is None:
                unchecked.append(f"{domain} {key}: {present} sin esquema de entrada")
                continue
            problems, _notes = contract_check(verb, schemas[tool])
            if problems:
                wrong_args.append(f"{domain} {key} [{tool}]: " + "; ".join(problems))
            else:
                contract_ok += 1

    print("\n== cobertura ==")
    print(f"  verbos: {total}")
    print(f"  con herramienta real: {resolved}")
    print(f"  con contrato de argumentos conforme al esquema: {contract_ok}")
    print(f"  sin esquema (no comprobable offline): {len(unchecked)}")
    print(f"  con argumentos discrepantes: {len(wrong_args)}")
    print(f"  sin herramienta: {len(unresolved)}")
    for item in unresolved:
        print("  x", item)
    for item in wrong_args:
        print("  !", item)
    for item in unchecked:
        print("  ?", item)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
