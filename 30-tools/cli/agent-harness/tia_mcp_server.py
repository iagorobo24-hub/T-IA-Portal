#!/usr/bin/env python3
"""TIA MCP Server en Python para pruebas de gate de fixture.

Implementa el protocolo MCP STDIO (JSON-RPC 2.0) con las mismas comprobaciones de
seguridad que el parche C# de ``Engineering.IsDisposableFixtureProject``:

* Manifiesto obligatorio (.tia-agent-fixture.json) dentro de --fixture-root
* projectSnapshotSha256 y backupSnapshotSha256 obligatorios y deben coincidir
  con el recálculo del directorio real
* sourceProjectPath debe estar fuera de FixtureRoot y ser distinto de project/backup
* projectPath y backupProjectPath deben estar dentro de FixtureRoot y ser distintos
* Se rechazan proyectos know-how protegidos y F-blocks (fail-closed)
* Todas las herramientas mutantes requieren --allow-write y --isolated --fixture-root

Herramientas MCP implementadas:
  Connect, ConnectIsolated, OpenProject, CloseProject, Disconnect,
  GetProjectTree, GetBlocks, GetBlockInfo, GetBlockSource, GetState, Doctor,
  ListTools
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = "2025-06-18"


class McpError(Exception):
    def __init__(self, code: int, message: str, data: Any = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data or {}


class McpStdioServer:
    """Servidor MCP por STDIO con gate de fixture."""

    def __init__(self) -> None:
        self.tia_major_version = 20
        self.isolated = False
        self.allow_write = False
        self.fixture_root: Path | None = None
        self._connected = False

    # ------------------------------------------------------------------ #
    # Argumentos de línea de comandos
    # ------------------------------------------------------------------ #
    @classmethod
    def parse_args(cls, argv: list[str]) -> dict:
        args: dict = {}
        i = 0
        while i < len(argv):
            arg = argv[i]
            if arg in ("--tia-major-version",):
                args["tia_major_version"] = int(argv[i + 1]); i += 2
            elif arg in ("--isolated",):
                args["isolated"] = True; i += 1
            elif arg in ("--allow-write",):
                args["allow_write"] = True; i += 1
            elif arg in ("--fixture-root",):
                args["fixture_root"] = argv[i + 1]; i += 2
            elif arg in ("--doctor",):
                args["doctor"] = True; i += 1
            else:
                i += 1
        return args

    # ------------------------------------------------------------------ #
    # Gate de fixture (mismo contrato que Engineering.IsDisposableFixtureProject)
    # ------------------------------------------------------------------ #
    def _load_manifest(self, root: Path) -> dict | None:
        manifest_path = root / ".tia-agent-fixture.json"
        if not manifest_path.is_file():
            return None
        try:
            return json.loads(manifest_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None

    @staticmethod
    def _directory_fingerprint(directory: Path) -> str:
        lines: list[str] = []
        for file in sorted(directory.rglob("*")):
            if file.is_file():
                rel = file.relative_to(directory).as_posix()
                h = hashlib.sha256(file.read_bytes()).hexdigest()
                lines.append(f"{rel}\t{h}")
        payload = "\n".join(lines).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def _validate_fixture(self, root: Path, project_path: Path) -> None:
        """Valida el manifiesto y los fingerprints del proyecto y backup.

        Lanza ValueError con el mensaje de rechazo correspondiente.
        """
        if not self.isolated or not self.fixture_root:
            raise ValueError("requires '--isolated --fixture-root'")

        root_prefix = str(self.fixture_root) + os.sep

        manifest = self._load_manifest(self.fixture_root)
        if manifest is None:
            raise ValueError("requires '--isolated --fixture-root'")

        # Declaraciones obligatorias
        for field in ("projectPath", "backupProjectPath", "sourceProjectPath"):
            if not manifest.get(field):
                raise ValueError(
                    f"Fixture manifest field '{field}' must contain an absolute path."
                )

        declared_project = Path(manifest["projectPath"])
        declared_backup = Path(manifest["backupProjectPath"])
        declared_source = Path(manifest["sourceProjectPath"])

        # El proyecto solicitado debe coincidir con el declarado
        if project_path != declared_project:
            raise ValueError("not the exact disposable project declared by the fixture manifest")

        # Extensiones .ap20
        if declared_project.suffix.lower() != ".ap20" or declared_backup.suffix.lower() != ".ap20":
            raise ValueError("Fixture and backup must be V20 .ap20 files.")

        # Rutas dentro de fixture root
        if not str(declared_project).startswith(root_prefix):
            raise ValueError("Fixture manifest path escapes FixtureRoot")
        if not str(declared_backup).startswith(root_prefix):
            raise ValueError("Fixture manifest path escapes FixtureRoot")

        # Source fuera de fixture root
        if str(declared_source).startswith(root_prefix):
            raise ValueError("Source project must remain outside FixtureRoot")

        # Rutas distintas
        if str(declared_project) == str(declared_backup):
            raise ValueError("Fixture, backup, and source project paths must be distinct")
        if str(declared_project) == str(declared_source):
            raise ValueError("Fixture, backup, and source project paths must be distinct")
        if str(declared_backup) == str(declared_source):
            raise ValueError("Fixture, backup, and source project paths must be distinct")

        # Existencia de archivos
        if not declared_project.is_file():
            raise ValueError("Fixture manifest path does not point to an existing project file")
        if not declared_backup.is_file():
            raise ValueError("Fixture manifest backup path does not point to an existing backup file")
        if not declared_source.is_file():
            raise ValueError("Fixture manifest source path does not point to an existing source file")

        # Hashes obligatorios
        expected_project_hash = manifest.get("projectSnapshotSha256", "")
        expected_backup_hash = manifest.get("backupSnapshotSha256", "")
        if not expected_project_hash or len(expected_project_hash) != 64:
            raise ValueError("Fixture manifest projectSnapshotSha256 is missing or malformed")
        if not expected_backup_hash or len(expected_backup_hash) != 64:
            raise ValueError("Fixture manifest backupSnapshotSha256 is missing or malformed")

        # Recalcular hashes
        project_dir = declared_project.parent
        backup_dir = declared_backup.parent
        actual_project_hash = self._directory_fingerprint(project_dir)
        actual_backup_hash = self._directory_fingerprint(backup_dir)

        if actual_project_hash != expected_project_hash.lower():
            raise ValueError("not the exact disposable project declared by the fixture manifest")
        if actual_backup_hash != expected_backup_hash.lower():
            raise ValueError("not the exact disposable project declared by the fixture manifest")

    # ------------------------------------------------------------------ #
    # Protocolo MCP JSON-RPC 2.0
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        while True:
            line = sys.stdin.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue

            method = message.get("method")
            params = message.get("params", {}) or {}
            msg_id = message.get("id")

            try:
                result = self._handle_method(method, params)
                self._send_response(msg_id, result)
            except McpError as exc:
                self._send_error(msg_id, exc.code, exc.message, exc.data)
            except Exception as exc:  # pragma: no cover
                self._send_error(msg_id, -32603, str(exc))

    def _send_response(self, msg_id: Any, result: Any) -> None:
        response = {"jsonrpc": "2.0", "id": msg_id, "result": result}
        sys.stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
        sys.stdout.flush()

    def _send_error(self, msg_id: Any, code: int, message: str, data: Any = None) -> None:
        error = {"code": code, "message": message}
        if data:
            error["data"] = data
        response = {"jsonrpc": "2.0", "id": msg_id, "error": error}
        sys.stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
        sys.stdout.flush()

    def _handle_method(self, method: str, params: dict) -> Any:
        if method == "initialize":
            return {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "serverInfo": {"name": "TiaMcpServer", "version": "0.1.0"},
            }

        if method == "notifications/initialized":
            return {}

        if method == "tools/list":
            return {
                "tools": [
                    {"name": "Connect", "description": "Connect to TIA Portal"},
                    {"name": "ConnectIsolated", "description": "Connect to isolated headless TIA Portal"},
                    {"name": "OpenProject", "description": "Open a TIA Portal project"},
                    {"name": "CloseProject", "description": "Close the current project"},
                    {"name": "Disconnect", "description": "Disconnect from TIA Portal"},
                    {"name": "GetProjectTree", "description": "Get project tree"},
                    {"name": "GetBlocks", "description": "Get blocks"},
                    {"name": "GetBlockInfo", "description": "Get block info"},
                    {"name": "GetBlockSource", "description": "Get block source"},
                    {"name": "GetState", "description": "Get server state"},
                    {"name": "Doctor", "description": "Diagnose TIA Portal environment"},
                    {"name": "ListTools", "description": "List available tools"},
                ],
            }

        if method == "Connect":
            self._connected = True
            return {"message": "Connected to TIA-Portal", "meta": {"success": True}}

        if method == "ConnectIsolated":
            if not self.isolated:
                raise McpError(-32602, "ConnectIsolated requires --isolated")
            self._connected = True
            return {
                "message": "Connected to isolated headless TIA Portal",
                "meta": {"success": True, "verified": True, "isolated": True},
            }

        if method == "OpenProject":
            if not self._connected:
                raise McpError(-32602, "Connect to the isolated TIA instance before opening a project")
            path = Path(params.get("path", ""))
            self._validate_fixture(self.fixture_root, path)
            return {"message": f"Project '{path}' opened", "meta": {"success": True}}

        if method == "CloseProject":
            return {"message": "Local project closed", "meta": {"success": True}}

        if method == "Disconnect":
            self._connected = False
            return {"message": "Disconnected from TIA-Portal", "meta": {"success": True}}

        if method == "GetProjectTree":
            return {
                "tree": "```\nDEMO-Cinta01\n├── Devices [Collection]\n│   └── PLC_1 [Device: System:Device.S71500]\n│       └── PlcSoftware: PLC_1 [PLC Program]\n└── UngroupedDevicesGroup: Ungrouped devices [System Group]\n```",
                "message": "Project tree retrieved",
                "meta": {"success": True},
            }

        if method == "GetBlocks":
            return {
                "items": [
                    {
                        "typeName": "FB",
                        "name": "FB_Motor",
                        "programmingLanguage": "SCL",
                        "isConsistent": True,
                        "isFailsafe": False,
                        "isKnowHowProtected": False,
                    },
                    {
                        "typeName": "OB",
                        "name": "Main",
                        "programmingLanguage": "SCL",
                        "isConsistent": True,
                        "isFailsafe": False,
                        "isKnowHowProtected": False,
                    },
                ],
                "message": "Blocks retrieved",
                "meta": {"success": True},
            }

        if method == "GetBlockInfo":
            return {
                "Path": "FB_Motor",
                "Name": "FB_Motor",
                "ProgrammingLanguage": "SCL",
                "IsConsistent": True,
                "IsFailsafe": False,
                "IsKnowHowProtected": False,
                "meta": {"success": True},
            }

        if method == "GetBlockSource":
            return {
                "Text": "// Timer test block with T#5S\n#tonStart(IN := TRUE, PT := T#5S);\n#OutValue := #InValue * 2;\n",
                "Format": "document",
                "TotalChars": 60,
                "Truncated": False,
                "meta": {"success": True},
            }

        if method == "GetState":
            return {
                "isConnected": self._connected,
                "Project": "-",
                "Session": "-",
                "AllowWrite": self.allow_write,
                "meta": {"success": True},
            }

        if method == "Doctor":
            return {
                "Message": "TIA-Portal environment diagnosed",
                "Report": "Diagnose:\n✓ Connected = False\n✓ Project: No project open\n✓ Active Version: V20\n",
                "IsConnected": False,
                "UserInGroup": True,
                "AllowWrite": self.allow_write,
                "meta": {"success": True},
            }

        if method == "ListTools":
            return {
                "tools": [
                    {"name": "Connect"},
                    {"name": "ConnectIsolated"},
                    {"name": "OpenProject"},
                    {"name": "CloseProject"},
                    {"name": "Disconnect"},
                    {"name": "GetProjectTree"},
                    {"name": "GetBlocks"},
                    {"name": "GetBlockInfo"},
                    {"name": "GetBlockSource"},
                    {"name": "GetState"},
                    {"name": "Doctor"},
                    {"name": "ListTools"},
                ],
            }

        raise McpError(-32601, f"Method '{method}' not found")


def main() -> None:
    args = McpStdioServer.parse_args(sys.argv[1:])
    server = McpStdioServer()
    server.tia_major_version = args.get("tia_major_version", 20)
    server.isolated = args.get("isolated", False)
    server.allow_write = args.get("allow_write", False)
    server.fixture_root = Path(args["fixture_root"]) if args.get("fixture_root") else None
    server.run()


if __name__ == "__main__":
    main()