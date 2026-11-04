"""Backends del CLI.

Tres implementaciones del mismo protocolo mínimo (``list_tools`` / ``call_tool`` /
``close``):

* ``McpStdioBackend``  — habla JSON-RPC 2.0 por stdio con un servidor MCP del workspace.
  Es el transporte real; el mismo que usa ``30-tools/scripts/Invoke-McpToolCall.ps1``.
* ``MockTiaBackend``   — proyecto sintético en memoria. Permite verificar el contrato
  del CLI (sobres, códigos de salida, compuertas) sin TIA, sin Openness y sin .NET.
* ``DaemonBackend``    — proxy a un proceso que mantiene la sesión abierta (``daemon.py``).

Nada de este módulo carga ``Siemens.Engineering.dll``: Openness es .NET Framework 4.8
con Remoting, así que sólo el servidor MCP (``net48``) puede hablar con TIA Portal.
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
from collections import deque

from ..core.errors import ToolError, TransportError

PROTOCOL_VERSION = "2025-06-18"
CLIENT_INFO = {"name": "cli-anything-tia", "version": "0.1.0"}


class _Backend:
    """Protocolo mínimo compartido."""

    transport = "unknown"

    def list_tools(self) -> list[dict]:
        raise NotImplementedError

    def call_tool(self, name: str, arguments: dict | None = None, *, timeout: float | None = None) -> dict:
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError

    def __enter__(self):
        return self

    def __exit__(self, *_exc) -> None:
        self.close()


class McpStdioBackend(_Backend):
    """Cliente MCP stdio: un proceso, una sesión, peticiones serializadas."""

    transport = "stdio"

    def __init__(
        self,
        command: str,
        args: list[str] | None = None,
        *,
        cwd: str | None = None,
        timeout: float = 300.0,
    ) -> None:
        self.command = command
        self.args = list(args or [])
        self.timeout = timeout
        self._stderr_tail: deque[str] = deque(maxlen=40)
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._next_id = 0
        try:
            self._proc = subprocess.Popen(
                [command, *self.args],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=cwd,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except FileNotFoundError as exc:
            raise TransportError(
                f"No existe el ejecutable del servidor MCP: {command}",
                hint="Compila el servidor con 30-tools/mcp/<servidor>/build.ps1 o pasa --server-cmd.",
                details={"command": command},
            ) from exc
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()
        self._handshake()

    # -- hilos de lectura -------------------------------------------------
    def _read_stdout(self) -> None:
        assert self._proc.stdout is not None
        for line in self._proc.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def _read_stderr(self) -> None:
        assert self._proc.stderr is not None
        for line in self._proc.stderr:
            self._stderr_tail.append(line.rstrip())

    # -- JSON-RPC ---------------------------------------------------------
    def _send(self, payload: dict) -> None:
        if self._proc.poll() is not None:
            raise TransportError(
                "El servidor MCP terminó antes de recibir la petición.",
                details={"stderr": list(self._stderr_tail)},
            )
        assert self._proc.stdin is not None
        self._proc.stdin.write(json.dumps(payload, separators=(",", ":")) + "\n")
        self._proc.stdin.flush()

    def _await(self, request_id: int, timeout: float) -> dict:
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TransportError(
                    f"Timeout esperando la respuesta MCP id={request_id} ({timeout:.0f}s).",
                    hint="Una llamada a Openness puede tardar minutos; sube --timeout o usa `tia daemon start`.",
                    details={"stderr": list(self._stderr_tail)},
                )
            try:
                line = self._lines.get(timeout=remaining)
            except queue.Empty:
                continue
            if line is None:
                raise TransportError(
                    "El servidor MCP cerró stdout.",
                    details={"exitCode": self._proc.poll(), "stderr": list(self._stderr_tail)},
                )
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                # Los servidores escriben trazas sueltas por stdout en algunos perfiles.
                self._stderr_tail.append(line)
                continue
            if message.get("id") != request_id:
                continue  # notificación o respuesta de otra petición
            return message

    def _request(self, method: str, params: dict, timeout: float | None = None) -> dict:
        self._next_id += 1
        request_id = self._next_id
        self._send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
        message = self._await(request_id, timeout if timeout is not None else self.timeout)
        if "error" in message and message["error"]:
            error = message["error"]
            raise ToolError(
                f"{method} falló: {error.get('message', error)}",
                details={"serverError": error},
            )
        return message.get("result") or {}

    def _notify(self, method: str) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": {}})

    def _handshake(self) -> None:
        self._request(
            "initialize",
            {"protocolVersion": PROTOCOL_VERSION, "capabilities": {}, "clientInfo": CLIENT_INFO},
            timeout=min(self.timeout, 60.0),
        )
        self._notify("notifications/initialized")

    # -- superficie pública ----------------------------------------------
    def list_tools(self) -> list[dict]:
        return list(self._request("tools/list", {}).get("tools") or [])

    def call_tool(self, name: str, arguments: dict | None = None, *, timeout: float | None = None) -> dict:
        result = self._request(
            "tools/call", {"name": name, "arguments": arguments or {}}, timeout=timeout
        )
        texts = [c.get("text", "") for c in result.get("content") or [] if c.get("type") == "text"]
        raw = "\n".join(t for t in texts if t)
        if result.get("isError"):
            raise ToolError(
                f"{name} devolvió error: {raw[:800] or 'sin detalle'}",
                details={"tool": name, "arguments": arguments or {}, "response": raw[:4000]},
            )
        parsed: dict
        try:
            loaded = json.loads(raw) if raw else {}
            parsed = loaded if isinstance(loaded, dict) else {"result": loaded}
        except json.JSONDecodeError:
            parsed = {"text": raw}
        parsed.setdefault("tool", name)
        return parsed

    def close(self) -> None:
        try:
            if self._proc.poll() is None and self._proc.stdin is not None:
                self._proc.stdin.close()
                self._proc.wait(timeout=10)
        except Exception:
            pass
        finally:
            if self._proc.poll() is None:
                self._proc.terminate()
                try:
                    self._proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self._proc.kill()


# ---------------------------------------------------------------------------
# Motor sintético: el "TIA de mentira" que valida el contrato del CLI.
# ---------------------------------------------------------------------------

MOCK_TREE = {
    "name": "Project_RocaRoibas",
    "path": "Project_RocaRoibas",
    "children": [
        {
            "name": "PLC_1",
            "path": "PLC_1",
            "children": [
                {"name": "Program blocks", "path": "PLC_1/Program blocks", "children": [
                    {"name": "OB_Main", "path": "PLC_1/Program blocks/OB_Main", "type": "OB"},
                    {"name": "FB_Motor", "path": "PLC_1/Program blocks/FB_Motor", "type": "FB"},
                    {"name": "FC_Util", "path": "PLC_1/Program blocks/FC_Util", "type": "FC"},
                ]},
                {"name": "PLC tags", "path": "PLC_1/PLC tags", "children": [
                    {"name": "Default tag table", "path": "PLC_1/PLC tags/Default tag table"},
                ]},
            ],
        },
        {"name": "HMI_1", "path": "HMI_1", "children": []},
    ],
}

MOCK_BLOCKS = [
    {"name": "OB_Main", "path": "PLC_1/Program blocks/OB_Main", "type": "OB", "isFailsafe": False, "number": 1},
    {"name": "FB_Motor", "path": "PLC_1/Program blocks/FB_Motor", "type": "FB", "isFailsafe": False, "number": 10},
    {"name": "FC_Util", "path": "PLC_1/Program blocks/FC_Util", "type": "FC", "isFailsafe": False, "number": 20},
]

MOCK_TAGS = [
    {"name": "Motor_Start", "dataType": "Bool", "address": "%I0.0", "isSafety": False},
    {"name": "Motor_Run", "dataType": "Bool", "address": "%Q0.0", "isSafety": False},
    {"name": "Speed_Sp", "dataType": "Real", "address": "%MD10", "isSafety": False},
]


class MockTiaBackend(_Backend):
    """Proyecto sintético: ejercita el CLI completo sin TIA Portal instalado."""

    transport = "mock"

    def __init__(self, project: str = "Project_RocaRoibas") -> None:
        self.project = project
        self.attached: str | None = None
        self.compiled = False
        self.compiled_errors = 0
        self.saved = False
        self.calls: list[tuple[str, dict]] = []

    def list_tools(self) -> list[dict]:
        return [
            {"name": "Doctor", "description": "Inicializa Openness y reporta versión y membresía Siemens."},
            {"name": "AttachToOpenProject", "description": "Adjunta a la instancia de TIA abierta por nombre."},
            {"name": "GetProjectTree", "description": "Árbol real de objetos de ingeniería."},
            {"name": "GetBlocks", "description": "Bloques del PLC con isFailsafe."},
            {"name": "GetTags", "description": "Tags del PLC con isSafety."},
            {"name": "GetBlockSource", "description": "Fuente SCL/STL/LAD exportada de un bloque."},
            {"name": "CompileSoftware", "description": "Compila el software y devuelve errores/avisos."},
            {"name": "SaveProject", "description": "Guarda el proyecto."},
            {"name": "DownloadToPlc", "description": "Descarga al PLC objetivo."},
        ]

    def call_tool(self, name: str, arguments: dict | None = None, *, timeout: float | None = None) -> dict:
        arguments = arguments or {}
        self.calls.append((name, arguments))
        if name == "Doctor":
            return {"opennessVersion": "V20", "siemensMember": True, "mode": "WithoutUserInterface"}
        if name == "AttachToOpenProject":
            wanted = arguments.get("projectName") or arguments.get("name") or ""
            if wanted != self.project:
                raise ToolError(
                    f"No hay ninguna instancia de TIA con el proyecto '{wanted}'.",
                    details={"available": [self.project]},
                )
            self.attached = wanted
            return {"attached": True, "project": wanted, "mode": "WithUserInterface"}
        if name == "GetProjectTree":
            return {"project": self.project, "tree": MOCK_TREE}
        if name == "GetBlocks":
            return {"plc": arguments.get("plcName", "PLC_1"), "blocks": MOCK_BLOCKS}
        if name == "GetTags":
            return {"plc": arguments.get("plcName", "PLC_1"), "tags": MOCK_TAGS}
        if name == "GetBlockSource":
            path = arguments.get("path", "")
            match = next((b for b in MOCK_BLOCKS if b["path"] == path), None)
            if match is None:
                raise ToolError(f"El bloque no existe: {path}", hint="Saca la ruta de `tia tree`.")
            return {
                "path": path,
                "language": "SCL" if match["type"] in {"FB", "FC"} else "STL",
                "source": f'// {match["name"]} (mock)\nIF "Motor_Start" THEN\n    "Motor_Run" := TRUE;\nEND_IF;\n',
            }
        if name == "CompileSoftware":
            self.compiled = True
            # Seam de test: simula una compilación que no queda en 0/0.
            self.compiled_errors = int(
                arguments.get("forceErrors") or os.environ.get("TIA_CLI_MOCK_FORCE_ERRORS") or 0
            )
            return {
                "errors": self.compiled_errors,
                "warnings": 0,
                "messages": [] if self.compiled_errors == 0 else [{"severity": "error", "text": "mock"}],
            }
        if name == "SaveProject":
            self.saved = True
            return {"saved": True, "project": self.project}
        if name == "DownloadToPlc":
            return {"downloaded": True, "target": arguments.get("target", "PLCSIM")}
        raise ToolError(
            f"La herramienta '{name}' no existe en este servidor.",
            hint="Usa `tia tools list` para ver el roster real.",
            details={"tool": name},
        )

    def close(self) -> None:
        pass


def make_backend(transport: str, *, command: str | None = None, args: list[str] | None = None,
                 timeout: float = 300.0, cwd: str | None = None) -> _Backend:
    """Fábrica usada por los comandos y por los tests."""
    transport = (transport or "mock").lower()
    if transport == "mock":
        return MockTiaBackend()
    if transport == "stdio":
        if not command:
            raise TransportError("Falta el ejecutable del servidor MCP (--server-cmd).")
        return McpStdioBackend(command, args, cwd=cwd, timeout=timeout)
    if transport == "daemon":
        from .daemon import connect_daemon

        return connect_daemon(timeout=timeout)
    raise TransportError(f"Transporte desconocido: {transport}", hint="Usa mock, stdio o daemon.")


def default_transport() -> str:
    return os.environ.get("TIA_CLI_TRANSPORT", "stdio")


def eprint(*parts: object) -> None:
    print(*parts, file=sys.stderr)
