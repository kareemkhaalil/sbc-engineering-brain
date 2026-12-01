"""Unified pytest wrapper for golden code-equation checks and PLE QA gate checks."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ENGINE_DIR = ROOT_DIR / "engine"
PLE_DIR = ROOT_DIR / "ple_bench"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_golden = _load_module("test_golden_code_checks", ENGINE_DIR / "test_golden_code_checks.py")
_ple_qa = _load_module("test_qa_gate", PLE_DIR / "test_qa_gate.py")


def test_sbc301_wind_and_seismic_hand_calc():
    _golden.test_sbc301_wind_and_seismic_hand_calc()


def test_sbc304_rc_beam_hand_calc():
    _golden.test_sbc304_rc_beam_hand_calc()


def test_sbc304_rc_column_and_negative_overload():
    _golden.test_sbc304_rc_column_and_negative_overload()


def test_signoff_verdict_logic():
    _golden.test_signoff_verdict_logic()


def test_ple_qa_gate_xlsx_checks():
    empty_zip = _ple_qa._make_zip({"Panels": [["Mark", "Shear_kips"]]})
    empty_issues = _ple_qa.check_zip_xlsx_bytes(empty_zip)
    assert len(empty_issues) == 1 and "empty or header-only" in empty_issues[0], empty_issues

    good_zip = _ple_qa._make_zip({"Panels": [["Mark", "Shear_kips"], ["P1", 12.5]]})
    good_issues = _ple_qa.check_zip_xlsx_bytes(good_zip)
    assert good_issues == [], good_issues
