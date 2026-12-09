"""Daemon de sesión: un solo dueño de Openness, muchos comandos.

Por qué existe: abrir o adjuntar una sesión Openness cuesta decenas de segundos y
TIA Portal no admite dos clientes concurrentes sobre el mismo proyecto. Un CLI que
arranca el servidor MCP en cada comando paga ese coste siempre. El daemon arranca el
servidor **una vez**, mantiene el attach, serializa las peticiones y expone un socket
loopback autenticado con token.

No es un servicio de Windows a propósito: un servicio no puede adjuntarse a la
instancia de TIA que el ingeniero tiene abierta (sólo crea instancias headless).
"""

from __future__ import annotations

import contextlib
import json
import os
import secrets
import socket
import subprocess
import threading
import time
from pathlib import Path

from ..core.errors import TransportError
from .tia_backend import MockTiaBackend, _Backend, make_backend

_TOKEN_ENV = "TIA_CLI_DAEMON_TOKEN"


def daemon_file() -> Path:
    from ..core.session import state_dir

    return state_dir() / "daemon.json"


def _write_daemon_file(payload: dict) -> None:
    path = daemon_file()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _acquire_instance_lock():
    """Un solo daemon por máquina. Devuelve el handle o None si ya hay otro."""
    path = daemon_file().with_suffix(".lock")
    handle = open(path, "a+", encoding="utf-8")
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return handle
    except OSError:
        handle.close()
        return None


def _read_daemon_file() -> dict | None:
    path = daemon_file()
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


class _Server:
    def __init__(self, backend: _Backend, token: str) -> None:
        self.backend = backend
        self.token = token
        self.lock = threading.Lock()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        self.stopping = threading.Event()

    def serve_forever(self) -> None:
        while not self.stopping.is_set():
            try:
                conn, _addr = self.sock.accept()
            except OSError:
                break
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn: socket.socket) -> None:
        with conn:
            conn.settimeout(30.0)
            try:
                line = _read_line(conn)
                request = json.loads(line) if line else {}
            except (OSError, json.JSONDecodeError):
                return
            if request.get("token") != self.token:
                _send_line(conn, {"ok": False, "error": {"code": "TIA_TRANSPORT", "message": "Token inválido."}})
                return
            try:
                op = request.get("op")
                if op == "ping":
                    _send_line(conn, {"ok": True, "result": {"pong": True, "pid": os.getpid(),
                                                             "transport": self.backend.transport}})
                    return
                if op == "shutdown":
                    _send_line(conn, {"ok": True, "result": {"stopping": True}})
                    self.stop()
                    return
                with self.lock:  # serialización: una operación Openness a la vez
                    if op == "list":
                        result = {"tools": self.backend.list_tools()}
                    else:
                        result = self.backend.call_tool(
                            request["tool"], request.get("arguments") or {},
                            timeout=request.get("timeout"),
                        )
                _send_line(conn, {"ok": True, "result": result})
            except Exception as exc:  # noqa: BLE001 - el contrato es devolver el error tipado
                payload = exc.to_dict() if hasattr(exc, "to_dict") else {"code": "TIA_ERROR", "message": str(exc)}
                _send_line(conn, {"ok": False, "error": payload})

    def stop(self) -> None:
        self.stopping.set()
        try:
            self.sock.close()
        except OSError:
            pass


def _read_line(conn: socket.socket) -> str:
    buffer = b""
    while b"\n" not in buffer:
        chunk = conn.recv(65536)
        if not chunk:
            break
        buffer += chunk
    return buffer.decode("utf-8", "replace").strip()


def _send_line(conn: socket.socket, payload: dict) -> None:
    conn.sendall((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))


def serve(transport: str = "stdio", *, command: str | None = None, args: list[str] | None = None) -> int:
    """Bucle del daemon. Se ejecuta en un proceso propio (``tia daemon serve``)."""
    lock = _acquire_instance_lock()
    if lock is None:
        print("ya hay un daemon vivo en esta máquina; no se arranca otro", flush=True)
        return 0
    backend = MockTiaBackend() if transport == "mock" else make_backend(transport, command=command, args=args)
    token = secrets.token_hex(24)
    os.environ[_TOKEN_ENV] = token
    server = _Server(backend, token)
    payload = {
        "pid": os.getpid(),
        "port": server.port,
        "token": token,
        "transport": transport,
        "startedAt": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    _write_daemon_file(payload)
    print(f"tia daemon escuchando en 127.0.0.1:{server.port} (pid {os.getpid()})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
        backend.close()
        path = daemon_file()
        if path.exists():
            with contextlib.suppress(OSError):
                path.unlink()
        with contextlib.suppress(OSError):
            lock.close()
    return 0


def status() -> dict:
    info = _read_daemon_file()
    if not info:
        return {"running": False}
    try:
        with socket.create_connection(("127.0.0.1", int(info["port"])), timeout=2.0) as conn:
            _send_line(conn, {"token": info.get("token"), "op": "ping"})
            probe = json.loads(_read_line(conn) or "{}")
        return {"running": bool(probe.get("ok")), **info, "token": "***"}
    except OSError:
        return {"running": False, "stale": True, **{k: v for k, v in info.items() if k != "token"}}


def stop() -> bool:
    info = _read_daemon_file()
    if not info:
        return False
    try:
        with socket.create_connection(("127.0.0.1", int(info["port"])), timeout=2.0) as conn:
            _send_line(conn, {"token": info.get("token"), "op": "shutdown"})
    except OSError:
        pass
    pid = info.get("pid")
    if isinstance(pid, int):
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            else:
                os.kill(pid, 15)
        except OSError:
            pass
    path = daemon_file()
    if path.exists():
        with contextlib.suppress(OSError):
            path.unlink()
    return True


class DaemonBackend(_Backend):
    """Cliente del daemon: mismo protocolo que un backend directo."""

    transport = "daemon"

    def __init__(self, port: int, token: str, timeout: float = 300.0) -> None:
        self.port = port
        self.token = token
        self.timeout = timeout

    def _request(self, payload: dict) -> dict:
        payload = {**payload, "token": self.token}
        try:
            with socket.create_connection(("127.0.0.1", self.port), timeout=self.timeout) as conn:
                conn.settimeout(self.timeout)
                _send_line(conn, payload)
                response = json.loads(_read_line(conn) or "{}")
        except OSError as exc:
            raise TransportError(
                f"No se pudo hablar con el daemon en 127.0.0.1:{self.port}: {exc}",
                hint="Arráncalo con `tia daemon start`.",
            ) from exc
        if not response.get("ok"):
            error = response.get("error") or {}
            from ..core.errors import TiaCliError

            raise TiaCliError(error.get("message", "error del daemon"), details=error)
        return response.get("result") or {}

    def list_tools(self) -> list[dict]:
        return list(self._request({"op": "list"}).get("tools") or [])

    def call_tool(self, name: str, arguments: dict | None = None, *, timeout: float | None = None) -> dict:
        return self._request({"op": "call", "tool": name, "arguments": arguments or {}, "timeout": timeout})

    def close(self) -> None:
        pass  # el socket no se retiene entre comandos


def connect_daemon(timeout: float = 300.0) -> DaemonBackend:
    info = _read_daemon_file()
    if not info:
        raise TransportError(
            "No hay daemon en marcha.",
            hint="Arranca uno con `tia daemon start` o usa --transport stdio.",
        )
    return DaemonBackend(int(info["port"]), info.get("token", ""), timeout=timeout)
