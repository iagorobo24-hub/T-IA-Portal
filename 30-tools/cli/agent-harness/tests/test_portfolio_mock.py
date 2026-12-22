"""Validate the public portfolio demo against the actual installed CLI."""
from pathlib import Path
import importlib.util
import sys


def test_portfolio_mock_is_preview_only():
    root = Path(__file__).resolve().parents[4]
    file = root / "50-examples" / "portfolio-mock" / "demo.py"
    spec = importlib.util.spec_from_file_location("portfolio_demo", file)
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    result = demo.run_demo()
    assert result["scope"] == "MOCK_ONLY_NO_TIA_NO_PLC"
    assert result["block_count"] >= 1
    assert result["available_mock_verbs"] == result["declared_mock_verbs"]
    assert result["preview_expected_exit"] == 3
    assert result["preview_applied"] is False
    assert result["tags_unchanged"] is True
    assert result["native_executed"] is False
    assert result["industrial_acceptance"] is False
