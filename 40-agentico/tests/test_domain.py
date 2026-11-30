"""Validación pura de propuestas, sin ficheros ni procesos."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from support import add_tag, compile_software, create_block, download_physical, download_plcsim
from tia_agentico.domain.errors import ProposalValidationError
from tia_agentico.domain.profile import ATTESTATION_PROFILE_ID, ATTESTATION_SCHEMA
from tia_agentico.domain.proposal import canonical_bytes, proposal_from_mapping, proposal_sha256

_DOMAIN = Path(__file__).resolve().parents[1] / "src" / "tia_agentico" / "domain"
_EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "create-fb-motor.json"


def test_profile_id_matches_the_engine_grammar() -> None:
    assert ATTESTATION_PROFILE_ID == "tia-portal-agentico-human-approval"
    assert "/" not in ATTESTATION_PROFILE_ID
    assert ATTESTATION_SCHEMA == "tia-portal-agentico/human-approval/v1"


def test_example_file_is_a_valid_scl_block_proposal() -> None:
    proposal = proposal_from_mapping(json.loads(_EXAMPLE.read_text(encoding="utf-8")))
    assert proposal.block_name == "FB_Motor"
    assert proposal.language == "SCL"
    assert proposal.requires_human_attestation is True
    assert proposal.downloads_physical_plc is False


@pytest.mark.parametrize(
    "builder",
    [create_block, add_tag, compile_software, download_plcsim, download_physical],
)
def test_each_kind_constructs_and_hashes_stably(builder) -> None:
    first = builder()
    second = builder()
    assert first.requires_human_attestation is True
    assert proposal_sha256(first) == proposal_sha256(second)
    assert len(proposal_sha256(first)) == 64
    assert canonical_bytes(first).endswith(b"\n")


def test_hash_changes_when_the_summary_changes() -> None:
    original = create_block()
    changed = create_block(summary="Crear FB_Motor en SCL con otro texto de resumen.")
    assert proposal_sha256(original) != proposal_sha256(changed)


def test_fc_and_instance_db_names_follow_the_standard() -> None:
    create_block(block_type="FC", block_name="FC_ScaleAnalog", proposal_id="prop-fc")
    create_block(block_type="DB", block_name="iDB_M01", proposal_id="prop-idb")
    create_block(block_type="DB", block_name="DB_Params", proposal_id="prop-db")


@pytest.mark.parametrize(
    ("changes", "fragment"),
    [
        ({"language": "LAD"}, "SCL"),
        ({"block_name": "Motor"}, "block_name"),
        ({"block_type": "OB"}, "block_type"),
        ({"software_path": r"C:\TIA\PLC_1"}, "ruta de disco"),
        ({"software_path": "PLC_1/../Secret"}, ".."),
        ({"summary": "corto"}, "summary"),
        ({"nonce": "ABC"}, "nonce"),
    ],
)
def test_create_block_rejects_invalid_fields(changes: dict, fragment: str) -> None:
    data = json.loads(_EXAMPLE.read_text(encoding="utf-8"))
    data.update(changes)
    with pytest.raises(ProposalValidationError, match=fragment):
        proposal_from_mapping(data)


def test_unknown_and_null_fields_are_rejected() -> None:
    data = json.loads(_EXAMPLE.read_text(encoding="utf-8"))
    data["client"] = "no-va"
    with pytest.raises(ProposalValidationError, match="no admitidos"):
        proposal_from_mapping(data)
    data = json.loads(_EXAMPLE.read_text(encoding="utf-8"))
    data["group_path"] = None
    with pytest.raises(ProposalValidationError, match="null"):
        proposal_from_mapping(data)


def test_tag_and_compile_reject_foreign_fields() -> None:
    with pytest.raises(ProposalValidationError, match="no corresponden"):
        add_tag(language="SCL")
    with pytest.raises(ProposalValidationError, match="no corresponden"):
        compile_software(block_name="FB_Motor")


def test_plcsim_requires_virtual_ack_and_ip() -> None:
    with pytest.raises(ProposalValidationError, match="acknowledge_virtual_target"):
        download_plcsim(acknowledge_virtual_target=False)
    with pytest.raises(ProposalValidationError, match="target_ipv4"):
        download_plcsim(target_ipv4="no-es-ip")
    tcpip = download_plcsim(transport="tcpip-local", target_ipv4="10.0.0.8")
    assert tcpip.transport == "tcpip-local"


def test_physical_proposal_describes_the_cpu_and_the_effect() -> None:
    proposal = download_physical()
    assert proposal.downloads_physical_plc is True
    with pytest.raises(ProposalValidationError, match="physical_effect"):
        download_physical(physical_effect="muy corto")
    with pytest.raises(ProposalValidationError, match="no corresponden"):
        download_physical(acknowledge_virtual_target=True)


def test_domain_modules_do_not_perform_io() -> None:
    banned = {"subprocess", "socket", "urllib", "pathlib", "http", "shutil"}
    for path in _DOMAIN.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name.split(".", 1)[0] for alias in node.names]
                assert banned.isdisjoint(names), path.name
            if isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".", 1)[0] not in banned, path.name
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"open", "input"}, path.name
