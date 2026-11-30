"""Propuestas tipadas. Validación pura: no lee proyectos ni llama a TIA."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Any

from tia_agentico.domain.errors import ProposalValidationError

PROPOSAL_SCHEMA = "tia-portal-agentico/proposal/v1"

_PROPOSAL_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
_NONCE = re.compile(r"^[a-f0-9]{64}$")
_PROJECT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._()-]{0,127}$")
_BLOCK_NAME = {
    "FB": re.compile(r"^FB_[A-Za-z][A-Za-z0-9]*(_[A-Za-z0-9]+)*$"),
    "FC": re.compile(r"^FC_[A-Za-z][A-Za-z0-9]*(_[A-Za-z0-9]+)*$"),
    "DB": re.compile(r"^(DB|iDB)_[A-Za-z][A-Za-z0-9]*(_[A-Za-z0-9]+)*$"),
}
_TAG_NAME = re.compile(r"^(DI|DO|AI|AO)_[A-Za-z][A-Za-z0-9]*(_[A-Za-z0-9]+)+$")
_LOGICAL_ADDRESS = re.compile(r"^[A-Za-z0-9.%_]{1,32}$")
_IPV4 = re.compile(
    r"^(?:(?:25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9][0-9]|[0-9])\.){3}"
    r"(?:25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9][0-9]|[0-9])$",
)
_RESERVED_SEGMENT = re.compile(r"^(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?$")
_DATA_TYPES = frozenset(
    {
        "Bool",
        "Byte",
        "Word",
        "DWord",
        "LWord",
        "SInt",
        "Int",
        "DInt",
        "LInt",
        "USInt",
        "UInt",
        "UDInt",
        "ULInt",
        "Real",
        "LReal",
        "Time",
        "LTime",
        "Char",
        "String",
    },
)
_COMMON_FIELDS = (
    "schema",
    "proposal_id",
    "kind",
    "nonce",
    "project_name",
    "software_path",
    "summary",
)
_OPTIONAL_FIELDS = (
    "block_type",
    "block_name",
    "language",
    "group_path",
    "tag_name",
    "data_type",
    "logical_address",
    "device_path",
    "transport",
    "target_ipv4",
    "acknowledge_virtual_target",
    "physical_cpu",
    "physical_effect",
)
_ALLOWED_FIELDS = frozenset(_COMMON_FIELDS + _OPTIONAL_FIELDS)


class ProposalKind(str, Enum):
    CREATE_BLOCK = "create_block"
    ADD_TAG = "add_tag"
    COMPILE = "compile"
    DOWNLOAD_PLCSIM = "download_plcsim"
    DOWNLOAD_PHYSICAL = "download_physical"


@dataclass(frozen=True)
class Proposal:
    """Una intención de ingeniería. Construirla implica que ya es válida."""

    schema: str
    proposal_id: str
    kind: ProposalKind
    nonce: str
    project_name: str
    software_path: str
    summary: str
    block_type: str | None = None
    block_name: str | None = None
    language: str | None = None
    group_path: str | None = None
    tag_name: str | None = None
    data_type: str | None = None
    logical_address: str | None = None
    device_path: str | None = None
    transport: str | None = None
    target_ipv4: str | None = None
    acknowledge_virtual_target: bool | None = None
    physical_cpu: str | None = None
    physical_effect: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ProposalKind):
            try:
                object.__setattr__(self, "kind", ProposalKind(self.kind))
            except ValueError as exc:
                raise ProposalValidationError(
                    f"tipo de propuesta no admitido: {self.kind!r}",
                ) from exc
        problems = _problems(self)
        if problems:
            raise ProposalValidationError("; ".join(problems))

    @property
    def requires_human_attestation(self) -> bool:
        """Toda ejecución exige atestación. No hay interruptor para quitarla."""
        return True

    @property
    def downloads_physical_plc(self) -> bool:
        return self.kind is ProposalKind.DOWNLOAD_PHYSICAL


def proposal_from_mapping(data: Mapping[str, Any]) -> Proposal:
    """Construye una propuesta y rechaza claves desconocidas."""
    if not isinstance(data, dict):
        raise ProposalValidationError("la propuesta debe ser un objeto JSON")
    extra = sorted(set(data) - _ALLOWED_FIELDS)
    if extra:
        raise ProposalValidationError("campos no admitidos en la propuesta: " + ", ".join(extra))
    missing = [field for field in _COMMON_FIELDS if field not in data]
    if missing:
        raise ProposalValidationError("faltan campos en la propuesta: " + ", ".join(missing))
    values: dict[str, Any] = {field: data[field] for field in _COMMON_FIELDS}
    for field in _OPTIONAL_FIELDS:
        if field not in data:
            continue
        if data[field] is None:
            raise ProposalValidationError(f"{field} no puede ser null; omite la clave")
        values[field] = data[field]
    return Proposal(**values)


def canonical_mapping(proposal: Proposal) -> dict[str, Any]:
    """Campos que entran en el hash. Las claves ausentes no se rellenan."""
    mapping: dict[str, Any] = {
        "schema": proposal.schema,
        "proposal_id": proposal.proposal_id,
        "kind": proposal.kind.value,
        "nonce": proposal.nonce,
        "project_name": proposal.project_name,
        "software_path": proposal.software_path,
        "summary": proposal.summary,
    }
    for field in _OPTIONAL_FIELDS:
        value = getattr(proposal, field)
        if value is not None:
            mapping[field] = value
    return mapping


def canonical_bytes(proposal: Proposal) -> bytes:
    """UTF-8 canónico. El subject_sha256 de la atestación cubre estos bytes."""
    encoded = json.dumps(
        canonical_mapping(proposal),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return (encoded + "\n").encode("utf-8")


def proposal_sha256(proposal: Proposal) -> str:
    return hashlib.sha256(canonical_bytes(proposal)).hexdigest()


def _problems(proposal: Proposal) -> list[str]:
    problems: list[str] = []
    if proposal.schema != PROPOSAL_SCHEMA:
        problems.append(f"schema debe ser {PROPOSAL_SCHEMA}")
    _check_pattern(problems, proposal.proposal_id, _PROPOSAL_ID, "proposal_id")
    _check_pattern(problems, proposal.nonce, _NONCE, "nonce")
    _check_pattern(problems, proposal.project_name, _PROJECT_NAME, "project_name")
    problems.extend(_engineering_path(proposal.software_path, "software_path"))
    problems.extend(_text(proposal.summary, "summary", minimum=8, maximum=500))
    kind = proposal.kind
    if kind is ProposalKind.CREATE_BLOCK:
        problems.extend(_create_block(proposal))
    elif kind is ProposalKind.ADD_TAG:
        problems.extend(_add_tag(proposal))
    elif kind is ProposalKind.COMPILE:
        problems.extend(_only_common(proposal))
    elif kind is ProposalKind.DOWNLOAD_PLCSIM:
        problems.extend(_download_plcsim(proposal))
    elif kind is ProposalKind.DOWNLOAD_PHYSICAL:
        problems.extend(_download_physical(proposal))
    return problems


def _create_block(proposal: Proposal) -> list[str]:
    problems = _absent(
        proposal,
        (
            "tag_name",
            "data_type",
            "logical_address",
            "device_path",
            "transport",
            "target_ipv4",
            "acknowledge_virtual_target",
            "physical_cpu",
            "physical_effect",
        ),
    )
    if proposal.block_type not in _BLOCK_NAME:
        problems.append("block_type debe ser FB, FC o DB")
    else:
        pattern = _BLOCK_NAME[proposal.block_type]
        name_ok = isinstance(proposal.block_name, str) and pattern.fullmatch(proposal.block_name)
        if not name_ok:
            problems.append(
                f"block_name no sigue 20-standards/naming.md para {proposal.block_type}",
            )
    if proposal.language != "SCL":
        problems.append(
            "language debe ser SCL. Este paquete no genera LAD; "
            "LAD sale de las recetas de 10-kb/30-lenguajes/lad/",
        )
    if proposal.group_path is not None:
        problems.extend(_engineering_path(proposal.group_path, "group_path"))
    return problems


def _add_tag(proposal: Proposal) -> list[str]:
    problems = _absent(
        proposal,
        (
            "block_type",
            "block_name",
            "language",
            "group_path",
            "device_path",
            "transport",
            "target_ipv4",
            "acknowledge_virtual_target",
            "physical_cpu",
            "physical_effect",
        ),
    )
    if not isinstance(proposal.tag_name, str) or _TAG_NAME.fullmatch(proposal.tag_name) is None:
        problems.append("tag_name debe seguir DI_/DO_/AI_/AO_ de 20-standards/naming.md")
    if proposal.data_type not in _DATA_TYPES:
        problems.append("data_type no está en la lista de tipos elementales admitidos")
    if (
        not isinstance(proposal.logical_address, str)
        or _LOGICAL_ADDRESS.fullmatch(proposal.logical_address) is None
    ):
        problems.append("logical_address tiene un formato no admitido por este guardia")
    return problems


def _download_plcsim(proposal: Proposal) -> list[str]:
    problems = _absent(
        proposal,
        (
            "block_type",
            "block_name",
            "language",
            "group_path",
            "tag_name",
            "data_type",
            "logical_address",
            "physical_cpu",
            "physical_effect",
        ),
    )
    problems.extend(_engineering_path(proposal.device_path, "device_path"))
    if proposal.transport not in {"softbus", "tcpip-local"}:
        problems.append("transport debe ser softbus o tcpip-local")
    if proposal.acknowledge_virtual_target is not True:
        problems.append("acknowledge_virtual_target debe ser true para una descarga a PLCSIM")
    if not isinstance(proposal.target_ipv4, str) or _IPV4.fullmatch(proposal.target_ipv4) is None:
        problems.append(
            "target_ipv4 es obligatorio: Invoke-TiaSimulationAcceptance.ps1 "
            "lo exige también en softbus",
        )
    return problems


def _download_physical(proposal: Proposal) -> list[str]:
    problems = _absent(
        proposal,
        (
            "block_type",
            "block_name",
            "language",
            "group_path",
            "tag_name",
            "data_type",
            "logical_address",
            "device_path",
            "transport",
            "target_ipv4",
            "acknowledge_virtual_target",
        ),
    )
    if not isinstance(proposal.physical_cpu, str) or not 3 <= len(proposal.physical_cpu) <= 80:
        problems.append("physical_cpu debe identificar el PLC en 3 a 80 caracteres")
    elif proposal.physical_cpu != proposal.physical_cpu.strip() or any(
        char in proposal.physical_cpu for char in "/\\\x00"
    ):
        problems.append("physical_cpu contiene caracteres no admitidos")
    problems.extend(_text(proposal.physical_effect, "physical_effect", minimum=20, maximum=500))
    return problems


def _only_common(proposal: Proposal) -> list[str]:
    return _absent(proposal, _OPTIONAL_FIELDS)


def _absent(proposal: Proposal, fields: tuple[str, ...]) -> list[str]:
    present = [field for field in fields if getattr(proposal, field) is not None]
    if not present:
        return []
    return ["campos que no corresponden a esta propuesta: " + ", ".join(present)]


def _engineering_path(value: object, field: str) -> list[str]:
    if not isinstance(value, str) or not value or value != value.strip():
        return [f"{field} debe ser una ruta de ingeniería relativa y sin espacios extremos"]
    if value.startswith(("/", "\\")) or (len(value) >= 2 and value[1] == ":"):
        return [f"{field} debe ser una ruta de objeto TIA, no una ruta de disco"]
    if len(value) > 200 or "\x00" in value:
        return [f"{field} no es válido"]
    normalized = value.replace("\\", "/")
    segments = normalized.split("/")
    for segment in segments:
        if segment in {"", ".", ".."}:
            return [f"{field} contiene un segmento vacío o '..'"]
        if segment.endswith(".") or segment.endswith(" "):
            return [f"{field} contiene un segmento no válido"]
        if any(char in segment for char in '<>:"|?*'):
            return [f"{field} contiene un carácter no válido"]
        if _RESERVED_SEGMENT.fullmatch(segment):
            return [f"{field} usa un nombre de dispositivo reservado"]
    return []


def _text(value: object, field: str, *, minimum: int, maximum: int) -> list[str]:
    if not isinstance(value, str) or value != value.strip():
        return [f"{field} es obligatorio y no admite espacios extremos"]
    if len(value) < minimum or len(value) > maximum or "\x00" in value:
        return [f"{field} debe tener entre {minimum} y {maximum} caracteres"]
    return []


def _check_pattern(
    problems: list[str],
    value: object,
    pattern: re.Pattern[str],
    field: str,
) -> None:
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        problems.append(f"{field} no es válido")
