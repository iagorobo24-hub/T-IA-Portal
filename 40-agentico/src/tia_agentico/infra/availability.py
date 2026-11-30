"""Disponibilidad de TIA Portal V20 / Openness. No arranca TIA ni PowerShell."""

from __future__ import annotations

import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

# Ruta que ya usa el probe de solo lectura. No es una API nueva.
# 30-tools/scripts/Invoke-TiaDirectOpennessProbe.ps1
# 30-tools/openness/TiaClaude.DirectOpennessProbe.csproj (TiaPortalLocation)
ENGINEERING_DLL = Path(
    r"C:\Program Files\Siemens\Automation\Portal V20\PublicAPI\V20\Siemens.Engineering.dll",
)
SIMULATION_SCRIPT = "Invoke-TiaSimulationAcceptance.ps1"
TAG_SCRIPT = "Invoke-TiaTagProposalApply.ps1"


@dataclass(frozen=True)
class HostSnapshot:
    platform: str
    engineering_dll_present: bool
    powershell_present: bool
    simulation_script_present: bool
    tag_script_present: bool


@dataclass(frozen=True)
class OpennessAvailability:
    available: bool
    reasons: tuple[str, ...]

    @property
    def message(self) -> str:
        if self.available:
            return "TIA Portal V20 y los scripts de 30-tools están presentes en esta máquina."
        detail = "; ".join(self.reasons)
        return (
            "TIA Portal / Openness no está disponible en esta máquina. "
            f"No se ha lanzado ningún proceso contra TIA. Motivos: {detail}."
        )


def assess(snapshot: HostSnapshot) -> OpennessAvailability:
    reasons: list[str] = []
    if snapshot.platform != "win32":
        reasons.append(
            f"el sistema es {snapshot.platform}, y Siemens.Engineering es una API de Windows",
        )
    if not snapshot.engineering_dll_present:
        reasons.append(
            "falta Siemens.Engineering.dll en "
            + str(ENGINEERING_DLL)
            + " (ruta de Invoke-TiaDirectOpennessProbe.ps1)",
        )
    if not snapshot.powershell_present:
        reasons.append("falta pwsh o powershell para lanzar los scripts de 30-tools")
    if not snapshot.simulation_script_present:
        reasons.append(f"falta 30-tools/scripts/{SIMULATION_SCRIPT}")
    if not snapshot.tag_script_present:
        reasons.append(f"falta 30-tools/scripts/{TAG_SCRIPT}")
    return OpennessAvailability(available=not reasons, reasons=tuple(reasons))


def live_snapshot(workspace_root: Path) -> HostSnapshot:
    scripts = workspace_root / "30-tools" / "scripts"
    return HostSnapshot(
        platform=sys.platform,
        engineering_dll_present=ENGINEERING_DLL.is_file(),
        powershell_present=bool(shutil.which("pwsh") or shutil.which("powershell")),
        simulation_script_present=(scripts / SIMULATION_SCRIPT).is_file(),
        tag_script_present=(scripts / TAG_SCRIPT).is_file(),
    )
