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


PLC_TYPES = {"plc", "plcsoftware"}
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
    """Resolve only requested typed devices; heuristic is a read-only legacy fallback."""
    if kind not in ("plc", "hmi"):
        raise NotFoundError(f"Tipo de software no admitido: {kind!r}.")
    known = HMI_TYPES if kind == "hmi" else PLC_TYPES
    typed = _typed_pairs(payload)
    if typed:
        # A typed HMI must never be mistaken for a PLC via string heuristic.
        return sorted({path for device_kind, path in typed if device_kind in known})
    raw: list[str] = []
    _strings(payload, raw)
    found = [value for value in raw if SOFTWARE_PATH.search(value) and len(value) < 200]
    return sorted(dict.fromkeys(found))


def _typed_pairs(payload) -> list[tuple[str, str]]:
    acc: list[tuple[str, str]] = []
    _typed(payload, acc)
    return acc


def _matches_plc_name(requested: str, path: str) -> bool:
    """Check complete path segments, not PLC_1 as a substring of PLC_10."""
    needle = requested.strip().casefold()
    if not needle:
        return False
    segments = [part.strip().casefold() for part in path.split("/")]
    return (needle == path.casefold() or needle in segments
            or ("software " + needle) in segments)


def _matches_project(expected: str | None, actual_name: str, actual_path: str) -> bool:
    if not expected:
        return True
    want = expected.strip().replace(chr(92), "/").casefold()
    if "/" in want or ":" in want or want.endswith((".ap20", ".ap19", ".ap21", ".als20")):
        return bool(actual_path) and want == actual_path.strip().replace(chr(92), "/").casefold()
    return want == actual_name.casefold()


def _project_tree_identity(payload) -> tuple[str, list[str]]:
    raw = payload.get("tree") if isinstance(payload, dict) else None
    if not isinstance(raw, str) or not raw.strip():
        raise NotFoundError("GetProjectTree sin arbol verificable.")
    lines = [s.strip() for s in raw.splitlines() if s.strip() and not s.strip().startswith(chr(96) * 3)]
    if not lines:
        raise NotFoundError("GetProjectTree sin nombre de proyecto.")
    names = []
    for line in lines[1:]:
        match = re.search(r"PlcSoftware:\s*(.+?)\s*\[PLC Program\]\s*$", line)
        if match:
            names.append(match.group(1).strip())
    return lines[0], names


def _verify_real_plc_backend(backend, path: str, project: str | None) -> str:
    """Read-only proof for the actual MCP GetDevices items-only schema.

    Doctor and GetProjectTree must agree about the active project. GetSoftwareInfo
    must resolve the exact supplied path to a uniquely named PLC in that tree.
    """
    if not isinstance(project, str) or not project.strip():
        raise NotFoundError("Servidor real: selecciona proyecto exacto con --project antes de resolver software.")
    try:
        doctor = backend.call_tool("Doctor", {})
        tree = backend.call_tool("GetProjectTree", {})
        info = backend.call_tool("GetSoftwareInfo", {"softwarePath": path})
    except (TiaCliError, TimeoutError, OSError, ConnectionError) as exc:
        raise NotFoundError("No se pudo comprobar software y proyecto del servidor real.",
                            details={"reason": type(exc).__name__}) from exc
    if not isinstance(doctor, dict) or doctor.get("isConnected") is not True:
        raise NotFoundError("Doctor no confirma una sesion de TIA conectada.")
    name = doctor.get("projectName")
    actual_path = doctor.get("projectPath") or ""
    if not isinstance(name, str) or not name.strip():
        raise NotFoundError("Doctor no expone identidad de proyecto.")
    tree_project, sw_names = _project_tree_identity(tree)
    if tree_project != name:
        raise NotFoundError("Doctor y GetProjectTree apuntan a proyectos distintos.")
    if not _matches_project(project, name, actual_path):
        raise NotFoundError("Proyecto solicitado distinto del proyecto activo.",
                            details={"requestedProject": project, "activeProject": name})
    if not isinstance(info, dict):
        raise NotFoundError("GetSoftwareInfo sin respuesta tipada.")
    info_name = info.get("name")
    if not isinstance(info_name, str) or not info_name.strip():
        raise NotFoundError("GetSoftwareInfo sin identidad de software.")
    if sw_names.count(info_name) != 1:
        raise NotFoundError("Software PLC no unico o no enumerado en GetProjectTree.")
    if not _matches_plc_name(info_name, path):
        raise NotFoundError("Ruta no corresponde al nombre de PLC confirmado.")
    return path


def validate_software_argument(backend, explicit: str, *, project: str | None = None) -> str:
    """Validate a raw softwarePath used by generic call/apply commands.

    No caller-supplied type can be trusted here: the active roster must expose
    exactly one supported identity kind (PLC xor HMI) for the exact path.
    """
    if not isinstance(explicit, str) or not explicit.strip() or explicit != explicit.strip():
        raise NotFoundError("softwarePath crudo vacio o malformado.")
    try:
        payload = backend.call_tool("GetDevices", {})
    except (TiaCliError, TimeoutError, OSError, ConnectionError) as exc:
        raise NotFoundError(
            "No se pudo verificar softwarePath de una llamada generica.",
            details={"reason": type(exc).__name__},
        ) from exc
    typed = _typed_pairs(payload) if isinstance(payload, (dict, list)) else []
    kinds = {("plc" if kind in PLC_TYPES else "hmi") for kind, path in typed
             if path == explicit and (kind in PLC_TYPES or kind in HMI_TYPES)}
    if not kinds:
        if not typed and isinstance(payload, dict) and "items" in payload:
            return _verify_real_plc_backend(backend, explicit, project)
        raise NotFoundError("softwarePath crudo no identificado en GetDevices.")
    recorded = {kind for kind, path in typed if path == explicit}
    if len(kinds) > 1 or recorded - PLC_TYPES - HMI_TYPES:
        raise BindingAmbiguous("softwarePath crudo aparece con tipos incompatibles.")
    return explicit


def resolve(
    backend,
    *,
    plc: str | None = None,
    explicit: str | None = None,
    kind: str = "plc",
    project: str | None = None,
) -> dict:
    """Return a software binding only after querying the current GetDevices roster.

    An explicit software path is an exact selection, never a source of identity.
    The roster must contain a typed PLC/HMI record. Session caches are not proof.
    """
    if kind not in ("plc", "hmi"):
        raise NotFoundError(f"Tipo de software no admitido: {kind!r}.")
    if explicit is not None and (
        not isinstance(explicit, str) or not explicit.strip()
        or explicit != explicit.strip()
    ):
        # Avoid empty and whitespace-mutated selections before any TIA reads.
        raise NotFoundError("El softwarePath explicito no es una ruta valida.")

    try:
        payload = backend.call_tool("GetDevices", {})
    except (TiaCliError, TimeoutError, OSError, ConnectionError) as exc:
        raise NotFoundError(
            "No se pudo validar el software contra GetDevices del proyecto activo.",
            hint="Comprueba la sesion con 'tia doctor'; no adivines la identidad.",
            details={"reason": type(exc).__name__},
        ) from exc

    if not isinstance(payload, (dict, list)):
        raise NotFoundError("GetDevices no devolvio un roster verificable.")

    typed = _typed_pairs(payload)
    known = HMI_TYPES if kind == "hmi" else PLC_TYPES
    if not typed and isinstance(payload, dict) and "items" in payload:
        if kind != "plc":
            raise NotFoundError("Este servidor no expone un verificador de software HMI tipado.")
        if explicit is None:
            raise NotFoundError("GetDevices no incluye rutas software; indica --software verificado.")
        _verify_real_plc_backend(backend, explicit, project)
        if plc and not _matches_plc_name(plc, explicit):
            raise NotFoundError("Nombre de PLC contradictorio con --software.")
        return {"softwarePath": explicit, "plc": plc, "kind": kind,
                "source": "explicit_verified_real", "candidates": [explicit]}

    if explicit is not None:
        # Untyped heuristic strings are insufficient to authorize a requested path.
        matched = [(device_kind, path) for device_kind, path in typed
                   if path == explicit and device_kind in known]
        conflicting = [(device_kind, path) for device_kind, path in typed
                       if path == explicit and device_kind not in known]
        if matched and conflicting:
            raise BindingAmbiguous(
                "La ruta solicitada aparece con tipos de software incompatibles.",
                details={"kind": kind, "softwarePath": explicit},
            )
        if not matched:
            raise NotFoundError(
                "La ruta indicada no aparece como software del tipo requerido.",
                hint="Usa 'tia device list' para obtener el softwarePath actual.",
                details={"kind": kind, "softwarePath": explicit},
            )
        if plc and not _matches_plc_name(plc, explicit):
            raise NotFoundError(
                "El nombre de PLC no coincide con el softwarePath solicitado.",
                details={"plc": plc, "softwarePath": explicit},
            )
        return {"softwarePath": explicit, "plc": plc, "kind": kind,
                "source": "explicit", "candidates": [explicit]}

    # A generic string heuristic may assist diagnostics, never target selection.
    if not typed:
        raise NotFoundError("GetDevices no contiene identidades tipadas verificables.")
    found = sorted({path for device_kind, path in typed if device_kind in known})
    if any(path == other_path and other_kind not in known
           for path in found for other_kind, other_path in typed):
        raise BindingAmbiguous("GetDevices asigna tipos incompatibles al software.")
    if plc:
        found = [path for path in found if _matches_plc_name(plc, path)]
        if not found:
            raise NotFoundError(
                f"No se encontro software {kind.upper()} con identidad '{plc}'.",
                details={"plc": plc, "kind": kind},
            )
    if not found:
        raise NotFoundError(
            f"El proyecto no expone ningun software {kind.upper()} identificable.",
            hint="Enumera devices con 'tia device list' antes de continuar.",
            details={"plc": plc, "kind": kind},
        )
    if len(found) > 1:
        raise BindingAmbiguous(
            f"Hay {len(found)} software {kind.upper()} y no se ha elegido uno.",
            hint="Usa --software RUTA exacta del roster actual.",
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
