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
from pathlib import Path

from ..core.errors import ToolError, TransportError

PROTOCOL_VERSION = "2025-06-18"
CLIENT_INFO = {"name": "cli-anything-tia", "version": "0.2.0"}


class _Backend:
    """Protocolo mínimo compartido."""

    # El módulo-no carga ``Siemens.Engineering.dll``: Openness es .NET Framework 4.8 con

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

    # El módulo no carga ``Siemens.Engineering.dll``: Openness es .NET Framework 4.8 con
    # Remoting, así que solo el servidor MCP (``net48``) puede hablar con TIA Portal.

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

MOCK_SOFTWARE = "PLC_1/Software"

MOCK_DEVICES = {
    "devices": [
        {
            "name": "PLC_1",
            "path": "PLC_1",
            "type": "Plc",
            "softwarePath": MOCK_SOFTWARE,
            "items": [
                {"name": "PLC_1", "path": "PLC_1", "type": "Plc", "slot": 1},
                {"name": "DI_16", "path": "PLC_1/DI_16", "type": "IoModule"},
            ],
        },
        {
            "name": "HMI_1",
            "path": "HMI_1",
            "type": "Hmi",
            "softwarePath": "HMI_1/Software",
            "items": [{"name": "HMI_1", "path": "HMI_1", "type": "Hmi"}],
        },
    ]
}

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
                {"name": "PLC types", "path": "PLC_1/PLC types", "children": [
                    {"name": "UDT_Motor", "path": "PLC_1/PLC types/UDT_Motor", "type": "UDT"},
                ]},
            ],
        },
        {"name": "HMI_1", "path": "HMI_1", "children": []},
    ],
}

MOCK_BLOCKS = [
    {"name": "OB_Main", "path": "PLC_1/Program blocks/OB_Main", "type": "OB",
     "isFailsafe": False, "number": 1, "language": "STL"},
    {"name": "FB_Motor", "path": "PLC_1/Program blocks/FB_Motor", "type": "FB",
     "isFailsafe": False, "number": 10, "language": "SCL"},
    {"name": "FC_Util", "path": "PLC_1/Program blocks/FC_Util", "type": "FC",
     "isFailsafe": False, "number": 20, "language": "SCL"},
]

MOCK_SOURCES = {
    "PLC_1/Program blocks/OB_Main": '// OB_Main (mock)\n"CALL FB_Motor"\n',
    "PLC_1/Program blocks/FB_Motor": (
        '// FB_Motor (mock)\nIF "Motor_Start" THEN\n    "Motor_Run" := TRUE;\nEND_IF;\n'
    ),
    "PLC_1/Program blocks/FC_Util": '// FC_Util (mock)\n"Motor_Run" := FALSE;\n',
}

MOCK_TAGS = [
    {"name": "Motor_Start", "dataType": "Bool", "address": "%I0.0", "isSafety": False,
     "table": "Default tag table"},
    {"name": "Motor_Run", "dataType": "Bool", "address": "%Q0.0", "isSafety": False,
     "table": "Default tag table"},
    {"name": "Speed_Sp", "dataType": "Real", "address": "%MD10", "isSafety": False,
     "table": "Default tag table"},
]


def _mock_roster() -> list[str]:
    from ..core.registry import iter_verbs, load

    names: set[str] = set()
    try:
        for verb in iter_verbs(load()):
            names.update(verb.tools)
    except Exception:  # registro ilegible: el mock sigue sirviendo su base
        pass
    names.update(
        {
            "Doctor", "AttachToOpenProject", "ConnectIsolated", "GetProjectTree",
            "GetBlocks", "GetTags", "CompileSoftware", "SaveProject", "DownloadToPlc",
            "FindTools", "CallTool",
        }
    )
    omitted = {t.strip() for t in os.environ.get("TIA_CLI_MOCK_OMIT_TOOLS", "").split(",") if t.strip()}
    return sorted(names - omitted)


class MockTiaBackend(_Backend):
    """Proyecto sintético con las firmas reales del roster (`softwarePath`, `blockPath`)."""

    transport = "mock"

    def __init__(self, project: str = "Project_RocaRoibas") -> None:
        self._state_file = self._state_path()
        self.compiled = False
        self.compiled_errors = 0
        self.calls: list[tuple[str, dict]] = []
        stored = self._load()
        self.project = stored.get("project") or project
        self.attached: str | None = stored.get("attached")
        self.online = bool(stored.get("online", False))
        self.saved = bool(stored.get("saved", False))
        self.blocks = stored.get("blocks") or [dict(b) for b in MOCK_BLOCKS]
        self.sources = stored.get("sources") or dict(MOCK_SOURCES)
        self.tags = stored.get("tags") or [dict(t) for t in MOCK_TAGS]
        self.types = stored.get("types") or [
            {"name": "UDT_Motor", "path": "PLC_1/PLC types/UDT_Motor", "isFailsafe": False}
        ]

    # -- persistencia: el mock sobrevive entre comandos, como TIA de verdad ----
    @staticmethod
    def _state_path() -> Path:
        override = os.environ.get("TIA_CLI_MOCK_STATE")
        if override:
            return Path(override)
        from ..core.session import state_dir

        return state_dir() / "mock-project.json"

    def _load(self) -> dict:
        try:
            return json.loads(self._state_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    def _persist(self) -> None:
        try:
            self._state_file.parent.mkdir(parents=True, exist_ok=True)
            self._state_file.write_text(
                json.dumps({
                    "project": self.project, "attached": self.attached,
                    "online": self.online, "saved": self.saved,
                    "blocks": self.blocks, "sources": self.sources,
                    "tags": self.tags, "types": self.types,
                }, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    # -- superficie ------------------------------------------------------
    def list_tools(self) -> list[dict]:
        return [{"name": name, "description": f"{name} (mock)"} for name in _mock_roster()]

    def call_tool(self, name: str, arguments: dict | None = None, *, timeout: float | None = None) -> dict:
        args = dict(arguments or {})
        self.calls.append((name, args))
        omitted = {t.strip() for t in os.environ.get("TIA_CLI_MOCK_OMIT_TOOLS", "").split(",") if t.strip()}
        if name in omitted:
            raise ToolError(f"La herramienta '{name}' no existe en este servidor (mock omit).")
        software = args.get("softwarePath") or args.get("plcName") or MOCK_SOFTWARE
        args["softwarePath"] = software

        handler = getattr(self, f"_tool_{name}", None)
        if handler is None:
            raise ToolError(
                f"La herramienta '{name}' no existe en este servidor.",
                hint="Usa `tia tools list` para ver el roster real.",
                details={"tool": name},
            )
        result = handler(args)
        self._persist()
        return result

    # -- sesión y proyecto ------------------------------------------------
    def _tool_Doctor(self, _args: dict) -> dict:
        return {"opennessVersion": "V20", "siemensMember": True, "mode": "WithoutUserInterface"}

    def _tool_AttachToOpenProject(self, args: dict) -> dict:
        wanted = args.get("projectName") or ""
        if wanted != self.project:
            raise ToolError(
                f"No hay ninguna instancia de TIA con el proyecto '{wanted}'.",
                details={"available": [self.project]},
            )
        self.attached = wanted
        return {"attached": True, "project": wanted, "mode": "WithUserInterface"}

    def _tool_GetProject(self, _args: dict) -> dict:
        return {"project": self.project, "path": f"C:/projects/{self.project}.ap20", "saved": self.saved}

    def _tool_GetProjectTree(self, _args: dict) -> dict:
        return {"project": self.project, "tree": MOCK_TREE}

    def _tool_ListPortalProcessProjects(self, _args: dict) -> dict:
        return {"processes": [{"pid": 4242, "project": self.project, "mode": "WithUserInterface"}]}

    def _tool_GetDevices(self, _args: dict) -> dict:
        devices = [dict(d) for d in MOCK_DEVICES["devices"]]
        if os.environ.get("TIA_CLI_MOCK_TWO_PLCS") == "1":
            devices.append({
                "name": "PLC_2", "path": "PLC_2", "type": "Plc",
                "softwarePath": "PLC_2/Software", "items": [],
            })
        return {"devices": devices}

    def _tool_GetDeviceInfo(self, args: dict) -> dict:
        target = args.get("devicePath") or args.get("deviceItemPath") or ""
        for device in MOCK_DEVICES["devices"]:
            if device["path"] == target or target.startswith(device["path"] + "/"):
                return device
        raise ToolError(f"Device inexistente: {target}")

    def _tool_GetDeviceItemTree(self, args: dict) -> dict:
        item = args.get("deviceItemPath") or args.get("devicePath") or "PLC_1"
        return {"deviceItemPath": item, "maxDepth": args.get("maxDepth", 4),
                "items": [{"name": "CPU 1516-3 PN/DP", "path": f"{item}/CPU 1516-3 PN/DP"},
                          {"name": "DI 16x24VDC", "path": f"{item}/DI 16x24VDC"}]}

    def _tool_GetDeviceItemNetworkInfo(self, args: dict) -> dict:
        return {"deviceItemPath": args["deviceItemPath"], "interfaces": [
            {"name": "PROFINET interface_1", "ip": "192.168.0.1", "subnet": "PN/IE_1"}]}

    def _tool_AddDeviceWithFallback(self, args: dict) -> dict:
        # El motor sintético no amplía GetDevices: informa del alta sin fingir el árbol.
        return {"deviceName": args["deviceName"], "mlfb": args["preferredMlfb"],
                "version": args["preferredVersion"], "family": args.get("family", "S7-1500"),
                "added": True}

    def _tool_PlugDeviceItem(self, args: dict) -> dict:
        return {"deviceItemPath": args["deviceItemPath"], "orderNumber": args["orderNumber"],
                "dryRun": args.get("dryRun", True), "plugged": not args.get("dryRun", True)}

    def _tool_EnsureSubnet(self, args: dict) -> dict:
        return {"anchorDeviceItemPath": args["anchorDeviceItemPath"],
                "subnetName": args["subnetName"], "subnetType": args["subnetType"]}

    def _tool_PlcBuildAndImport(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "kind": args["kind"],
                "json": args["json"], "dryRun": args.get("dryRun", True)}

    def _tool_ImportMasterCopyFromGlobalLibrary(self, args: dict) -> dict:
        return {"libraryPath": args["libraryPath"], "masterCopyName": args["masterCopyName"],
                "hmiSoftwarePath": args["hmiSoftwarePath"], "screenName": args["screenName"],
                "imported": True}

    def _tool_TraceTagCause(self, args: dict) -> dict:
        return {"tag": args["tag"], "causes": [{"block": "OB_Main", "network": 1}]}

    def _tool_ExportTechnologyObject(self, args: dict) -> dict:
        target = Path(args["exportPath"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"<!-- {args['toName']} -->", encoding="utf-8")
        return {"toName": args["toName"], "exportPath": str(target)}

    def _tool_GetProjectTopology(self, _args: dict) -> dict:
        return {"subnets": [{"name": "PN/IE_1", "nodes": ["PLC_1", "HMI_1"]}]}

    def _tool_GetDeviceItemIoAddresses(self, args: dict) -> dict:
        return {"deviceItemPath": args["deviceItemPath"],
                "items": [{"name": "DI_16", "addresses": ["%I0.0-%I1.7"]}]}

    def _tool_OpenProject(self, args: dict) -> dict:
        self.project = str(args.get("path", self.project)).rsplit("/", 1)[-1].replace(".ap20", "")
        return {"opened": True, "project": self.project}

    def _tool_CloseProject(self, _args: dict) -> dict:
        return {"closed": True}

    def _tool_SaveProject(self, _args: dict) -> dict:
        self.saved = True
        return {"saved": True, "project": self.project}

    def _tool_SaveAsProject(self, args: dict) -> dict:
        return {"savedAs": True, "path": args.get("path")}

    def _tool_ConnectIsolated(self, _args: dict) -> dict:
        return {"connected": True, "mode": "WithoutUserInterface"}

    # -- software, bloques, tipos ----------------------------------------
    def _tool_GetSoftwareInfo(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "name": "PLC_1", "language": "SCL"}

    def _tool_GetSoftwareTree(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "children": [
            {"name": "Program blocks", "path": f"{args['softwarePath']}/Program blocks"},
            {"name": "PLC tags", "path": f"{args['softwarePath']}/PLC tags"},
        ]}

    def _tool_GetPlcSummary(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "blocks": len(self.blocks),
                "tags": len(self.tags), "types": len(self.types)}

    def _tool_GetState(self, _args: dict) -> dict:
        return {"project": self.project, "online": self.online, "saved": self.saved}

    def _tool_GetBlocks(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "blocks": [dict(b) for b in self.blocks]}

    def _tool_GetBlocksWithHierarchy(self, args: dict) -> dict:
        result = self._tool_GetBlocks(args)
        result["groups"] = [{"name": "Program blocks", "blocks": [b["name"] for b in self.blocks]}]
        return result

    def _find_block(self, path: str) -> dict:
        match = next((b for b in self.blocks if b["path"] == path), None)
        if match is None:
            raise ToolError(f"El bloque no existe: {path}", hint="Saca la ruta de `tia block list`.")
        return match

    def _tool_GetBlockInfo(self, args: dict) -> dict:
        return dict(self._find_block(args.get("blockPath", "")))

    def _tool_GetBlockInterface(self, args: dict) -> dict:
        block = self._find_block(args.get("blockPath", ""))
        return {"path": block["path"], "inputs": [{"name": "Start", "type": "Bool"}], "outputs": []}

    def _tool_GetBlockSource(self, args: dict) -> dict:
        block = self._find_block(args.get("blockPath", ""))
        source = self.sources.get(block["path"], "")
        requested_format = args.get("format", "document")
        # Los bloques STL / mixed-language no tienen Source Document: el MCP real
        # hace fallback a XML y lo indica en Format.
        can_document = block.get("language", "SCL") == "SCL"
        if requested_format == "document" and can_document:
            fmt = "document"
            text = source
        else:
            fmt = "xml"
            text = source  # El mock devuelve el mismo texto; en TIA real sería SimaticML
        truncated = len(text) > args.get("maxChars", 40000)
        if truncated:
            cut = text.rfind("\n", 0, min(args.get("maxChars", 40000), len(text) - 1))
            text = text[:cut if cut > 0 else args.get("maxChars", 40000)]
        return {
            "path": block["path"],
            "text": text,
            "format": fmt,
            "totalChars": len(source),
            "truncated": truncated,
        }

    def _tool_DeletePlcBlock(self, args: dict) -> dict:
        block = self._find_block(args.get("blockPath", ""))
        self.blocks.remove(block)
        self.sources.pop(block["path"], None)
        return {"deleted": True, "path": block["path"]}

    def _tool_ImportBlock(self, args: dict) -> dict:
        source_path = Path(str(args.get("importPath", "")))
        if not source_path.is_file():
            raise ToolError(f"No existe el fichero a importar: {source_path}")
        name = source_path.stem
        target = f"{args.get('groupPath') or 'PLC_1/Program blocks'}/{name}"
        text = source_path.read_text(encoding="utf-8", errors="replace")
        existing = next((b for b in self.blocks if b["path"] == target), None)
        if existing is None:
            self.blocks.append({"name": name, "path": target, "type": "FB",
                                "isFailsafe": False, "language": "SCL"})
        self.sources[target] = text
        return {"imported": True, "path": target, "bytes": len(text)}

    def _tool_ExportBlock(self, args: dict) -> dict:
        block = self._find_block(args.get("blockPath", ""))
        out_dir = Path(str(args.get("exportPath", "")))
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / f"{block['name']}.xml"
        target.write_text(self.sources.get(block["path"], ""), encoding="utf-8")
        return {"exported": 1, "path": str(target)}

    def _tool_ExportBlocks(self, args: dict) -> dict:
        out_dir = Path(str(args.get("exportPath", "")))
        out_dir.mkdir(parents=True, exist_ok=True)
        files = []
        for block in self.blocks:
            target = out_dir / f"{block['name']}.xml"
            target.write_text(self.sources.get(block["path"], ""), encoding="utf-8")
            files.append(str(target))
        return {"exported": len(files), "exportPath": str(out_dir), "files": files}

    def _tool_GetTypes(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "types": [dict(t) for t in self.types]}

    def _tool_GetTypeInfo(self, args: dict) -> dict:
        match = next((t for t in self.types if t["path"] == args.get("typePath")), None)
        if match is None:
            raise ToolError(f"Tipo inexistente: {args.get('typePath')}")
        return dict(match)

    def _tool_GetTypeSource(self, args: dict) -> dict:
        match = self._tool_GetTypeInfo(args)
        return {"path": match["path"], "source": f"TYPE {match['name']}\n  Motor : Bool;\nEND_TYPE\n"}

    def _tool_ExportType(self, args: dict) -> dict:
        match = self._tool_GetTypeInfo(args)
        out_dir = Path(str(args.get("exportPath", "")))
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / f"{match['name']}.xml"
        target.write_text(self._tool_GetTypeSource(args)["source"], encoding="utf-8")
        return {"exported": 1, "path": str(target)}

    def _tool_ExportTypes(self, args: dict) -> dict:
        out_dir = Path(str(args.get("exportPath", "")))
        out_dir.mkdir(parents=True, exist_ok=True)
        files = []
        for item in self.types:
            target = out_dir / f"{item['name']}.xml"
            target.write_text(self._tool_GetTypeSource({"typePath": item["path"]})["source"], encoding="utf-8")
            files.append(str(target))
        return {"exported": len(files), "exportPath": str(out_dir), "files": files}

    def _tool_DeletePlcType(self, args: dict) -> dict:
        self.types = [t for t in self.types if t["path"] != args.get("typePath")]
        return {"deleted": True, "path": args.get("typePath")}

    # -- tags -------------------------------------------------------------
    def _tool_GetPlcTagTables(self, args: dict) -> dict:
        tables = sorted({tag["table"] for tag in self.tags})
        return {"softwarePath": args["softwarePath"],
                "tagTables": [{"name": name, "path": name, "count": sum(1 for t in self.tags if t["table"] == name)}
                              for name in tables]}

    def _tool_GetTags(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "tags": [dict(t) for t in self.tags]}

    def _tool_GetTagInfo(self, args: dict) -> dict:
        match = next((t for t in self.tags if t["name"] == args.get("tagName")), None)
        if match is None:
            raise ToolError(f"Tag inexistente: {args.get('tagName')}")
        return dict(match)

    def _tool_ExportPlcTagTable(self, args: dict) -> dict:
        name = args.get("tagTableName") or "Default tag table"
        rows = [t for t in self.tags if t["table"] == name]
        out_dir = Path(str(args.get("exportPath", "")))
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / f"{name.replace(' ', '_')}.xml"
        body = "".join(f'<Tag Name="{t["name"]}" DataType="{t["dataType"]}" Address="{t["address"]}"/>\n' for t in rows)
        target.write_text(body, encoding="utf-8")
        return {"exported": len(rows), "path": str(target)}

    def _tool_CreateTag(self, args: dict) -> dict:
        name = args.get("name") or args.get("tagName")
        if not name:
            raise ToolError("CreateTag necesita 'name' en --args.")
        self.tags.append({"name": name, "dataType": args.get("dataType", "Bool"),
                          "address": args.get("address", "%M0.0"), "isSafety": False,
                          "table": args.get("tagTableName") or "Default tag table"})
        return {"created": True, "name": name}

    def _tool_UpdateTag(self, args: dict) -> dict:
        match = next((t for t in self.tags if t["name"] == args.get("tagName")), None)
        if match is None:
            raise ToolError(f"Tag inexistente: {args.get('tagName')}")
        match.update({k: v for k, v in args.items() if k in {"dataType", "address"}})
        return {"updated": True, "name": match["name"]}

    def _tool_DeleteTag(self, args: dict) -> dict:
        self.tags = [t for t in self.tags if t["name"] != args.get("tagName")]
        return {"deleted": True, "name": args.get("tagName")}

    def _tool_ImportPlcTagTable(self, args: dict) -> dict:
        source = Path(str(args.get("importPath", "")))
        if not source.is_file():
            raise ToolError(f"No existe el fichero a importar: {source}")
        return {"imported": True, "importPath": str(source), "bytes": source.stat().st_size}

    # -- compilación, online, descarga ------------------------------------
    def _tool_CompileSoftware(self, args: dict) -> dict:
        self.compiled = True
        self.compiled_errors = int(
            args.get("forceErrors") or os.environ.get("TIA_CLI_MOCK_FORCE_ERRORS") or 0
        )
        return {"softwarePath": args["softwarePath"], "errors": self.compiled_errors, "warnings": 0,
                "messages": [] if self.compiled_errors == 0 else [{"severity": "error", "text": "mock"}]}

    def _tool_GetOnlineState(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "online": self.online,
                "address": "192.168.0.1"}

    def _tool_GoOnline(self, args: dict) -> dict:
        self.online = True
        return {"online": True, "ipAddress": args.get("ipAddress") or "192.168.0.1"}

    def _tool_GoOffline(self, args: dict) -> dict:
        self.online = False
        return {"online": False, "softwarePath": args["softwarePath"]}

    def _tool_GoOfflineAll(self, _args: dict) -> dict:
        self.online = False
        return {"online": False, "scope": "all"}

    def _tool_GetPlcRunStateS7(self, args: dict) -> dict:
        return {"ip": args.get("ip"), "state": "RUN", "mode": "RUN"}

    def _tool_CheckDownloadReadiness(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "ready": True,
                "checks": ["offline", "compiled", "no-forces"]}

    def _tool_DownloadToPlc(self, args: dict) -> dict:
        return {"downloaded": True, "target": args.get("targetIpAddress") or "PLCSIM",
                "softwarePath": args["softwarePath"]}

    def _tool_CompareSoftwareToOnline(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "differences": []}

    # -- hmi, xref, tecnología -------------------------------------------
    def _tool_GetHmiScreens(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "screens": [{"name": "Screen_1", "path": "Screen_1"}]}

    def _tool_DescribeHmiScreen(self, args: dict) -> dict:
        return {"screenName": args.get("screenName"), "items": [{"name": "Button_1", "type": "Button"}]}

    def _tool_GetHmiTags(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "tags": [{"name": "HMI_Motor_Run"}]}

    def _tool_GetHmiTagTables(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "tagTables": [{"name": "Default tag table"}]}

    def _tool_GetHmiConnections(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "connections": [{"name": "HMI_Connection_1"}]}

    def _tool_GetHmiProgramInfo(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "screens": 1, "tags": 1}

    def _tool_GetCrossReferences(self, args: dict) -> dict:
        return {"objectPath": args.get("objectPath"),
                "references": [{"block": "OB_Main", "location": "Network 1"}]}

    def _tool_WhereUsed(self, args: dict) -> dict:
        return {"objectPath": args.get("objectPath"), "usages": [{"block": "OB_Main"}]}

    def _tool_GetTechnologyObjects(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "technologyObjects": [
            {"name": "TO_SpeedAxis", "type": "TO_PositioningAxis"}]}

    def _tool_GetWatchTables(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "watchTables": [{"name": "Watch_1"}]}

    def _tool_GetForceTables(self, args: dict) -> dict:
        return {"softwarePath": args["softwarePath"], "forceTables": []}

    def _tool_ProbeGlobalLibrary(self, _args: dict) -> dict:
        return {"libraries": [{"name": "Global library", "open": False}]}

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


def eprint(*parts: object) -> None:
    print(*parts, file=sys.stderr)
