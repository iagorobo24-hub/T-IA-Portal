"""Compuertas del CLI — política central de seguridad.

Principio: una compuerta nunca se puede saltar con un flag oculto. Cada nivel añade
requisitos acumulativos y el rechazo es **antes** de la llamada a Openness, con
código 3.

| Nivel | Exige |
|-------|-------|
| read  | nada |
| write | `--apply`, backup registrado en la sesión y proyecto offline |
| online | `--apply` + `--confirm-online` |
| danger | bloqueada por defecto en esta versión |

La autoridad real sigue en el servidor MCP y en los runners del workspace: esto es aviso
temprano, no permiso.

Durante esta versión quedan prohibidas:
- Descargas a PLC físicos.
- Acciones online con efectos sobre CPU real no autorizadas.
- Escritura de valores en CPU.
- Forzado de señales.
- Modificaciones Safety/F-blocks no verificadas.

`--confirm-hardware` NO autoriza ninguna de estas prohibiciones.
"""

from __future__ import annotations

from .errors import GateBlocked
from .registry import Verb

# Herramientas que nunca pueden ejecutarse en esta versión, cualquiera que sea la
# vía de invocación (tia call, tia apply, comando de dominio, daemon).
PROHIBITED_TOOLS: frozenset[str] = frozenset({
    "DownloadToPlc",
    "GoOnline",
    "GoOfflineAll",  # no se usa en esta fase
    "SetWatchTableModifyValue",  # escritura de valores en CPU
})

# Niveles que requieren `--apply` obligatorio.
LEVELS_REQUIRING_APPLY: frozenset[str] = frozenset({"write", "online", "danger"})


def enforce(
    tool: str,
    *,
    level: str,
    apply: bool,
    confirm_online: bool = False,
    confirm_hardware: bool = False,
    target: str | None = None,
    backup: dict | None = None,
    online: bool | None = None,
    project: str | None = None,
) -> None:
    """Lanza ``GateBlocked`` si la herramienta no está autorizada en este estado.

    Parámetros:
        tool: nombre de la herramienta MCP (fuente de verdad para la clasificación).
        level: nivel de seguridad declarado en el registro (read/write/online/danger).
        apply: si el operador confirmó con --apply.
        confirm_online: si se confirmó operación online.
        confirm_hardware: si se confirmó hardware (no autoriza descargas físicas).
        target: destino de la operación (solo informativo).
        backup: backup registrado en la sesión.
        online: estado online conocido del proyecto.
        project: ruta del proyecto actual (para validar que el backup le pertenece).
    """
    # 0. Herramientas prohibidas por política: rechazadas antes de cualquier otra comprobación.
    if tool in PROHIBITED_TOOLS:
        raise GateBlocked(
            f"'{tool}' está prohibida en esta versión y no puede ejecutarse por ninguna vía.",
            hint="Esta herramienta permanece bloqueada hasta que exista un contrato "
                 "específico verificado y una política de seguridad aprobada.",
            details={"tool": tool, "level": level, "reason": "prohibited"},
        )

    # 1. Lectura: siempre permitida.
    if level == "read":
        return

    # 2. Escritura, online y danger requieren --apply.
    if level in LEVELS_REQUIRING_APPLY and not apply:
        raise GateBlocked(
            f"'{tool}' cambia estado y falta --apply.",
            hint="Ejecuta primero sin --apply para ver qué haría, y repite con --apply.",
            details={"tool": tool, "level": level},
        )

    # 3. Escritura: exige backup válido para el proyecto actual y proyecto offline.
    if level == "write":
        if backup is None:
            raise GateBlocked(
                f"'{tool}' puede modificar el proyecto y no hay backup registrado en esta sesión.",
                hint="Ejecuta `tia backup --project-path <proyecto>.ap20` antes de escribir.",
                details={"tool": tool, "level": level},
            )
        if project and isinstance(backup, dict):
            backup_source = backup.get("source") or backup.get("source_directory")
            if backup_source and backup_source != project:
                raise GateBlocked(
                    f"'{tool}' no puede usar un backup de otro proyecto ({backup_source}).",
                    hint="Haz backup del proyecto actual antes de escribir.",
                    details={"tool": tool, "level": level, "backup_source": backup_source, "project": project},
                )
        if online is not False:
            raise GateBlocked(
                f"'{tool}' escribe con el proyecto ONLINE o estado online desconocido.",
                hint="Pasa a offline antes de modificar ingeniería.",
                details={"tool": tool, "level": level, "online": online},
            )

    # 4. Online: exige --confirm-online.
    if level == "online" and not confirm_online:
        raise GateBlocked(
            f"'{tool}' actúa sobre la CPU y falta --confirm-online.",
            hint="Confirma qué PLC y qué riesgo implica antes de repetir.",
            details={"tool": tool, "level": level},
        )

    # 5. Danger: bloqueado por defecto en esta versión. Ningún flag lo autoriza.
    if level == "danger":
        raise GateBlocked(
            f"'{tool}' es una operación peligrosa bloqueada en esta versión.",
            hint="Esta operación permanece bloqueada hasta que exista un contrato "
                 "de seguridad específico y verificado.",
            details={"tool": tool, "level": level, "target": target},
        )


def is_prohibited_tool(tool: str) -> bool:
    """Indica si una herramienta está prohibida por política de seguridad."""
    return tool in PROHIBITED_TOOLS


def classify_tool(tool: str, declared_level: str | None = None,
                  registry_data: dict | None = None) -> str:
    """Devuelve el nivel de seguridad real de una herramienta.

    La clasificación procede del registro confiable (capabilities.json), NO del
    nivel autodeclarado en el JSON de la propuesta. Si la herramienta no está
    clasificada, se trata como danger (bloqueada por defecto).
    """
    if tool in PROHIBITED_TOOLS:
        return "danger"

    # Buscar el nivel real en el registro de capacidades
    if registry_data is not None:
        for _domain, spec in (registry_data.get("domains") or {}).items():
            for _name, verb in (spec.get("verbs") or {}).items():
                if tool in verb.get("tools", []):
                    return verb.get("level", "danger")

    # Si no está en el registro, bloquear por defecto
    return "danger"
