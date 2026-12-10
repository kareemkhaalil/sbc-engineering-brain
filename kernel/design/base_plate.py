"""Deterministic AISC Design Guide 1 Steel Column Base Plate & Anchor Bolt Checker."""

from __future__ import annotations

import math
from typing import Any, Optional


def check_base_plate_dg1(
    Pu_kN: float,
    B_mm: float,
    N_mm: float,
    fc_MPa: float,
    Fy_MPa: float,
    d_col_mm: float,
    A2_over_A1: float = 1.0,
    phi_c: float = 0.65,
    bf_col_mm: Optional[float] = None,
) -> dict[str, Any]:
    """AISC DG1 Section 3.1.2: concrete bearing + governing cantilever l = max(m, n, lambda*n')."""
    pu, b, n_dim, fc, fy, d_col = (
        float(Pu_kN), float(B_mm), float(N_mm), float(fc_MPa), float(Fy_MPa), float(d_col_mm)
    )
    a1 = b * n_dim
    pp_n = 0.85 * fc * a1 * min(math.sqrt(max(float(A2_over_A1), 1.0)), 2.0)
    phi_pp_kn = float(phi_c) * pp_n / 1000.0
    fp_mpa = pu * 1000.0 / a1
    m = (n_dim - 0.95 * d_col) / 2.0

    out: dict[str, Any] = {
        "A1_mm2": round(a1, 0),
        "phi_Pp_kN": round(phi_pp_kn, 1),
        "fp_MPa": round(fp_mpa, 3),
        "m_mm": round(m, 1),
    }

    if bf_col_mm is not None:
        bf = float(bf_col_mm)
        n_cant = (b - 0.80 * bf) / 2.0
        x_val = (4.0 * d_col * bf / ((d_col + bf) ** 2)) * (pu / max(phi_pp_kn, 1e-6))
        x_val = min(max(x_val, 0.0), 1.0)
        lam = min(1.0, 2.0 * math.sqrt(x_val) / (1.0 + math.sqrt(max(1.0 - x_val, 0.0))))
        n_prime = math.sqrt(d_col * bf) / 4.0
        lam_n_prime = lam * n_prime
        l_gov = max(m, n_cant, lam_n_prime)
        out["n_mm"] = round(n_cant, 1)
        out["lambda_n_prime_mm"] = round(lam_n_prime, 1)
    else:
        l_gov = m

    tp_req = math.sqrt(2.0 * max(fp_mpa, 0.0) * (l_gov ** 2) / (0.90 * fy))
    out["l_gov_mm"] = round(l_gov, 1)
    out["tp_req_mm"] = round(tp_req, 1)
    out["status"] = "PASS" if pu <= phi_pp_kn else "FAIL"
    return out


def check_base_plate_eccentric_dg1(
    Pu_kN: float,
    Mu_kNm: float,
    B_mm: float,
    N_mm: float,
    fc_MPa: float,
    Fy_MPa: float,
    d_col_mm: float,
    A2_over_A1: float = 1.0,
    phi_c: float = 0.65,
    bf_col_mm: Optional[float] = None,
) -> dict[str, Any]:
    """AISC DG1 Section 3.3.1 small-moment / eccentric rectangular bearing block check."""
    pu, mu, b, n_dim, fc, fy, d_col = (
        float(Pu_kN), abs(float(Mu_kNm)), float(B_mm), float(N_mm), float(fc_MPa), float(Fy_MPa), float(d_col_mm)
    )
    e_mm = (mu * 1e6) / max(pu * 1000.0, 1e-6)
    y_mm = max(n_dim - 2.0 * e_mm, 1.0)
    a1 = b * n_dim
    fp_max_cap = phi_c * 0.85 * fc * min(math.sqrt(max(float(A2_over_A1), 1.0)), 2.0)
    phi_pp_kn = fp_max_cap * a1 / 1000.0
    fp_mpa = (pu * 1000.0) / (b * y_mm)
    m = (n_dim - 0.95 * d_col) / 2.0
    n_cant = (b - 0.80 * float(bf_col_mm)) / 2.0 if bf_col_mm else 0.0
    l_gov = max(m, n_cant)
    if y_mm >= l_gov:
        tp_req = l_gov * math.sqrt(2.0 * fp_mpa / (0.90 * fy))
    else:
        tp_req = math.sqrt(4.0 * fp_mpa * y_mm * (l_gov - 0.5 * y_mm) / (0.90 * fy))
    return {
        "e_mm": round(e_mm, 1),
        "Y_mm": round(y_mm, 1),
        "fp_max_MPa": round(fp_mpa, 3),
        "phi_Pp_kN": round(phi_pp_kn, 1),
        "tp_req_mm": round(tp_req, 1),
        "status": "PASS" if fp_mpa <= fp_max_cap else "FAIL",
    }


def check_anchor_bolts_uplift_dg1(
    uplift_kN: float,
    Mu_kNm: float,
    bolt_gauge_m: float,
    bolts_in_tension_row: int,
    bolt_dia_mm: float,
    Fnt_MPa: float,
    phi_t: float = 0.75,
) -> dict[str, Any]:
    """AISC DG1 anchor bolt uplift + overturning tension equilibrium: T_total = U/2 + M/g."""
    u, m, g, n_b, dia, fnt = (
        float(uplift_kN), abs(float(Mu_kNm)), float(bolt_gauge_m),
        max(int(bolts_in_tension_row), 1), float(bolt_dia_mm), float(Fnt_MPa)
    )
    t_tot = u / 2.0 + m / max(g, 1e-6)
    t_per = t_tot / n_b
    ab = math.pi * (dia ** 2) / 4.0
    phi_rn = float(phi_t) * fnt * ab / 1000.0
    return {
        "T_total_kN": round(t_tot, 1),
        "T_per_bolt_kN": round(t_per, 1),
        "phi_Rn_bolt_kN": round(phi_rn, 1),
        "status": "PASS" if t_per <= phi_rn else "FAIL",
    }
