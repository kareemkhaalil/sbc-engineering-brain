#!/usr/bin/env python3
"""Golden Code-Equation & Negative Edge-Case Verification Suite for SBC Engineering Brain."""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path

from engineer_signoff import compute_signoff_summary
from rc_design_sbc304 import RCDesignSBC304

ENGINE_DIR = Path(__file__).resolve().parent


def _load_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, ENGINE_DIR / filename)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_sbc301_wind_and_seismic_hand_calc():
    """Verify SBC 301 wind qz and seismic Cs/V against exact analytical hand calculation."""
    steel_mod = _load_module("steel_opt", "03_steel_fea_optimizer.py")
    params = {
        "site_parameters": {
            "wind_speed_ms": {"value": 42.2},
            "exposure_category": {"value": "D"},
            "wind_directionality_Kd": {"value": 0.85},
            "wind_importance_factor_I": {"value": 1.0},
            "seismic_Ss_g": {"value": 0.18},
            "seismic_S1_g": {"value": 0.06},
        },
        "geometry": {"width_m": 6.0, "length_m": 8.0, "height_m": 5.0},
        "calculated_roof_loads_kn_m2": {"total_dead_excluding_frame": 3.5},
    }
    res = steel_mod.compute_environmental_loads(params)
    qz_hand = 0.613 * 1.03 * 1.0 * 0.85 * (42.2 ** 2) * 1.0 / 1000.0
    assert abs(res["qz_kpa"] - round(qz_hand, 3)) < 1e-6, f"{res['qz_kpa']} vs {qz_hand:.3f}"
    # Seismic hand calc: SDS = (2/3)*1.6*0.18 = 0.192; Cs = 0.192/3.5 = 0.054857; W = 48*(3.5+0.5)=192 kN
    cs_hand = ((2.0 / 3.0) * 1.6 * 0.18) / 3.5
    v_hand = cs_hand * (6.0 * 8.0 * 4.0)
    assert abs(res["Cs"] - round(cs_hand, 4)) < 1e-6, f"{res['Cs']} vs {cs_hand:.4f}"
    assert abs(res["Base_Shear_V_kn"] - round(v_hand, 2)) <= 0.02, f"{res['Base_Shear_V_kn']} vs {v_hand:.2f}"
    print(f"PASS [Test 1 - SBC 301 Wind & Seismic]: qz={res['qz_kpa']} kPa (hand={qz_hand:.3f}), Cs={res['Cs']} (hand={cs_hand:.4f}), V={res['Base_Shear_V_kn']} kN")


def test_sbc304_rc_beam_hand_calc():
    """Verify RC beam flexure & shear against hand calculation (fc=35 MPa, fy=420 MPa)."""
    rc = RCDesignSBC304(fc_mpa=35.0, fy_mpa=420.0, fyt_mpa=420.0)
    res = rc.design_beam_section(
        b_mm=300.0,
        h_mm=600.0,
        span_mm=6000.0,
        Mu_pos_kNm=180.0,
        Mu_neg_kNm=120.0,
        Vu_kN=140.0,
        cover_mm=40.0,
    )
    d_expected = 600.0 - 40.0 - 20.0  # 540 mm
    assert abs(res["effective_depth_d_mm"] - d_expected) < 1e-6
    # Hand-calc phi*Vc = 0.75 * 0.17 * sqrt(35) * 300 * 540 / 1000 = 122.17 kN
    phi_vc_hand = 0.75 * 0.17 * math.sqrt(35.0) * 300.0 * d_expected / 1000.0
    err_pct = abs(res["capacity"]["phi_Vc_kN"] - phi_vc_hand) / phi_vc_hand * 100.0
    assert err_pct < 0.5, f"phi_Vc mismatch: {res['capacity']['phi_Vc_kN']} vs {phi_vc_hand:.2f}"
    assert res["compliance"]["overall_passed"] is True, res
    assert res["dc_ratios"]["governing_dc"] <= 1.0, res
    print(f"PASS [Test 2 - SBC 304 RC Beam]: phi_Vc={res['capacity']['phi_Vc_kN']} kN (hand={phi_vc_hand:.2f}, err={err_pct:.3f}%), D/C={res['dc_ratios']['governing_dc']}")


def test_sbc304_rc_column_and_negative_overload():
    """Verify RC column passes normal load and FAILS/flags severe overload."""
    rc = RCDesignSBC304(fc_mpa=35.0, fy_mpa=420.0)
    ok_res = rc.design_column_section(
        b_mm=400.0, h_mm=400.0, clear_height_mm=3500.0,
        Pu_kN=1200.0, Mux_kNm=50.0, Muy_kNm=25.0,
    )
    assert ok_res["compliance"]["overall_passed"] is True, ok_res

    bad_res = rc.design_column_section(
        b_mm=300.0, h_mm=300.0, clear_height_mm=4000.0,
        Pu_kN=5000.0, Mux_kNm=250.0, Muy_kNm=200.0,
    )
    assert bad_res["compliance"]["overall_passed"] is False, "Overloaded column should FAIL!"
    print(f"PASS [Test 3 - SBC 304 RC Column]: normal passed={ok_res['compliance']['overall_passed']}, overload passed={bad_res['compliance']['overall_passed']}")


def test_signoff_verdict_logic():
    """Verify Engineer Sign-Off handles both PENDING_REVIEW and APPROVED states."""
    pending = compute_signoff_summary("PRJ-001_Jeddah_Marina_Room_6x8")
    assert pending["technically_verified"] is True, pending
    assert pending["approved"] is False and pending["verdict"] == "PENDING_LICENSED_ENGINEER_REVIEW", pending
    assert pending["max_dc"] <= 1.0 and pending["equilibrium_error_pct"] <= 0.5, pending

    approved = compute_signoff_summary("PRJ-001_Jeddah_Marina_Room_6x8", engineer_approved_override=True)
    assert approved["approved"] is True and approved["verdict"] == "APPROVED FOR ISSUE", approved
    print(f"PASS [Test 4 - Sign-Off Gate]: PRJ-001 -> {pending['verdict']} / override -> {approved['verdict']} (Max D/C={pending['max_dc']:.3f})")


if __name__ == "__main__":
    test_sbc301_wind_and_seismic_hand_calc()
    test_sbc304_rc_beam_hand_calc()
    test_sbc304_rc_column_and_negative_overload()
    test_signoff_verdict_logic()
    print("\nALL 4 GOLDEN CODE-EQUATION & EDGE-CASE TESTS PASSED.")
