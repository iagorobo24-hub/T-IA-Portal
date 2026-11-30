"""CLI mínima. No acepta anclaje, clave privada ni un subcomando de firma."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tia_agentico.domain.attestation import expected_bindings
from tia_agentico.domain.errors import TiaAgenticoError
from tia_agentico.domain.proposal import proposal_from_mapping
from tia_agentico.infra.anchor import trusted_signers_path
from tia_agentico.infra.openness import ScriptedOpennessAdapter, workspace_from
from tia_agentico.infra.portal import ExecutionContext

_FORBIDDEN_FLAGS = frozenset(
    {
        "--trust-anchor",
        "--anchor",
        "--sign",
        "--private-key",
    },
)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    forbidden = [item for item in args if item.split("=", 1)[0] in _FORBIDDEN_FLAGS]
    if forbidden:
        print(
            "El anclaje de firmas lo fija el producto "
            f"({trusted_signers_path()}). No se acepta por argumento. "
            "Este programa no firma.",
            file=sys.stderr,
        )
        return 2
    if "sign" in args:
        print("El agente no firma. La firma la hace una persona con ssh-keygen.", file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(
        prog="tia-portal-agentico",
        description="Propuestas de TIA Portal con atestación humana. No descarga a un PLC físico.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate", help="valida una propuesta y no ejecuta nada")
    validate.add_argument("proposal")
    bindings = sub.add_parser(
        "bindings",
        help="muestra los campos que la firma humana debe repetir",
    )
    bindings.add_argument("proposal")
    sub.add_parser("anchor", help="muestra la ruta de anclaje fijada por el producto")
    execute = sub.add_parser(
        "execute",
        help="verifica la atestación y solo entonces intenta ejecutar",
    )
    execute.add_argument("proposal")
    execute.add_argument("attestation")
    execute.add_argument("--signature")
    execute.add_argument("--project-file")
    execute.add_argument("--fixture-root")
    execute.add_argument("--evidence")
    execute.add_argument("--output")
    execute.add_argument("--tag-proposal")
    namespace = parser.parse_args(args)
    try:
        if namespace.command == "anchor":
            print(trusted_signers_path())
            return 0
        proposal = _load_proposal(Path(namespace.proposal))
        if namespace.command == "validate":
            print(f"propuesta válida: {proposal.kind.value} {proposal.proposal_id}")
            return 0
        if namespace.command == "bindings":
            print(json.dumps(_bindings_document(proposal), ensure_ascii=False, indent=2))
            return 0
        return _execute(namespace, proposal)
    except TiaAgenticoError as exc:
        print(f"{exc.code}: {exc.message}", file=sys.stderr)
        if exc.code == "TIA_UNAVAILABLE":
            return 3
        return 2


def _load_proposal(path: Path):
    if path.is_symlink() or not path.is_file():
        raise TiaAgenticoError("no se encuentra la propuesta", "VALIDATION_FAILED")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise TiaAgenticoError("la propuesta no es JSON UTF-8", "VALIDATION_FAILED") from exc
    return proposal_from_mapping(data)


def _bindings_document(proposal) -> dict[str, object]:
    return {
        "namespace": "tia-portal-agentico-human-approval-v1",
        "trust_anchor": str(trusted_signers_path()),
        "note": (
            "Una persona rellena reviewer, principal, observations, issued_at y "
            "review_generation, y firma fuera de este programa. El agente no firma."
        ),
        "expected": expected_bindings(proposal),
    }


def _execute(namespace: argparse.Namespace, proposal) -> int:
    from tia_agentico.application.execute import execute_proposal
    from tia_agentico.infra.human_attestation_bridge import (
        HumanAttestationVerifier,
        integration_status,
    )

    status = integration_status()
    if not status.available:
        print(status.reason, file=sys.stderr)
        return 2
    workspace = workspace_from(Path(__file__))
    context = ExecutionContext(
        workspace_root=workspace,
        project_file=_optional_path(namespace.project_file),
        fixture_root=_optional_path(namespace.fixture_root),
        evidence_path=_optional_path(namespace.evidence),
        output_path=_optional_path(namespace.output),
        tag_proposal_path=_optional_path(namespace.tag_proposal),
    )
    result = execute_proposal(
        proposal,
        attestation_payload=Path(namespace.attestation),
        portal=ScriptedOpennessAdapter(context),
        verifier=HumanAttestationVerifier(),
        signature=_optional_path(namespace.signature),
    )
    print(result.detail)
    return 0 if result.status == "executed" else 2


def _optional_path(value: str | None) -> Path | None:
    if value is None:
        return None
    return Path(value)
