"""Guardarraíl permanente: el registro debe cuadrar con los MCP reales.

Se salta silenciosamente si los volcados reales (``70-runs/``) no están
disponibles en esta máquina, con ``TIA_CLI_DUMPS`` o ``TIA_CLI_HOME`` vía ``find_dumps()``.
Esperado en CI/cuando esté disponible la evidencia histórica; nunca debiera volver a
pasar 0 discrepantes.
"""

from __future__ import annotations

import audit_roster as audit  # tests/ está en el rootdir, sys.path incluye tests/

import pytest

import json


def _dumps() -> Path | None:
    return audit.find_dumps()


@pytest.fixture(scope="module")
def report() -> dict:
    base = _dumps()
    if base is None:
        pytest.skip("70-runs/ con esquemas reales no disponible aquí")
    return audit.collect(base)


def test_toda_herramienta_esta_en_algun_roster_real(report: dict) -> None:
    assert report["unresolved"] == [], report["unresolved"]


def test_toda_herramienta_con_esquema_cumpre_su_contrato(report: dict) -> None:
    assert report["wrong"] == [], report["wrong"]


def test_cantidades_de_cobertura(report: dict) -> None:
    assert report["resolved"] == report["total"], (
        f"{report['total']} verbos, {report['resolved']} resueltos"
    )
    assert report["conform"] + len(report["unchecked"]) == report["resolved"]


def test_fichero_report_es_reproducible(tmp_path) -> None:
    base = _dumps()
    pytest.skip("70-runs/ no disponible") if base is None else None
    base = _dumps()
    if base is None:
        pytest.skip("70-runs/ no disponible")
    r_now = report()
    r_then = audit.collect(base)
    assert r_now["wrong"] == r_then["wrong"]
