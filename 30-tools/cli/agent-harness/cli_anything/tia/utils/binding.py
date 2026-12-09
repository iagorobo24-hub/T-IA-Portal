"""Resolución del binding proyecto → software PLC.

Por qué existe: el roster real **no** acepta `plcName`. Casi todas las herramientas piden
`softwarePath`, una ruta de ingeniería tipo `PLC_1` o `PC-System_1/Software PLC_1`. Ese dato
sólo es legítimo si sale del proyecto, así que el CLI lo resuelve y lo guarda en la sesión;
nunca lo inventa.

La heurística recorre el JSON de `GetDevices` buscando cadenas con forma de software. Es
deliberadamente genérica porque el esquema exacto de `GetDevices` no está verificado en este
host; cuando se verifique, se sustituye por parseo tipado sin cambiar el contrato del CLI.
Ante más de un candidato **falla**: adjuntar al PLC equivocado y escribir en él es peor que
no hacer nada.
"""

from __future__ import annotations

import re

from ..core.errors import BindingAmbiguous, NotFoundError, TiaCliError

SOFTWARE_PATH = re.compile(r"(^|/)Software(\s|$)", re.IGNORECASE)


def _strings(node, acc: list[str]) -> None:
    if isinstance(node, str):
        acc.append(node)
    elif isinstance(node, dict):
        for value in node.values():
            _strings(value, acc)
    elif isinstance(node, list):
        for value in node:
            _strings(value, acc)


PLC_TYPES = {"plc", "plcsoftware", "software"}
HMI_TYPES = {"hmi", "hmisoftware", "unified", "wincc", "winccunified"}


def _typed(payload, acc: list[tuple[str, str]]) -> None:
    """Pares (tipo, softwarePath) de los devices tipados."""
    if isinstance(payload, dict):
        kind = str(payload.get("type") or payload.get("kind") or "").lower()
        software = payload.get("softwarePath")
        if isinstance(software, str) and kind:
            acc.append((kind, software))
        for value in payload.values():
            _typed(value, acc)
    elif isinstance(payload, list):
        for value in payload:
            _typed(value, acc)


def candidates(payload, kind: str = "plc") -> list[str]:
    """Rutas de software del tipo pedido: primero devices tipados, luego heurística."""
    known = HMI_TYPES if kind == "hmi" else PLC_TYPES
    typed: list[str] = [path for device_kind, path in _typed_pairs(payload) if device_kind in known]
    if typed:
        return sorted(dict.fromkeys(typed))
    raw: list[str] = []
    _strings(payload, raw)
    found = [s for s in raw if SOFTWARE_PATH.search(s) and len(s) < 200]
    return sorted(dict.fromkeys(found))


def _typed_pairs(payload) -> list[tuple[str, str]]:
    acc: list[tuple[str, str]] = []
    _typed(payload, acc)
    return acc


def resolve(
    backend,
    *,
    plc: str | None = None,
    explicit: str | None = None,
    kind: str = "plc",
) -> dict:
    """Devuelve ``{softwarePath, plc, kind, source, candidates}`` o falla sin adivinar."""
    if explicit:
        return {"softwarePath": explicit, "plc": plc, "kind": kind,
                "source": "explicit", "candidates": [explicit]}

    try:
        payload = backend.call_tool("GetDevices", {})
    except TiaCliError as exc:
        raise NotFoundError(
            "No se pudo enumerar devices para resolver el software.",
            hint="Comprueba la sesión con `tia doctor` y vuelve a intentarlo.",
            details={"cause": exc.message},
        ) from exc

    found = candidates(payload, kind)
    if plc:
        matching = [c for c in found if plc.lower() in c.lower()]
        if matching:
            found = matching
    if not found:
        raise NotFoundError(
            f"El proyecto no expone ningún software {kind.upper()} identificable.",
            hint="Enumera devices con `tia device list` y pásalo con --software.",
            details={"plc": plc, "kind": kind},
        )
    if len(found) > 1:
        raise BindingAmbiguous(
            f"Hay {len(found)} software {kind.upper()} y no se ha elegido uno.",
            hint="Repite con --plc NOMBRE o --software RUTA.",
            details={"candidates": found, "kind": kind},
        )
    resolved = found[0]
    return {
        "softwarePath": resolved,
        "plc": plc or resolved.rsplit("/", 1)[-1].replace("Software", "").strip() or None,
        "kind": kind,
        "source": "resolved",
        "candidates": found,
    }
