"""Traducción de una propuesta a argv de un script que ya existe.

No inventa métodos de Siemens.Engineering. Si 30-tools no tiene una entrada
para la operación, la planificación se detiene.
"""

from __future__ import annotations

from dataclasses import dataclass

from tia_agentico.domain.errors import CapabilityBlocked, PhysicalDownloadRefused
from tia_agentico.domain.proposal import Proposal, ProposalKind
from tia_agentico.infra.availability import SIMULATION_SCRIPT, TAG_SCRIPT
from tia_agentico.infra.portal import ExecutionContext

# Valor por defecto del param() de Invoke-TiaSimulationAcceptance.ps1.
# Es el adaptador virtual, no una NIC física.
TCPIP_VIRTUAL_INTERFACE = "Siemens PLCSIM Virtual Ethernet Adapter"
SOFTBUS_INTERFACE = "PLCSIM"

_PHYSICAL_REFUSAL = (
    "Este adaptador no descarga a un PLC físico. "
    "Invoke-TiaSimulationAcceptance.ps1 solo sigue si la ruta PG/PC es la CPU simulada "
    "(PLCSIM en softbus, o el adaptador virtual en TCP/IP). "
    "AGENTS.md sección 3.1 exige confirmación explícita en el momento para hardware real, "
    "y una firma no se convierte aquí en esa descarga."
)


@dataclass(frozen=True)
class ScriptInvocation:
    script_name: str
    arguments: tuple[str, ...]
    citation: str


def plan_invocation(proposal: Proposal, context: ExecutionContext) -> ScriptInvocation:
    if proposal.kind is ProposalKind.DOWNLOAD_PHYSICAL:
        raise PhysicalDownloadRefused(_PHYSICAL_REFUSAL)
    if proposal.kind is ProposalKind.CREATE_BLOCK:
        raise CapabilityBlocked(
            "No hay un flujo probado para crear un bloque nuevo. "
            "AGENTS.md sección 3.3: el runner actual solo reemplaza bloques existentes, "
            "e Invoke-TiaSclProposalApply.ps1 solo acepta un proposal.json de "
            "New-TiaSclProposal.ps1. Este adaptador no llama a una API de creación.",
        )
    if proposal.kind is ProposalKind.COMPILE:
        raise CapabilityBlocked(
            "No hay un comando autónomo de compilación. CompileSoftware se usa dentro de "
            "Invoke-TiaSclProposalApply.ps1, Invoke-TiaTagProposalApply.ps1 e "
            "Invoke-TiaProjectFromSpec.ps1. Este adaptador no abre sesión MCP ni "
            "rellena los argumentos de CompileSoftware.",
        )
    if proposal.kind is ProposalKind.ADD_TAG:
        return _tag_invocation(context)
    if proposal.kind is ProposalKind.DOWNLOAD_PLCSIM:
        return _plcsim_invocation(proposal, context)
    raise CapabilityBlocked(f"tipo de propuesta sin plan: {proposal.kind.value}")


def _tag_invocation(context: ExecutionContext) -> ScriptInvocation:
    missing_context = (
        context.tag_proposal_path is None
        or context.project_file is None
        or context.fixture_root is None
    )
    if missing_context:
        raise CapabilityBlocked(
            "Añadir un tag se delega en Invoke-TiaTagProposalApply.ps1, que exige "
            "-ProposalPath, -ProjectFile y -FixtureRoot. El JSON tiene que ser el "
            "PROPOSED de ese runner (schemaVersion 1, checks.exactTable, checks.exactTag). "
            "Este paquete no sintetiza ese fichero.",
        )
    return ScriptInvocation(
        script_name=TAG_SCRIPT,
        arguments=(
            "-ProposalPath",
            str(context.tag_proposal_path),
            "-ProjectFile",
            str(context.project_file),
            "-FixtureRoot",
            str(context.fixture_root),
            "-Profile",
            "write",
            "-Apply",
            "-AcknowledgeWriteProfile",
        ),
        citation="30-tools/scripts/Invoke-TiaTagProposalApply.ps1 param() y ayuda -Apply",
    )


def _plcsim_invocation(proposal: Proposal, context: ExecutionContext) -> ScriptInvocation:
    missing = []
    if context.project_file is None:
        missing.append("ProjectFile")
    if context.evidence_path is None:
        missing.append("SimulationTargetEvidencePath")
    if context.output_path is None:
        missing.append("OutputPath")
    if missing:
        raise CapabilityBlocked(
            "La descarga a PLCSIM se delega en Invoke-TiaSimulationAcceptance.ps1. "
            "Faltan "
            + ", ".join(missing)
            + ". El script, con -Run, también exige DevicePath, TargetIpAddress, "
            "-AcknowledgeVirtualTarget y -StartVirtualPlc.",
        )
    arguments = [
        "-WorkspaceRoot",
        str(context.workspace_root),
        "-ProjectFile",
        str(context.project_file),
        "-ProjectName",
        proposal.project_name,
        "-DevicePath",
        str(proposal.device_path),
        "-SoftwarePath",
        proposal.software_path,
        "-TargetIpAddress",
        str(proposal.target_ipv4),
        "-PlcSimTransport",
        str(proposal.transport),
        "-SimulationTargetEvidencePath",
        str(context.evidence_path),
        "-OutputPath",
        str(context.output_path),
        "-Run",
        "-AcknowledgeVirtualTarget",
        "-StartVirtualPlc",
    ]
    if proposal.transport == "softbus":
        arguments.extend(["-VirtualInterfacePattern", SOFTBUS_INTERFACE])
    else:
        arguments.extend(
            [
                "-VirtualInterfacePattern",
                SOFTBUS_INTERFACE,
                "-PlcSimInterface",
                TCPIP_VIRTUAL_INTERFACE,
            ],
        )
    return ScriptInvocation(
        script_name=SIMULATION_SCRIPT,
        arguments=tuple(arguments),
        citation=(
            "30-tools/scripts/Invoke-TiaSimulationAcceptance.ps1 param() "
            "y el bloqueo si faltan ProjectFile, DevicePath, TargetIpAddress o -StartVirtualPlc"
        ),
    )
