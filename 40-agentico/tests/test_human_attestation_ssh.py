"""Firma real con ssh-keygen si human_attestation del commit 2d53b75 está importable.

El paquete público no copia ese módulo. Este test se omite cuando no está
instalado en el intérprete.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

human_attestation = pytest.importorskip("human_attestation")

from support import create_block  # noqa: E402
from tia_agentico.application.execute import execute_proposal  # noqa: E402
from tia_agentico.domain.attestation import expected_bindings  # noqa: E402
from tia_agentico.domain.errors import AttestationRejected  # noqa: E402
from tia_agentico.domain.profile import ATTESTATION_NAMESPACE  # noqa: E402
from tia_agentico.infra.human_attestation_bridge import (  # noqa: E402
    HumanAttestationVerifier,
    build_profile,
)
from tia_agentico.infra.portal import FakePortal  # noqa: E402

_SSH_KEYGEN = "/usr/bin/ssh-keygen"


@pytest.fixture(scope="module")
def ssh_keygen() -> str:
    if not Path(_SSH_KEYGEN).is_file():
        pytest.skip(f"no está {_SSH_KEYGEN}, que es el binario que fija human_attestation")
    probe = subprocess.run(
        [_SSH_KEYGEN, "-Y", "verify"],
        check=False,
        capture_output=True,
        text=True,
    )
    if "missing namespace" not in (probe.stderr + probe.stdout):
        pytest.skip(f"{_SSH_KEYGEN} no admite -Y verify")
    return _SSH_KEYGEN


def _sign(ssh_keygen: str, key: Path, payload: Path, signature: Path) -> None:
    subprocess.run(
        [
            ssh_keygen,
            "-Y",
            "sign",
            "-f",
            str(key),
            "-n",
            ATTESTATION_NAMESPACE,
            "-s",
            str(signature),
            str(payload),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def test_ssh_signature_authorizes_the_fake_portal_and_a_tamper_does_not(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ssh_keygen: str,
) -> None:
    key_dir = Path("/tmp/tia-agentico-attestation-keys")
    if key_dir.exists():
        shutil.rmtree(key_dir)
    key_dir.mkdir(mode=0o700)
    key = key_dir / "reviewer"
    subprocess.run(
        [ssh_keygen, "-t", "ed25519", "-q", "-N", "", "-f", str(key)],
        check=True,
    )
    public = subprocess.run(
        [ssh_keygen, "-y", "-f", str(key)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    anchor = key_dir / "trusted_signers"
    anchor.write_text(
        f'reviewer namespaces="{ATTESTATION_NAMESPACE}" {public}\n',
        encoding="utf-8",
    )
    os.chmod(anchor, 0o600)
    monkeypatch.setattr(
        "tia_agentico.infra.anchor.trusted_signers_path",
        lambda: anchor,
    )

    proposal = create_block()
    expected = expected_bindings(proposal)
    issued_at = datetime.now(timezone.utc).isoformat()
    payload_obj = {
        "schema": expected["schema"],
        "kind": expected["kind"],
        "subject_id": expected["subject_id"],
        "subject_sha256": expected["subject_sha256"],
        "decision": "aceptado",
        "reviewer": "Revisor de prueba",
        "principal": "reviewer",
        "observations": "firma de prueba del paquete publico",
        "issued_at": issued_at,
        "review_generation": 0,
        "nonce": expected["nonce"],
        "physical_plc": False,
    }
    profile = build_profile()
    raw = human_attestation.domain.payload.payload_bytes(payload_obj, profile)
    payload = tmp_path / "attestation.json"
    payload.write_bytes(raw)
    signature = tmp_path / "attestation.json.sig"
    _sign(ssh_keygen, key, payload, signature)

    portal = FakePortal()
    result = execute_proposal(
        proposal,
        attestation_payload=payload,
        portal=portal,
        verifier=HumanAttestationVerifier(),
        signature=signature,
    )
    assert result.status == "executed"
    assert portal.executed == [proposal]

    tampered = tmp_path / "tampered.json"
    body = bytearray(raw)
    body[-3] = body[-3] ^ 0x01
    tampered.write_bytes(body)
    tampered_sig = tmp_path / "tampered.json.sig"
    _sign(ssh_keygen, key, tampered, tampered_sig)
    portal_again = FakePortal()
    with pytest.raises(AttestationRejected):
        execute_proposal(
            proposal,
            attestation_payload=tampered,
            portal=portal_again,
            verifier=HumanAttestationVerifier(),
            signature=tampered_sig,
        )
    assert portal_again.executed == []
    json.loads(raw.decode("utf-8"))
