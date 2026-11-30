"""La CLI no firma y no acepta un anclaje por argumento."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from tia_agentico.application.cli import main
from tia_agentico.infra.anchor import LINUX_ANCHOR, WINDOWS_ANCHOR, trusted_signers_path
from tia_agentico.infra.human_attestation_bridge import IntegrationStatus

_EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "create-fb-motor.json"


def test_anchor_is_fixed_and_ignores_the_environment(monkeypatch) -> None:
    monkeypatch.setenv("TIA_TRUST_ANCHOR", "/tmp/otro-anclaje")
    monkeypatch.setenv("PROGRAMDATA", r"D:\otro")
    assert trusted_signers_path() == LINUX_ANCHOR
    monkeypatch.setattr("tia_agentico.infra.anchor.sys.platform", "win32")
    assert trusted_signers_path() == WINDOWS_ANCHOR


def test_cli_anchor_validate_and_bindings(capsys) -> None:
    assert main(["anchor"]) == 0
    assert capsys.readouterr().out.strip() == str(LINUX_ANCHOR)
    assert main(["validate", str(_EXAMPLE)]) == 0
    assert "create_block" in capsys.readouterr().out
    assert main(["bindings", str(_EXAMPLE)]) == 0
    document = json.loads(capsys.readouterr().out)
    assert document["namespace"] == "tia-portal-agentico-human-approval-v1"
    assert document["expected"]["decision"] == "aceptado"
    assert document["expected"]["physical_plc"] is False
    assert len(document["expected"]["subject_sha256"]) == 64


def test_cli_refuses_to_sign_or_to_take_an_anchor(capsys) -> None:
    assert main(["sign"]) == 2
    assert "no firma" in capsys.readouterr().err
    assert main(["execute", str(_EXAMPLE), "att.json", "--trust-anchor", "/tmp/x"]) == 2
    assert "anclaje" in capsys.readouterr().err.lower()


def test_cli_execute_stops_when_the_optional_engine_is_missing(monkeypatch, capsys) -> None:
    def forbid_process(*_args, **_kwargs):
        raise AssertionError("proceso")

    monkeypatch.setattr(subprocess, "run", forbid_process)

    def missing():
        return IntegrationStatus(False, "human_attestation no está instalado")

    monkeypatch.setattr(
        "tia_agentico.infra.human_attestation_bridge.integration_status",
        missing,
    )
    code = main(["execute", str(_EXAMPLE), "att.json"])
    assert code == 2
    assert "human_attestation" in capsys.readouterr().err


def test_cli_rejects_a_broken_proposal(tmp_path, capsys) -> None:
    broken = tmp_path / "bad.json"
    broken.write_text('{"schema": "no"}', encoding="utf-8")
    assert main(["validate", str(broken)]) == 2
    assert "VALIDATION_FAILED" in capsys.readouterr().err
