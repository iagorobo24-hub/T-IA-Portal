"""Estado de sesión del CLI.

Qué persiste entre invocaciones y qué no:

* ``session.json`` — proyecto adjunto, último resultado de compilación, historial de
  comandos. Es lo que permite que la compuerta "no guardes si la última compilación
  no fue 0/0" funcione aunque el agente invoque el CLI en procesos distintos.
* El attach de Openness **no** persiste: lo sostiene el proceso servidor MCP. Para eso
  está ``tia daemon`` (ver ``utils/daemon.py``).

Undo/redo: aquí no hay una pila de snapshots al estilo CLI-Anything. Una escritura de
Openness no es reversible en memoria — el "undo" real de este workspace es la copia del
``.ap20`` (``tia backup``) más no guardar. Fingir un undo que no revierte el proyecto
sería peor que no tenerlo.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

SCHEMA_VERSION = 1


def state_dir() -> Path:
    override = os.environ.get("TIA_CLI_HOME")
    if override:
        base = Path(override)
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "TIA-Claude" / "tia-cli"
    else:
        base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / "tia-cli"
    base.mkdir(parents=True, exist_ok=True)
    return base


def session_path() -> Path:
    return state_dir() / "session.json"


def _default_state() -> dict:
    return {
        "schemaVersion": SCHEMA_VERSION,
        "project": None,
        "attached": None,
        "binding": None,
        "bindings": {},
        "online": None,
        "backup": None,
        "lastCompile": None,
        "lastApply": None,
        "history": [],
    }


@contextlib.contextmanager
def _locked(path: Path):
    """Lock exclusivo entre procesos (msvcrt en Windows, flock en POSIX)."""
    lock_path = path.with_suffix(path.suffix + ".lock")
    handle = open(lock_path, "a+", encoding="utf-8")
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()


def load_state() -> dict:
    path = session_path()
    if not path.exists():
        return _default_state()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return _default_state()
    state = _default_state()
    state.update({k: v for k, v in data.items() if k in state})
    return state


def save_state(state: dict) -> None:
    """Escritura atómica: nunca deja un session.json truncado."""
    path = session_path()
    state["schemaVersion"] = SCHEMA_VERSION
    with _locked(path):
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".session-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(state, handle, indent=2, ensure_ascii=False)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)


def record(command: str, *, status: str, project: str | None = None, detail: dict | None = None) -> None:
    state = load_state()
    if project:
        state["project"] = project
    entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "command": command, "status": status}
    if detail:
        entry["detail"] = detail
    history = state.get("history") or []
    history.append(entry)
    state["history"] = history[-200:]
    save_state(state)


def set_last_compile(errors: int, warnings: int, plc: str | None = None) -> None:
    state = load_state()
    state["lastCompile"] = {
        "errors": errors,
        "warnings": warnings,
        "plc": plc,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    save_state(state)


def set_binding(binding: dict, kind: str = "plc") -> None:
    state = load_state()
    bindings = dict(state.get("bindings") or {})
    bindings[kind] = binding
    state["bindings"] = bindings
    if kind == "plc":
        state["binding"] = binding  # compatibilidad con sesiones ya creadas
    save_state(state)


def get_binding(kind: str = "plc") -> dict | None:
    state = load_state()
    bindings = state.get("bindings") or {}
    return bindings.get(kind) or (state.get("binding") if kind == "plc" else None)


def set_online(online: bool, address: str | None = None) -> None:
    state = load_state()
    state["online"] = {"online": bool(online), "address": address,
                       "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    save_state(state)


def set_last_apply(payload: dict) -> None:
    state = load_state()
    state["lastApply"] = payload
    save_state(state)


def make_backup(project_path: str, out_dir: str | None = None) -> dict:
    """Copia el ``.ap20`` antes de la primera escritura de la sesión.

    Devuelve ruta, tamaño y sha256 para que el agente pueda citar la evidencia exacta
    sin volver a leer el binario.
    """
    source = Path(project_path).expanduser()
    if not source.is_file():
        raise FileNotFoundError(f"No existe el proyecto: {source}")
    if source.suffix.lower() not in {".ap20", ".ap21", ".zap20", ".zap21"}:
        raise ValueError(f"Extensión no reconocida como proyecto TIA: {source.name}")
    target_dir = Path(out_dir).expanduser() if out_dir else state_dir() / "backups"
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = target_dir / f"{source.stem}.{stamp}{source.suffix}.bak"
    shutil.copy2(source, target)
    digest = hashlib.sha256()
    with target.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    result = {
        "source": str(source),
        "backup": str(target),
        "bytes": target.stat().st_size,
        "sha256": digest.hexdigest(),
        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    state = load_state()
    state["backup"] = result
    save_state(state)
    return result
