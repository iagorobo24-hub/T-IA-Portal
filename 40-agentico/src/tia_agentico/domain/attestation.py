"""Reglas de aceptación. Comparan un veredicto ya producido; no verifican firmas."""

from __future__ import annotations

from dataclasses import dataclass

from tia_agentico.domain.errors import AttestationRejected
from tia_agentico.domain.profile import (
    ATTESTATION_KIND,
    ATTESTATION_SCHEMA,
    PHYSICAL_PLC_FIELD,
)
from tia_agentico.domain.proposal import Proposal, proposal_sha256


@dataclass(frozen=True)
class AttestationVerdict:
    """Resultado que un verificador entrega a la aplicación. No es una firma."""

    decision: str
    subject_id: str
    subject_sha256: str
    nonce: str
    physical_plc: bool
    principal: str


def expected_bindings(proposal: Proposal) -> dict[str, object]:
    """Valores que la firma tiene que repetir. ``decision`` solo vale si es aceptado."""
    return {
        "schema": ATTESTATION_SCHEMA,
        "kind": ATTESTATION_KIND,
        "subject_id": proposal.proposal_id,
        "subject_sha256": proposal_sha256(proposal),
        "decision": "aceptado",
        "nonce": proposal.nonce,
        PHYSICAL_PLC_FIELD: proposal.downloads_physical_plc,
    }


def assert_matches(proposal: Proposal, verdict: AttestationVerdict) -> None:
    """Fail-closed: sin estos igualdades la propuesta no puede ejecutarse."""
    if not isinstance(verdict, AttestationVerdict):
        raise AttestationRejected("el verificador no entregó un veredicto de atestación")
    expected = expected_bindings(proposal)
    if verdict.decision != "aceptado":
        raise AttestationRejected("sin una decisión aceptado no se ejecuta")
    if verdict.subject_id != expected["subject_id"]:
        raise AttestationRejected("la atestación no corresponde a subject_id")
    if verdict.subject_sha256 != expected["subject_sha256"]:
        raise AttestationRejected("la atestación no corresponde a subject_sha256")
    if verdict.nonce != expected["nonce"]:
        raise AttestationRejected("la atestación no corresponde a nonce")
    physical = expected[PHYSICAL_PLC_FIELD]
    if not isinstance(verdict.physical_plc, bool) or verdict.physical_plc is not physical:
        raise AttestationRejected("la atestación no corresponde a physical_plc")
    if not isinstance(verdict.principal, str) or not verdict.principal:
        raise AttestationRejected("la atestación no identifica un principal")
