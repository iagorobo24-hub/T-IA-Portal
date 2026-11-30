"""Errores del paquete. El dominio no abre ficheros ni lanza procesos."""

from __future__ import annotations


class TiaAgenticoError(Exception):
    """Fallo con un código estable para la CLI y los tests."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class ProposalValidationError(TiaAgenticoError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "VALIDATION_FAILED")


class AttestationRequired(TiaAgenticoError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "ATTESTATION_REQUIRED")


class AttestationRejected(TiaAgenticoError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "NOT_APPROVED")


class AttestationIntegrationUnavailable(TiaAgenticoError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "ATTESTATION_INTEGRATION_UNAVAILABLE")


class TiaUnavailable(TiaAgenticoError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "TIA_UNAVAILABLE")


class CapabilityBlocked(TiaAgenticoError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "CAPABILITY_BLOCKED")


class PhysicalDownloadRefused(TiaAgenticoError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "PHYSICAL_DOWNLOAD_REFUSED")


class TiaToolFailed(TiaAgenticoError):
    def __init__(self, message: str) -> None:
        super().__init__(message, "TIA_TOOL_FAILED")
