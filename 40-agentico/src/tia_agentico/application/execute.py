"""Validar, atestiguar y ejecutar. El agente no firma."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Protocol

from tia_agentico.domain.attestation import AttestationVerdict, assert_matches, expected_bindings
from tia_agentico.domain.errors import AttestationRequired
from tia_agentico.domain.proposal import Proposal
from tia_agentico.infra.portal import PortalPort, PortalResult


class AttestationPort(Protocol):
    """Puerto mínimo. Quien lo implemente verifica; no añade un método de firma."""

    def verify(
        self,
        payload_path: Path,
        *,
        expected: dict[str, object],
        signature: Path | None = None,
        now: datetime | None = None,
    ) -> AttestationVerdict:
        """Devuelve el veredicto o lanza si la firma no se acepta."""


def execute_proposal(
    proposal: Proposal,
    *,
    attestation_payload: Path,
    portal: PortalPort,
    verifier: AttestationPort,
    signature: Path | None = None,
    now: datetime | None = None,
) -> PortalResult:
    """Valida el fichero, exige ``aceptado`` y solo entonces llama al portal.

    No hay parámetro para omitir la atestación. Una descarga a PLC físico
    exige además ``physical_plc=true`` en esa misma firma.
    """
    payload = Path(attestation_payload)
    if payload.is_symlink() or not payload.is_file():
        raise AttestationRequired("falta el payload de la atestación")
    if signature is not None:
        signature_path = Path(signature)
        if signature_path.is_symlink() or not signature_path.is_file():
            raise AttestationRequired("falta el archivo de firma de la atestación")
    verdict = verifier.verify(
        payload,
        expected=expected_bindings(proposal),
        signature=signature,
        now=now,
    )
    assert_matches(proposal, verdict)
    return portal.execute(proposal)
