"""Dominio de propuestas TIA. Solo biblioteca estándar, sin I/O."""

from tia_agentico.domain.attestation import (
    AttestationVerdict,
    assert_matches,
    expected_bindings,
)
from tia_agentico.domain.errors import (
    AttestationIntegrationUnavailable,
    AttestationRejected,
    AttestationRequired,
    CapabilityBlocked,
    PhysicalDownloadRefused,
    ProposalValidationError,
    TiaAgenticoError,
    TiaToolFailed,
    TiaUnavailable,
)
from tia_agentico.domain.profile import (
    ATTESTATION_KIND,
    ATTESTATION_NAMESPACE,
    ATTESTATION_PROFILE_ID,
    ATTESTATION_SCHEMA,
    PHYSICAL_PLC_FIELD,
)
from tia_agentico.domain.proposal import (
    PROPOSAL_SCHEMA,
    Proposal,
    ProposalKind,
    canonical_bytes,
    proposal_from_mapping,
    proposal_sha256,
)

__all__ = [
    "ATTESTATION_KIND",
    "ATTESTATION_NAMESPACE",
    "ATTESTATION_PROFILE_ID",
    "ATTESTATION_SCHEMA",
    "PHYSICAL_PLC_FIELD",
    "PROPOSAL_SCHEMA",
    "AttestationIntegrationUnavailable",
    "AttestationRejected",
    "AttestationRequired",
    "AttestationVerdict",
    "CapabilityBlocked",
    "PhysicalDownloadRefused",
    "Proposal",
    "ProposalKind",
    "ProposalValidationError",
    "TiaAgenticoError",
    "TiaToolFailed",
    "TiaUnavailable",
    "assert_matches",
    "canonical_bytes",
    "expected_bindings",
    "proposal_from_mapping",
    "proposal_sha256",
]
