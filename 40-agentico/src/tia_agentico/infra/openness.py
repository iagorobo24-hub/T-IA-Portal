"""Adaptador real: lanza scripts de 30-tools o se detiene si TIA no está.

No importa Siemens.Engineering. Las llamadas de Openness que ya existen
siguen dentro de los scripts PowerShell y de los servidores MCP.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

from tia_agentico.domain.errors import TiaToolFailed, TiaUnavailable
from tia_agentico.domain.proposal import Proposal, ProposalKind
from tia_agentico.infra.availability import (
    SIMULATION_SCRIPT,
    TAG_SCRIPT,
    OpennessAvailability,
    assess,
    live_snapshot,
)
from tia_agentico.infra.dispatch import ScriptInvocation, plan_invocation
from tia_agentico.infra.portal import ExecutionContext, PortalResult

Runner = Callable[[ScriptInvocation, ExecutionContext], PortalResult]
ALLOWED_SCRIPTS = frozenset({SIMULATION_SCRIPT, TAG_SCRIPT})
DEFAULT_TIMEOUT_SECONDS = 1000


class ScriptedOpennessAdapter:
    """Delega en 30-tools cuando el probe local dice que TIA V20 está cargable."""

    def __init__(
        self,
        context: ExecutionContext,
        *,
        availability: OpennessAvailability | None = None,
        runner: Runner | None = None,
    ) -> None:
        self._context = context
        self._availability = availability
        self._runner = runner

    def execute(self, proposal: Proposal) -> PortalResult:
        if proposal.kind is ProposalKind.DOWNLOAD_PHYSICAL:
            # El plan rechaza el hardware antes de mirar si TIA está instalado,
            # para no dejar la impresión de que con TIA presente sí descargaría.
            return _run_plan(proposal, self._context, self._runner or powershell_runner)
        availability = self._availability
        if availability is None:
            availability = assess(live_snapshot(self._context.workspace_root))
        if not availability.available:
            raise TiaUnavailable(availability.message)
        return _run_plan(proposal, self._context, self._runner or powershell_runner)


def _run_plan(
    proposal: Proposal,
    context: ExecutionContext,
    runner: Runner,
) -> PortalResult:
    invocation = plan_invocation(proposal, context)
    if invocation.script_name not in ALLOWED_SCRIPTS:
        raise TiaUnavailable(f"script no permitido: {invocation.script_name}")
    return runner(invocation, context)


def powershell_runner(
    invocation: ScriptInvocation,
    context: ExecutionContext,
    *,
    powershell: str | None = None,
    run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> PortalResult:
    """Ejecuta un .ps1 de la lista blanca. ``shell`` no se usa."""
    if invocation.script_name not in ALLOWED_SCRIPTS or any(
        separator in invocation.script_name for separator in ("/", "\\")
    ):
        raise TiaUnavailable(f"script no permitido: {invocation.script_name}")
    executable = powershell
    if executable is None:
        import shutil

        executable = shutil.which("pwsh") or shutil.which("powershell")
    if not executable:
        raise TiaUnavailable("no está pwsh ni powershell; no se lanza el script")
    script = (context.workspace_root / "30-tools" / "scripts" / invocation.script_name).resolve()
    scripts_dir = (context.workspace_root / "30-tools" / "scripts").resolve()
    if script.is_symlink() or not script.is_file() or not script.is_relative_to(scripts_dir):
        raise TiaUnavailable(
            f"el script no está dentro de 30-tools/scripts: {invocation.script_name}",
        )
    completed = run(
        [executable, "-NoProfile", "-File", str(script), *invocation.arguments],
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        check=False,
    )
    tail = _tail(completed.stdout, completed.stderr)
    if completed.returncode != 0:
        raise TiaToolFailed(
            f"{invocation.script_name} terminó con código {completed.returncode}. {tail}",
        )
    return PortalResult(
        status="executed",
        detail=f"{invocation.script_name} terminó con código 0. {tail}",
        citation=invocation.citation,
    )


def _tail(stdout: str | None, stderr: str | None) -> str:
    text = "\n".join(part for part in (stdout or "", stderr or "") if part).strip()
    if len(text) > 500:
        text = text[-500:]
    return text or "sin salida"


def workspace_from(start: Path | None = None) -> Path:
    """Busca la raíz que contiene los scripts. No consulta variables de entorno."""
    origin = (start or Path.cwd()).resolve()
    if origin.is_file():
        origin = origin.parent
    marker = Path("30-tools") / "scripts" / SIMULATION_SCRIPT
    for candidate in (origin, *origin.parents):
        if (candidate / marker).is_file():
            return candidate
    raise TiaUnavailable(
        "no se encuentra 30-tools/scripts/"
        + SIMULATION_SCRIPT
        + ". El adaptador no inventa otra instalación de Openness.",
    )
