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
PLACEHOLDER = re.compile(r"\{(@)?([a-zA-Z][a-zA-Z0-9_]*)(\?)?\}")
INLINE = re.compile(r"\{([a-zA-Z][a-zA-Z0-9_]*)\}")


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
    """Sustituye placeholders; falla con código 2 si falta un dato obligatorio.

    ``{slot}`` sale del contexto de flags; ``{@slot}`` sale del JSON crudo de ``--args``
    (para requeridos del servidor que no son flags naturales, como ``groupPath``);
    ``{slot?}`` y ``{@slot?}`` se omiten si no vienen.
    """
    raw = extra or {}
    resolved: dict = {}
    missing: list[str] = []
    for key, value in (verb.args or {}).items():
        if isinstance(value, str):
            match = PLACEHOLDER.fullmatch(value)
            if match:
                from_raw, slot, optional = (
                    bool(match.group(1)),
                    match.group(2),
                    bool(match.group(3)),
                )
                source = raw if from_raw else context
                candidate = source.get(slot)
                # Una cadena vacía es un valor válido si el origen la incluye
                # explícitamente; None (clave ausente o valor None) se trata como falta.
                if slot not in source or source[slot] is None:
                    if optional:
                        continue  # el servidor acepta el argumento ausente
                    missing.append(f"{slot} (--args)" if from_raw else slot)
                    continue
                resolved[key] = candidate
                continue
            resolved[key] = INLINE.sub(
                lambda m: str(context.get(m.group(1)) or m.group(0)), value
            )
        else:
            resolved[key] = value
    if missing:
        raise MissingArgument(
            f"'{verb.key}' necesita {', '.join(missing)}.",
            hint="Pasa el dato con --args o con la opción correspondiente. `tia capabilities "
                 f"{verb.domain}` lo describe.",
            details={"verb": verb.key, "missing": sorted(missing)},
        )

    # Política de argumentos tipados: impedir sobrescritura de claves protegidas y
    # detectar conflictos antes del transporte.
    resolved = validate_arguments(resolved, extra, schema=None)
    return resolved


# Claves que identifican proyecto, software o destino y nunca pueden cambiarse
# mediante --args después de haberse resuelto desde el contexto.
PROTECTED_ARGUMENT_KEYS: frozenset[str] = frozenset({
    "softwarePath",
    "project",
    "projectPath",
    "projectName",
    "devicePath",
    "deviceItemPath",
    "target",
    "targetIpAddress",
    "anchorDeviceItemPath",
    "objectPath",
    "libraryPath",
})


def validate_arguments(
    resolved: dict,
    extra: dict | None = None,
    schema: dict | None = None,
    protected: set[str] | None = None,
) -> dict:
    """Valida argumentos antes de enviarlos al transporte MCP.

    Reglas:
    1. Claves protegidas (identidad de proyecto/software/destino) no pueden
       sobrescribirse mediante --args.
    2. No se permiten claves desconocidas cuando hay un schema disponible.
    3. Se detectan conflictos entre valor resuelto y valor explícito para
       la misma clave.
    4. Una cadena vacía es un valor válido si el origen la incluye explícitamente;
       solo se rechaza la ausencia total de la clave.
    """
    protected = protected or PROTECTED_ARGUMENT_KEYS
    extra = extra or {}
    conflicts: list[str] = []
    unknown: list[str] = []
    schema_props = set((schema or {}).get("properties", {}).keys())

    for key, explicit_value in extra.items():
        if key in protected:
            conflicts.append(key)
        if schema_props and key not in schema_props and key not in protected:
            unknown.append(key)
        if key in resolved and resolved[key] != explicit_value:
            conflicts.append(key)

    if conflicts:
        raise MissingArgument(
            f"Argumentos protegidos o contradictorios no permitidos: "
            f"{sorted(set(conflicts))}.",
            hint="No uses --args para cambiar la identidad del proyecto, el software "
                 "o el destino. Usa las opciones del comando (--project, --plc, --software, --target).",
            details={
                "verb": "arguments",
                "conflicts": sorted(set(conflicts)),
                "unknown": sorted(set(unknown)),
            },
        )
    if unknown:
        raise MissingArgument(
            f"Argumentos desconocidos para este schema: {sorted(set(unknown))}.",
            hint="Consulta `tia capabilities <domain> --check` para ver los argumentos permitidos.",
            details={"verb": "arguments", "unknown": sorted(set(unknown))},
        )

    resolved.update(extra)
    return resolved


def tool_level(reg: dict, tool_name: str) -> str | None:
    """Devuelve el nivel declarado de una herramienta en el registro, o None si no está declarada."""
    for verb in iter_verbs(reg):
        if tool_name in verb.tools:
            return verb.level
    return None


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
