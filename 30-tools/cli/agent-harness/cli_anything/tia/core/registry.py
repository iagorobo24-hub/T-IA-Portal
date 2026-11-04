"""Registro de capacidades: la fuente de verdad de qué verbos existen y con qué herramienta.

El CLI no lleva 223 comandos escritos a mano ni un catálogo inventado. Lleva un registro
declarativo (`capabilities.json`) con los nombres de herramienta y argumentos copiados del
roster real del servidor. En tiempo de ejecución:

1. `resolve_tool` elige la primera herramienta del verbo que **está en el roster vivo**.
2. `build_arguments` sustituye placeholders (`{softwarePath}`, `{blockPath}`…) y falla
   con código 2 si falta un dato, en vez de mandar una llamada incompleta a Openness.
3. `coverage` compara el registro con el roster y expone la deriva.

Ventaja frente a un catálogo fijo: si mañana el servidor pierde `GetTags` o cambia de
perfil, el CLI lo dice (`tia capabilities --check`) en lugar de fallar dentro de Openness
con un error opaco.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .errors import MissingArgument, TiaCliError

DATA_FILE = Path(__file__).resolve().parent.parent / "capabilities.json"
PLACEHOLDER = re.compile(r"\{([a-zA-Z][a-zA-Z0-9_]*)(\?)?\}")


@dataclass(frozen=True)
class Verb:
    domain: str
    name: str
    level: str
    tools: tuple[str, ...]
    args: dict = field(default_factory=dict)
    requires: tuple[str, ...] = ()
    backup_required: bool = True
    verified: bool = False
    checks: tuple[str, ...] = ()
    software_kind: str = "plc"
    note: str = ""

    @property
    def key(self) -> str:
        return f"{self.domain} {self.name}"


def load(path: Path | None = None) -> dict:
    target = path or DATA_FILE
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TiaCliError(f"No se pudo leer el registro de capacidades: {exc}") from exc


def iter_verbs(registry: dict) -> list[Verb]:
    verbs: list[Verb] = []
    for domain, spec in (registry.get("domains") or {}).items():
        for name, raw in (spec.get("verbs") or {}).items():
            verbs.append(
                Verb(
                    domain=domain,
                    name=name,
                    level=raw.get("level", "read"),
                    tools=tuple(raw.get("tools") or ()),
                    args=dict(raw.get("args") or {}),
                    requires=tuple(raw.get("requires") or ()),
                    backup_required=raw.get("backupRequired", raw.get("level") == "write"),
                    verified=bool(raw.get("verified")),
                    checks=tuple(raw.get("checks") or ()),
                    software_kind=spec.get("software", "plc"),
                    note=raw.get("note", ""),
                )
            )
    return verbs


def find_verb(registry: dict, domain: str, name: str) -> Verb | None:
    return next((v for v in iter_verbs(registry) if v.domain == domain and v.name == name), None)


def resolve_tool(verb: Verb, roster: set[str]) -> str | None:
    """Primera herramienta del verbo presente en el roster vivo (o None)."""
    return next((tool for tool in verb.tools if tool in roster), None)


def build_arguments(verb: Verb, context: dict, extra: dict | None = None) -> dict:
    """Sustituye placeholders; falla con código 2 si falta un dato obligatorio."""
    resolved: dict = {}
    missing: list[str] = []
    for key, value in (verb.args or {}).items():
        if isinstance(value, str):
            match = PLACEHOLDER.fullmatch(value)
            if match:
                slot = match.group(1)
                optional = bool(match.group(2))
                candidate = context.get(slot)
                if candidate is None or candidate == "":
                    if optional:
                        continue  # el servidor acepta el argumento ausente
                    missing.append(slot)
                    continue
                resolved[key] = candidate
                continue
            resolved[key] = PLACEHOLDER.sub(
                lambda m: str(context.get(m.group(1)) or m.group(0)), value
            )
        else:
            resolved[key] = value
    if missing:
        raise MissingArgument(
            f"'{verb.key}' necesita {', '.join('--' + m for m in missing)}.",
            hint=f"Pasa el dato con --args o con la opción correspondiente. `tia capabilities {verb.domain}` lo describe.",
            details={"verb": verb.key, "missing": sorted(set(missing))},
        )
    if extra:
        resolved.update(extra)
    return resolved


def coverage(registry: dict, roster: set[str] | None) -> dict:
    """Deriva entre registro y roster. Sin roster sólo informa de lo declarado."""
    rows = []
    for verb in iter_verbs(registry):
        available = resolve_tool(verb, roster) if roster is not None else None
        rows.append(
            {
                "verb": verb.key,
                "domain": verb.domain,
                "name": verb.name,
                "level": verb.level,
                "tools": list(verb.tools),
                "available": None if roster is None else bool(available),
                "tool": available,
                "verified": verb.verified,
                "backupRequired": verb.backup_required,
            }
        )
    declared = len(rows)
    available_count = sum(1 for r in rows if r["available"]) if roster is not None else None
    missing = [r["verb"] for r in rows if roster is not None and not r["available"]]
    verified_missing = [r["verb"] for r in rows if roster is not None and not r["available"] and r["verified"]]
    return {
        "declared": declared,
        "available": available_count,
        "missing": missing,
        "verifiedMissing": verified_missing,
        "prettyLoss": [r["verb"] for r in rows if r["available"] and not r["verified"]],
        "rows": rows,
    }
