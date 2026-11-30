"""Anclaje de confianza inyectado por el producto.

La ruta no se lee de un argumento ni de una variable de entorno. Las pruebas
pueden sustituir esta función; el flujo normal no tiene ese parámetro.
"""

from __future__ import annotations

import sys
from pathlib import Path

WINDOWS_ANCHOR = Path(r"C:\ProgramData\TIA-Portal-Agentico\trusted_signers")
LINUX_ANCHOR = Path("/etc/tia-portal-agentico/trusted_signers")
_SIMULATION_SCRIPT = Path("30-tools") / "scripts" / "Invoke-TiaSimulationAcceptance.ps1"


def trusted_signers_path() -> Path:
    """Ruta de máquina. Windows usa el literal de ProgramData, no ``PROGRAMDATA``."""
    if sys.platform == "win32":
        return WINDOWS_ANCHOR
    return LINUX_ANCHOR


def repository_root(start: Path | None = None) -> Path:
    """Raíz del workspace si contiene 30-tools; si no, el directorio del paquete."""
    origin = (start or Path(__file__)).resolve()
    if origin.is_file():
        origin = origin.parent
    for candidate in (origin, *origin.parents):
        if (candidate / _SIMULATION_SCRIPT).is_file():
            return candidate
    for candidate in (origin, *origin.parents):
        package = candidate / "src" / "tia_agentico"
        if (candidate / "pyproject.toml").is_file() and package.is_dir():
            return candidate
    return origin
