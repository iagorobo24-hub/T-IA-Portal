"""Sin un aceptado que case con la propuesta, el portal no se llama."""

from __future__ import annotations

import inspect

import pytest

from support import create_block, download_physical, download_plcsim
from tia_agentico.application.execute import execute_proposal
from tia_agentico.domain.attestation import AttestationVerdict, expected_bindings
from tia_agentico.domain.errors import AttestationRejected, AttestationRequired
from tia_agentico.infra.portal import FakePortal


class RecordingVerifier:
    def __init__(self, verdict: AttestationVerdict | None = None, error: Exception | None = None):
        self.verdict = verdict
        self.error = error
        self.calls: list[dict[str, object]] = []

    def verify(self, payload_path, *, expected, signature=None, now=None):
        self.calls.append({"expected": dict(expected), "path": payload_path})
        if self.error is not None:
            raise self.error
        return self.verdict


def _accepted(proposal, **changes: object) -> AttestationVerdict:
    expected = expected_bindings(proposal)
    values: dict[str, object] = {
        "decision": expected["decision"],
        "subject_id": expected["subject_id"],
        "subject_sha256": expected["subject_sha256"],
        "nonce": expected["nonce"],
        "physical_plc": expected["physical_plc"],
        "principal": "reviewer",
    }
    values.update(changes)
    return AttestationVerdict(**values)  # type: ignore[arg-type]


def test_execute_signature_has_no_bypass() -> None:
    names = set(inspect.signature(execute_proposal).parameters)
    assert "skip_attestation" not in names
    assert "trust_anchor" not in names
    assert "sign" not in names


def test_missing_payload_does_not_call_the_verifier_or_the_portal(tmp_path) -> None:
    portal = FakePortal()
    verifier = RecordingVerifier(error=AssertionError("no debía verificarse"))
    with pytest.raises(AttestationRequired):
        execute_proposal(
            create_block(),
            attestation_payload=tmp_path / "ausente.json",
            portal=portal,
            verifier=verifier,
        )
    assert verifier.calls == []
    assert portal.executed == []


def test_symlink_payload_is_rejected(tmp_path) -> None:
    target = tmp_path / "real.json"
    target.write_text("{}", encoding="utf-8")
    link = tmp_path / "link.json"
    link.symlink_to(target)
    portal = FakePortal()
    verifier = RecordingVerifier(error=AssertionError("no debía verificarse"))
    with pytest.raises(AttestationRequired):
        execute_proposal(create_block(), attestation_payload=link, portal=portal, verifier=verifier)
    assert portal.executed == []


@pytest.mark.parametrize(
    "changes",
    [
        {"decision": "rechazado"},
        {"subject_id": "otra-propuesta"},
        {"subject_sha256": "0" * 64},
        {"nonce": "cd" * 32},
        {"physical_plc": True},
    ],
)
def test_mismatch_does_not_execute(tmp_path, changes: dict) -> None:
    proposal = create_block()
    payload = tmp_path / "attestation.json"
    payload.write_text("{}", encoding="utf-8")
    portal = FakePortal()
    verifier = RecordingVerifier(_accepted(proposal, **changes))
    with pytest.raises(AttestationRejected):
        execute_proposal(proposal, attestation_payload=payload, portal=portal, verifier=verifier)
    assert portal.executed == []
    assert verifier.calls[0]["expected"]["decision"] == "aceptado"


def test_physical_signature_cannot_authorize_an_engineering_action(tmp_path) -> None:
    proposal = download_plcsim()
    payload = tmp_path / "attestation.json"
    payload.write_text("{}", encoding="utf-8")
    portal = FakePortal()
    verifier = RecordingVerifier(_accepted(proposal, physical_plc=True))
    with pytest.raises(AttestationRejected, match="physical_plc"):
        execute_proposal(proposal, attestation_payload=payload, portal=portal, verifier=verifier)
    assert portal.executed == []


def test_engineering_signature_cannot_authorize_a_physical_download(tmp_path) -> None:
    proposal = download_physical()
    payload = tmp_path / "attestation.json"
    payload.write_text("{}", encoding="utf-8")
    portal = FakePortal()
    verifier = RecordingVerifier(_accepted(proposal, physical_plc=False))
    with pytest.raises(AttestationRejected, match="physical_plc"):
        execute_proposal(proposal, attestation_payload=payload, portal=portal, verifier=verifier)
    assert portal.executed == []


def test_accepted_proposal_reaches_the_portal_once(tmp_path) -> None:
    proposal = create_block()
    payload = tmp_path / "attestation.json"
    payload.write_text("{}", encoding="utf-8")
    order: list[str] = []

    class OrderedVerifier(RecordingVerifier):
        def verify(self, payload_path, *, expected, signature=None, now=None):
            order.append("verify")
            return super().verify(payload_path, expected=expected, signature=signature, now=now)

    class OrderedPortal(FakePortal):
        def execute(self, proposal):
            order.append("execute")
            return super().execute(proposal)

    portal = OrderedPortal()
    result = execute_proposal(
        proposal,
        attestation_payload=payload,
        portal=portal,
        verifier=OrderedVerifier(_accepted(proposal)),
    )
    assert order == ["verify", "execute"]
    assert portal.executed == [proposal]
    assert result.status == "executed"


def test_accepted_physical_proposal_is_offered_to_the_portal(tmp_path) -> None:
    """La aplicación abre el portal solo con physical_plc verdadero.

    El adaptador real, en otro test, rechaza esa descarga. Aquí el doble
    registra que el gate de la firma sí se cumplió.
    """
    proposal = download_physical()
    payload = tmp_path / "attestation.json"
    payload.write_text("{}", encoding="utf-8")
    portal = FakePortal()
    execute_proposal(
        proposal,
        attestation_payload=payload,
        portal=portal,
        verifier=RecordingVerifier(_accepted(proposal)),
    )
    assert portal.executed == [proposal]
    assert verifier_expected_physical(proposal) is True


def verifier_expected_physical(proposal) -> bool:
    return bool(expected_bindings(proposal)["physical_plc"])
