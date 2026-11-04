"""Compuertas del CLI.

Principio: una compuerta nunca se puede saltar con un flag oculto. Cada nivel añade
requisitos acumulativos y el rechazo es **antes** de la llamada a Openness, con código 3.

| Nivel | Exige |
|---|---|
| read | nada |
| write | `--apply`, backup registrado en la sesión y proyecto offline |
| online | `--apply` + `--confirm-online` |
| danger | `--apply`; hardware exige además `--confirm-hardware` |

La autoridad real sigue en el servidor MCP y en los runners del workspace: esto es aviso
temprano, no permiso.
"""

from __future__ import annotations

from .errors import GateBlocked
from .registry import Verb

SIMULATED_MARKERS = ("plcsim", "simulation", "virtual")


def is_simulated(target: str | None) -> bool:
    lowered = (target or "").lower()
    return any(marker in lowered for marker in SIMULATED_MARKERS)


def enforce(
    verb: Verb,
    *,
    apply: bool,
    confirm_online: bool = False,
    confirm_hardware: bool = False,
    target: str | None = None,
    backup: dict | None = None,
    online: bool | None = None,
) -> None:
    """Lanza ``GateBlocked`` si el verbo no está autorizado en este estado."""
    if verb.level == "read":
        return

    if verb.level in {"write", "online", "danger"} and not apply:
        raise GateBlocked(
            f"'{verb.key}' cambia estado y falta --apply.",
            hint="Ejecuta primero sin --apply para ver qué haría, y repite con --apply.",
            details={"verb": verb.key, "level": verb.level},
        )

    if verb.level == "write":
        if verb.backup_required and not backup:
            raise GateBlocked(
                f"'{verb.key}' puede modificar el proyecto y no hay backup registrado en esta sesión.",
                hint="Ejecuta `tia backup --project-path <proyecto>.ap20` antes de escribir.",
                details={"verb": verb.key},
            )
        if online:
            raise GateBlocked(
                f"'{verb.key}' escribe con el proyecto ONLINE.",
                hint="Pasa a offline (`tia online go-offline --apply`) antes de modificar ingeniería.",
                details={"verb": verb.key, "online": True},
            )

    if verb.level == "online" and not confirm_online:
        raise GateBlocked(
            f"'{verb.key}' actúa sobre la CPU y falta --confirm-online.",
            hint="Confirma qué PLC y qué riesgo implica antes de repetir.",
            details={"verb": verb.key},
        )

    if verb.level == "danger":
        if not confirm_hardware and not is_simulated(target):
            raise GateBlocked(
                f"'{verb.key}' descarga a un target que no parece simulado ('{target or 'sin target'}').",
                hint="Usa --target PLCSIM o añade --confirm-hardware tras confirmar PLC y riesgo.",
                details={"verb": verb.key, "target": target},
            )
