# Portfolio demo: inspection and preview without Siemens

This example starts only the Python CLI's synthetic backend. It does not open TIA Portal, load an .ap20 file, create native PLC blocks, perform a download, or make changes to an installation. The script uses a temporary state directory and never accepts a path to a real project.

Install the CLI in an isolated virtual environment from the repository root:

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .\30-tools\cli\agent-harness
.\.venv\Scripts\python.exe .\50-examples\portfolio-mock\demo.py
~~~

On Linux/macOS, substitute .venv/bin/python.

The script:
1. Inspects the mock project tree and its blocks through the CLI.
2. Inspects synthetic capability coverage.
3. Creates a temporary JSON operation plan for a fictitious tag.
4. Requests a preview without --apply. Exit 3 is the expected gate, not a PLC write.
5. Independently re-reads the mock tag inventory; it must equal the initial inventory.

Expected: scope MOCK_ONLY_NO_TIA_NO_PLC, preview_applied false, tags_unchanged true, native_executed false and industrial_acceptance false. The capability count is synthetic, not a real tool roster. This example does not validate any safety-rated function or electrical equipment.

Read [security](../../SECURITY.md) and [the agent contract](../../AGENTS.md) before considering any native workflow, which requires separate engineering authorization and acceptance.
