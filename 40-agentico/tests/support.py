"""Constructores de propuestas válidas para los tests."""

from __future__ import annotations

from tia_agentico.domain.proposal import PROPOSAL_SCHEMA, Proposal, proposal_from_mapping

NONCE = "ab" * 32


def create_block(**changes: object) -> Proposal:
    data: dict[str, object] = {
        "schema": PROPOSAL_SCHEMA,
        "proposal_id": "prop-create-fb-motor-001",
        "kind": "create_block",
        "nonce": NONCE,
        "project_name": "DemoLine",
        "software_path": "PLC_1",
        "summary": "Crear el bloque FB_Motor en SCL, sin descargar a ningún PLC.",
        "block_type": "FB",
        "block_name": "FB_Motor",
        "language": "SCL",
        "group_path": "Motors",
    }
    data.update(changes)
    return proposal_from_mapping(data)


def add_tag(**changes: object) -> Proposal:
    data: dict[str, object] = {
        "schema": PROPOSAL_SCHEMA,
        "proposal_id": "prop-add-tag-001",
        "kind": "add_tag",
        "nonce": NONCE,
        "project_name": "DemoLine",
        "software_path": "PLC_1",
        "summary": "Añadir la entrada digital DI_M01_Running a la tabla de PLC_1.",
        "tag_name": "DI_M01_Running",
        "data_type": "Bool",
        "logical_address": "I0.0",
    }
    data.update(changes)
    return proposal_from_mapping(data)


def compile_software(**changes: object) -> Proposal:
    data: dict[str, object] = {
        "schema": PROPOSAL_SCHEMA,
        "proposal_id": "prop-compile-001",
        "kind": "compile",
        "nonce": NONCE,
        "project_name": "DemoLine",
        "software_path": "PLC_1",
        "summary": "Compilar el software de PLC_1 y exigir cero errores.",
    }
    data.update(changes)
    return proposal_from_mapping(data)


def download_plcsim(**changes: object) -> Proposal:
    data: dict[str, object] = {
        "schema": PROPOSAL_SCHEMA,
        "proposal_id": "prop-plcsim-001",
        "kind": "download_plcsim",
        "nonce": NONCE,
        "project_name": "DemoLine",
        "software_path": "PLC_1",
        "summary": "Descargar DemoLine a una CPU simulada en PLCSIM, no a hardware.",
        "device_path": "PLC_1",
        "transport": "softbus",
        "target_ipv4": "192.168.0.1",
        "acknowledge_virtual_target": True,
    }
    data.update(changes)
    return proposal_from_mapping(data)


def download_physical(**changes: object) -> Proposal:
    data: dict[str, object] = {
        "schema": PROPOSAL_SCHEMA,
        "proposal_id": "prop-physical-001",
        "kind": "download_physical",
        "nonce": NONCE,
        "project_name": "DemoLine",
        "software_path": "PLC_1",
        "summary": "Propuesta de descarga al PLC físico de la línea de demostración.",
        "physical_cpu": "S7-1500 rack 0",
        "physical_effect": "Si la máquina está en marcha, una descarga puede mover actuadores.",
    }
    data.update(changes)
    return proposal_from_mapping(data)
