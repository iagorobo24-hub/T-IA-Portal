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
sería peor que no tenerlo."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from ..core.errors import TiaCliError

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


def clear_last_compile() -> None:
    """Invalida la compilación registrada tras una escritura.

    Una compilación 0/0 obtenida antes de una modificación no autoriza guardar
    el estado modificado. Debe volver a compilarse tras cada escritura.
    """
    state = load_state()
    state["lastCompile"] = None
    save_state(state)


def _directory_fingerprint(directory: Path) -> dict[str, str]:
    """Calcula SHA256 de cada archivo del directorio, relativa a su raíz."""
    files: dict[str, str] = {}
    for path in sorted(directory.rglob("*")):
        if path.is_file():
            rel = path.relative_to(directory).as_posix()
            digest = hashlib.sha256()
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
            files[rel] = digest.hexdigest()
    return files


def make_backup(project_path: str, out_dir: str | None = None) -> dict:
    """Copia de seguridad del proyecto TIA antes de la primera escritura de la sesión.

    Copia el directorio completo del proyecto (no solo el .ap20), ya que un
    proyecto TIA Portal incluye subdirectorios como ``IM``, ``System``,
    ``Vci``, ``XRef``, ``src`` necesarios para su integridad.

    Advertencia: copiar mientras TIA Portal tiene el proyecto abierto puede
    producir archivos inconsistentes (p. ej. ``IM/SearchIndex`` se regenera al
    abrir). Los archivos bloqueados por TIA se omiten y se registran en
    ``skipped_files``. El backup es una referencia de estado, no una
    instantánea atómica garantizada.

    Devuelve rutas, tamaños, sha256, fingerprints y lista de archivos copiados
    / omitidos para evidencias.
    """
    source = Path(project_path).expanduser()
    if not source.exists():
        raise FileNotFoundError(f"No existe el proyecto: {source}")
    if source.is_file():
        if source.suffix.lower() not in {".ap20", ".ap21", ".zap20", ".zap21"}:
            raise ValueError(f"Extensión no reconocida como proyecto TIA: {source.name}")
        project_dir = source.parent
        ap20_name = source.name
    else:
        project_dir = source
        ap20_files = list(project_dir.glob("*.ap20")) + list(project_dir.glob("*.ap21"))
        if not ap20_files:
            raise ValueError(f"No se encontró archivo .ap20 en {project_dir}")
        ap20_name = ap20_files[0].name

    target_dir = Path(out_dir).expanduser() if out_dir else state_dir() / "backups"
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")

    # Directorio de backup completo (no solo el .ap20)
    backup_dir = target_dir / f"{project_dir.name}.{stamp}.bak"
    backup_dir.mkdir(parents=True, exist_ok=True)

    # Copiar todos los archivos del proyecto, manejando archivos bloqueados por TIA
    copied_files: list[str] = []
    skipped_files: list[dict] = []
    for src_file in sorted(project_dir.rglob("*")):
        if not src_file.is_file():
            continue
        rel = src_file.relative_to(project_dir).as_posix()
        dst_file = backup_dir / rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(src_file, dst_file)
            copied_files.append(rel)
        except (OSError, PermissionError, shutil.Error) as exc:
            skipped_files.append({"file": rel, "error": str(exc)})

    # Verificar que el .ap20 se copió (esencial para restauración)
    if ap20_name not in copied_files and ap20_name not in [s["file"] for s in skipped_files]:
        raise TiaCliError(
            f"No se pudo copiar el archivo .ap20 '{ap20_name}' del proyecto. "
            "Sin el .ap20 no hay backup restaurable y no se autoriza escritura.",
            details={"project_dir": str(project_dir), "skipped": skipped_files},
        )

    # Si hay archivos omitidos por bloqueo de TIA, el backup no es íntegro.
    # No se autoriza escritura sin justificación comprobada.
    if skipped_files:
        raise TiaCliError(
            f"Backup incompleto: {len(skipped_files)} archivo(s) omitido(s) por bloqueo de TIA. "
            "Un backup con archivos omitidos no puede considerarse íntegro "
            "sin justificación comprobada. Cierre TIA Portal y reintente.",
            details={"project_dir": str(project_dir), "skipped": skipped_files},
        )

    # Calcular fingerprint del directorio de backup (todos los archivos copiados)
    file_hashes = _directory_fingerprint(backup_dir)
    combined = "".join(f"{k}:{v}" for k, v in sorted(file_hashes.items()))
    directory_sha256 = hashlib.sha256(combined.encode("utf-8")).hexdigest()

    # Hash del .ap20 copiado
    ap20_digest = None
    ap20_path = backup_dir / ap20_name
    if ap20_path.exists():
        ap20_digest = hashlib.sha256()
        with ap20_path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                ap20_digest.update(chunk)
        ap20_digest = ap20_digest.hexdigest()

    # Tamaño del .ap20 (para compatibilidad con tests existentes)
    ap20_bytes = ap20_path.stat().st_size if ap20_path.exists() else 0

    result = {
        "source": str(project_dir / ap20_name),
        "source_directory": str(project_dir),
        "backup": str(backup_dir),
        "backup_type": "full_directory_copy",
        "copied_files": copied_files,
        "skipped_files": skipped_files,
        "file_count": len(copied_files),
        "bytes": ap20_bytes,
        "ap20_sha256": ap20_digest,
        "sha256": ap20_digest or directory_sha256,
        "directory_sha256": directory_sha256,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "warning": ("Backup tomado con el proyecto posiblemente abierto; "
                    f"{len(skipped_files)} archivo(s) bloqueado(s) omitido(s). "
                    "Verificar integridad antes de confiar en él.") if skipped_files else None,
    }
    state = load_state()
    state["backup"] = result
    save_state(state)
    return result
