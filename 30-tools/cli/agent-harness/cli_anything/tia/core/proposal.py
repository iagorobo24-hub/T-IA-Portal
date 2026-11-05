"""Contrato versionado para propuestas de ingeniería SCL.

Cada propuesta describe un cambio estructural sobre un proyecto TIA Portal.
La autorización queda vinculada criptográficamente al plan y al estado
autorizado del proyecto. Ningún nivel de seguridad declarado dentro del
JSON constituye por sí mismo autorización: la decisión la toma el motor
de operaciones basándose en el registro de capacidades y las compuertas
de seguridad.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class ProposedChange:
    """Un cambio individual dentro de una propuesta."""
    block_path: str
    """Ruta Openness del bloque objetivo (ej. PLC_1/Program blocks/Main)."""
    find_text: str
    """Texto exacto a buscar (debe aparecer exactamente una vez)."""
    replace_text: str
    """Texto de reemplazo."""
    expected_before_hash: str | None = None
    """SHA256 del contenido del bloque antes del cambio (opcional, para verificación)."""
    expected_after_hash: str | None = None
    """SHA256 esperado del contenido tras el cambio (opcional)."""


@dataclass(frozen=True)
class EngineeringProposal:
    """Propuesta de modificación SCL con contrato versionado.

    La autorización queda vinculada al contenido del plan y al estado
    del proyecto. Si cambia cualquiera de ellos, la autorización caduca.
    """
    schema_version: int = 1
    project_path: str = ""
    project_snapshot: str = ""
    software_path: str = ""
    target_block: str = ""
    changes: tuple[ProposedChange, ...] = ()
    allowed_operations: tuple[str, ...] = field(
        default_factory=lambda: (
            "ImportPlcExternalSource",
            "GenerateBlocksFromExternalSource",
            "DeletePlcExternalSource",
            "CompileSoftware",
            "SaveProject",
        )
    )
    verification_criteria: tuple[str, ...] = field(
        default_factory=lambda: (
            "compile_errors_zero",
            "compile_warnings_zero",
            "persist_after_reopen",
            "no_unexpected_modifications",
        )
    )
    objective: str = ""

    def to_dict(self) -> dict:
        return {
            "schemaVersion": self.schema_version,
            "projectPath": self.project_path,
            "projectSnapshot": self.project_snapshot,
            "softwarePath": self.software_path,
            "targetBlock": self.target_block,
            "changes": [
                {
                    "blockPath": c.block_path,
                    "findText": c.find_text,
                    "replaceText": c.replace_text,
                    "expectedBeforeHash": c.expected_before_hash,
                    "expectedAfterHash": c.expected_after_hash,
                }
                for c in self.changes
            ],
            "allowedOperations": list(self.allowed_operations),
            "verificationCriteria": list(self.verification_criteria),
            "objective": self.objective,
        }

    def to_json(self, path: Path | str) -> None:
        p = Path(path)
        p.write_text(
            __import__("json").dumps(self.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @classmethod
    def from_dict(cls, data: dict) -> "EngineeringProposal":
        return cls(
            schema_version=int(data.get("schemaVersion", 1)),
            project_path=str(data.get("projectPath", "")),
            project_snapshot=str(data.get("projectSnapshot", "")),
            software_path=str(data.get("softwarePath", "")),
            target_block=str(data.get("targetBlock", "")),
                changes=tuple(
                ProposedChange(
                    block_path=str(c.get("blockPath", "")),
                    find_text=str(c.get("findText", "")),
                    replace_text=str(c.get("replaceText", "")),
                    expected_before_hash=c.get("expectedBeforeHash"),
                    expected_after_hash=c.get("expectedAfterHash"),
                )
                for c in data.get("changes", [])
            ),
            allowed_operations=tuple(data.get("allowedOperations", [])),
            verification_criteria=tuple(data.get("verificationCriteria", [])),
            objective=str(data.get("objective", "")),
        )

    @classmethod
    def from_json(cls, path: Path | str) -> "EngineeringProposal":
        import json

        p = Path(path)
        return cls.from_dict(json.loads(p.read_text(encoding="utf-8")))
