"""Errores tipados del CLI.

El contrato que consume un agente no es el texto del error sino ``code`` + ``exit_code``.
Los códigos son estables y están documentados en ``docs/tia/08-cli-anything-tia-portal.md``.

3 y 4 existen para que un agente pueda distinguir "me he equivocado de comando" de
"la compuerta de seguridad me ha parado" de "no hay sesión Openness". Un solo
código 1 para todo obliga al agente a leer lenguaje natural, que es justo lo que
este CLI intenta evitar.
"""

from __future__ import annotations


class TiaCliError(Exception):
    """Error base con código estable y datos para el sobre JSON."""

    code = "TIA_ERROR"
    exit_code = 1

    def __init__(self, message: str, *, hint: str = "", details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint
        self.details = details or {}

    def to_dict(self) -> dict:
        payload = {"code": self.code, "message": self.message}
        if self.hint:
            payload["hint"] = self.hint
        if self.details:
            payload["details"] = self.details
        return payload


class GateBlocked(TiaCliError):
    """Una compuerta del workspace ha detenido la operación antes de tocar TIA."""

    code = "TIA_GATE_BLOCKED"
    exit_code = 3


class TransportError(TiaCliError):
    """No se pudo hablar con el motor Openness (proceso, sesión, timeout, daemon)."""

    code = "TIA_TRANSPORT"
    exit_code = 4


class ToolError(TiaCliError):
    """El servidor MCP respondió, pero la herramienta falló."""

    code = "TIA_TOOL_ERROR"
    exit_code = 1


class MissingArgument(TiaCliError):
    """Falta un dato que el verbo declara obligatorio (no es un fallo de Openness)."""

    code = "TIA_USAGE"
    exit_code = 2


class BindingAmbiguous(TiaCliError):
    """El proyecto tiene más de un software PLC y no se eligió ninguno.

    Nunca se hace "el primero que aparezca": adjuntar al PLC equivocado y escribir en él
    es el peor fallo posible de este CLI.
    """

    code = "TIA_BINDING_AMBIGUOUS"
    exit_code = 1


class NotFoundError(TiaCliError):
    """El objeto pedido no existe en el proyecto (ruta, bloque, TAG)."""

    code = "TIA_NOT_FOUND"
    exit_code = 1
