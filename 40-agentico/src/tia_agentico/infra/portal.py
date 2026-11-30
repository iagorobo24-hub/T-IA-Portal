"""Puerto hacia TIA. La aplicación ejecuta propuestas; no elige el anclaje."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from tia_agentico.domain.proposal import Proposal


@dataclass(frozen=True)
class PortalResult:
    status: str
    detail: str
    citation: str


@dataclass(frozen=True)
class ExecutionContext:
    """Rutas que el operador aporta al lanzar una herramienta ya existente.

    No incluye el anclaje de firmas. Ese camino lo fija ``trusted_signers_path``.
    """

    workspace_root: Path
    project_file: Path | None = None
    fixture_root: Path | None = None
    evidence_path: Path | None = None
    output_path: Path | None = None
    tag_proposal_path: Path | None = None


class PortalPort(Protocol):
    def execute(self, proposal: Proposal) -> PortalResult:
        """Ejecuta una propuesta ya aceptada por la aplicación."""


class FakePortal:
    """Adaptador de tests. Registra la llamada y no toca TIA ni el disco."""

    def __init__(self) -> None:
        self.executed: list[Proposal] = []

    def execute(self, proposal: Proposal) -> PortalResult:
        self.executed.append(proposal)
        return PortalResult(
            status="executed",
            detail="adaptador falso: no se ha llamado a TIA",
            citation="tia_agentico.infra.portal.FakePortal",
        )
