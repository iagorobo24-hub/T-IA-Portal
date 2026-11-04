"""Servidor MCP mínimo por stdio, para probar el transporte real sin TIA Portal.

Habla el mismo JSON-RPC 2.0 con framing por líneas que los servidores del workspace
(``30-tools/mcp/tia-inspect`` y ``tia-create``), pero sirve el proyecto sintético.
Se usa así:

    tia --transport stdio --server-cmd <python> --server-arg tests/mock_mcp_server.py tree
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cli_anything.tia.utils.tia_backend import MockTiaBackend  # noqa: E402


def _write(payload: dict) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    backend = MockTiaBackend()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        method = message.get("method")
        request_id = message.get("id")
        if request_id is None:  # notificación (notifications/initialized)
            continue
        if method == "initialize":
            _write({"jsonrpc": "2.0", "id": request_id, "result": {
                "protocolVersion": message.get("params", {}).get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "tia-mock", "version": "0.1.0"},
            }})
        elif method == "tools/list":
            _write({"jsonrpc": "2.0", "id": request_id, "result": {"tools": backend.list_tools()}})
        elif method == "tools/call":
            params = message.get("params") or {}
            try:
                result = backend.call_tool(params.get("name", ""), params.get("arguments") or {})
                _write({"jsonrpc": "2.0", "id": request_id, "result": {
                    "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                    "isError": False,
                }})
            except Exception as exc:  # noqa: BLE001 - así responde un servidor MCP real
                _write({"jsonrpc": "2.0", "id": request_id, "result": {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True,
                }})
        else:
            _write({"jsonrpc": "2.0", "id": request_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"}})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
