"""Reproducible, read-only portfolio demonstration of the TIA CLI mock.

No Siemens process, project file, MCP server, CPU, download, or write-to-project.
Only a temporary mock state directory and a temporary JSON proposal are used.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def run_demo() -> dict:
    with tempfile.TemporaryDirectory(prefix="tia-portfolio-mock-") as directory:
        work = Path(directory)
        env = os.environ.copy()
        for key in list(env):
            if key.upper().startswith("TIA_CLI_") or key.upper() == "TIA_TEST_NATIVE":
                env.pop(key)
        env["TIA_CLI_HOME"] = str(work / "mock-state")
        env["PYTHONIOENCODING"] = "utf-8"

        def run(*args: str, expected: int = 0) -> dict:
            process = subprocess.run(
                [sys.executable, "-m", "cli_anything.tia.tia_cli", "--transport", "mock", "--json", *args],
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
                check=False,
            )
            if process.returncode != expected:
                raise RuntimeError(f"Synthetic command {args[0]} returned {process.returncode}, expected {expected}")
            payload = json.loads(process.stdout)
            if payload.get("meta", {}).get("transport") != "mock":
                raise RuntimeError("Unexpected transport; demo halted.")
            return payload

        tree = run("tree")
        blocks = run("block", "list")
        tags_before = run("tag", "list")
        capabilities = run("capabilities", "--check")
        for payload in (tree, blocks, tags_before, capabilities):
            if payload.get("ok") is not True:
                raise RuntimeError("Synthetic inspection failed.")
        # Generic operation plan already supported by the CLI. This is a
        # preview, not a PLC write. The expected gate exit is 3, not success.
        proposal = work / "proposal.json"
        proposal.write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "operations": [
                        {
                            "id": "portfolio-preview",
                            "tool": "CreateTag",
                            "level": "write",
                            "args": {
                                "softwarePath": "{softwarePath}",
                                "name": "PortfolioPreviewOnly",
                                "dataType": "Bool",
                            },
                        }
                    ],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        preview = run("apply", str(proposal), expected=3)
        if preview.get("data", {}).get("applied") is not False:
            raise RuntimeError("Expected an unapplied preview.")
        tags_after = run("tag", "list")
        before = tags_before["data"]["result"]["tags"]
        after = tags_after["data"]["result"]["tags"]
        if before != after or any(t.get("name") == "PortfolioPreviewOnly" for t in after):
            raise RuntimeError("Preview unexpectedly changed synthetic tags.")

        return {
            "scope": "MOCK_ONLY_NO_TIA_NO_PLC",
            "project": tree["data"]["project"],
            "block_count": len(blocks["data"]["result"]["blocks"]),
            "declared_mock_verbs": capabilities["data"]["declared"],
            "available_mock_verbs": capabilities["data"]["available"],
            "preview_expected_exit": 3,
            "preview_applied": False,
            "tag_count_before": len(before),
            "tag_count_after": len(after),
            "tags_unchanged": before == after,
            "native_executed": False,
            "industrial_acceptance": False,
        }


if __name__ == "__main__":
    print(json.dumps(run_demo(), ensure_ascii=False, indent=2))
