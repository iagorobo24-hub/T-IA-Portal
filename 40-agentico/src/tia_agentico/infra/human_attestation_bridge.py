"""Puente opcional a ``human_attestation``.

El import ocurre dentro de las funciones. Sin el paquete, el resto de
``tia_agentico`` sigue importándose. No hay dependencia git al repo privado
y este módulo no firma.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from tia_agentico.domain.attestation import AttestationVerdict
from tia_agentico.domain.errors import (
    AttestationIntegrationUnavailable,
    AttestationRejected,
)
from tia_agentico.domain.profile import (
    ATTESTATION_KIND,
    ATTESTATION_NAMESPACE,
    ATTESTATION_PROFILE_ID,
    ATTESTATION_SCHEMA,
    PHYSICAL_PLC_FIELD,
)

_INSTALL_HINT = (
    "human_attestation no está instalado. No se declara una dependencia git a "
    "iagorobo24-hub/AutoCAD-Agentico porque ese repo es privado y T-IA-Portal es público. "
    "La vía prevista es extraer el módulo del commit 2d53b75 a un paquete propio "
    "e instalarlo aparte. Ver 40-agentico/docs/ADR-020-capas-y-human-attestation.md."
)


@dataclass(frozen=True)
class IntegrationStatus:
    available: bool
    reason: str


def integration_status() -> IntegrationStatus:
    try:
        import human_attestation.domain.profile as profile
        import human_attestation.infra.verify as verify
    except ImportError:
        return IntegrationStatus(False, _INSTALL_HINT)
    needed = ("AttestationProfile", "ExtraField", "FieldType", "KindSpec")
    missing = [name for name in needed if not hasattr(profile, name)]
    if missing or not hasattr(verify, "verify_attestation"):
        return IntegrationStatus(
            False,
            "human_attestation importado no expone el contrato leído en el commit 2d53b75: "
            + ", ".join(missing or ["verify_attestation"]),
        )
    return IntegrationStatus(True, "human_attestation importable")


def build_profile() -> Any:
    """Construye el ``AttestationProfile`` real con la identidad de este producto."""
    status = integration_status()
    if not status.available:
        raise AttestationIntegrationUnavailable(status.reason)
    import human_attestation.domain.profile as profile

    return profile.AttestationProfile(
        profile_id=ATTESTATION_PROFILE_ID,
        schema=ATTESTATION_SCHEMA,
        namespace=ATTESTATION_NAMESPACE,
        kinds=(
            profile.KindSpec(
                ATTESTATION_KIND,
                nonce=True,
                fields=(profile.ExtraField(PHYSICAL_PLC_FIELD, profile.FieldType.BOOLEAN),),
            ),
        ),
    )


class HumanAttestationVerifier:
    """Verifica con el motor real. El anclaje sale de ``trusted_signers_path``."""

    def verify(
        self,
        payload_path: Path,
        *,
        expected: Mapping[str, object],
        signature: Path | None = None,
        now: datetime | None = None,
    ) -> AttestationVerdict:
        status = integration_status()
        if not status.available:
            raise AttestationIntegrationUnavailable(status.reason)
        import human_attestation.domain.errors as errors
        import human_attestation.infra.verify as verify

        from tia_agentico.infra.anchor import repository_root, trusted_signers_path

        try:
            result = verify.verify_attestation(
                payload_path,
                profile=build_profile(),
                trust_anchor=trusted_signers_path(),
                repository_root=repository_root(),
                expected=dict(expected),
                signature=signature,
                now=now,
                freshness=True,
            )
        except errors.AttestationError as exc:
            raise AttestationRejected(str(exc)) from exc
        payload = result["payload"]
        physical = payload[PHYSICAL_PLC_FIELD]
        if type(physical) is not bool:
            raise AttestationRejected("physical_plc de la atestación no es booleano")
        return AttestationVerdict(
            decision=str(payload["decision"]),
            subject_id=str(payload["subject_id"]),
            subject_sha256=str(payload["subject_sha256"]),
            nonce=str(payload["nonce"]),
            physical_plc=physical,
            principal=str(result["principal"]),
        )
