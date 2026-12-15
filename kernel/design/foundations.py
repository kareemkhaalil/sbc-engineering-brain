"""General Foundation bearing, uplift/overturning, buoyancy, and SBC 304-18 punching/one-way shear checker."""

from __future__ import annotations

import math
from typing import Optional
from pydantic import BaseModel, Field


class FootingCheckResult(BaseModel):
    support_id: str
    B_m: float
    L_m: float
    thickness_m: float
    q_max_kPa: float
    qa_kPa: float
    bearing_passed: bool
    net_uplift_kN: float
    overturning_fs: float
    stability_passed: bool
    punching_dc: float
    oneway_dc: float
    shear_passed: bool
    recommend_mat_or_piles: bool
    passed: bool
    notes: list[str] = Field(default_factory=list)


def check_footing_stability_and_shear(
    support_id: str,
    B_m: float,
    L_m: float,
    thickness_m: float,
    c1_mm: float,
    c2_mm: float,
    fc_mpa: float,
    qa_kpa: float,
    P_dead_kN: float,
    P_service_kN: float,
    M_service_x_kNm: float,
    M_service_y_kNm: float,
    P_uplift_net_kN: float,
    V_lat_uls_kN: float,
    M_lat_uls_kNm: float,
    Pu_factored_kN: float,
    Mu_unbalanced_kNm: float = 0.0,
    water_table_depth_m: Optional[float] = None,
    embedment_depth_m: float = 1.5,
    footprint_area_m2: Optional[float] = None,
    total_footings_area_m2: Optional[float] = None,
) -> FootingCheckResult:
    """Verify bearing, partial contact, buoyancy, overturning FS >= 1.5, and punching with unbalanced moment."""
    notes: list[str] = []
    A = B_m * L_m
    gamma_conc = 24.0
    buoyancy_red = 0.0
    if water_table_depth_m is not None and water_table_depth_m < embedment_depth_m:
        submerged_h = min(thickness_m, embedment_depth_m - water_table_depth_m)
        buoyancy_red = 9.81 * submerged_h * A
        notes.append(
            f"High water table ({water_table_depth_m:.2f} m < embedment {embedment_depth_m:.2f} m): buoyancy reduction {buoyancy_red:.1f} kN applied."
        )

    W_foot = max(0.0, gamma_conc * A * thickness_m - buoyancy_red)

    # 1. Service bearing pressure (with partial contact redistribution when e > L/6)
    P_tot_s = max(P_service_kN + W_foot, 1e-3)
    ex = abs(M_service_y_kNm) / P_tot_s
    ey = abs(M_service_x_kNm) / P_tot_s
    if ex <= B_m / 6.0 and ey <= L_m / 6.0:
        q_max = P_tot_s / A + (6.0 * abs(M_service_y_kNm)) / (L_m * B_m ** 2) + (6.0 * abs(M_service_x_kNm)) / (B_m * L_m ** 2)
    else:
        bx_eff = max(0.2 * B_m, B_m - 2.0 * ex)
        ly_eff = max(0.2 * L_m, L_m - 2.0 * ey)
        q_max = (2.0 * P_tot_s) / (bx_eff * ly_eff) if (ex > B_m / 6.0 or ey > L_m / 6.0) else (P_tot_s / A)
        notes.append("Eccentricity exceeds kern (e > B/6): partial-contact bearing redistribution applied.")
    bearing_ok = q_max <= qa_kpa

    # 2. Net uplift & overturning safety factor (FS >= 1.5)
    net_uplift = max(0.0, P_uplift_net_kN - 0.9 * W_foot)
    M_ot = abs(M_lat_uls_kNm) + abs(V_lat_uls_kN) * thickness_m
    gov_dim = max(B_m, L_m)
    M_res = max(0.0, (0.9 * P_dead_kN + 0.9 * W_foot) * (gov_dim / 2.0))
    if M_ot > 1e-3:
        ot_fs = M_res / M_ot
    else:
        ot_fs = 99.0
    stability_ok = (net_uplift <= 1e-3) and (ot_fs >= 1.5)
    if not stability_ok:
        notes.append(f"Stability failure: net_uplift={net_uplift:.1f} kN, overturning FS={ot_fs:.2f} < 1.50.")

    # 3. SBC 304-18 / ACI 318-14 Punching (with unbalanced moment gamma_v * Mu) & One-way shear
    d_mm = max((thickness_m * 1000.0) - 90.0, 200.0)
    b1 = c1_mm + d_mm
    b2 = c2_mm + d_mm
    bo = 2.0 * (b1 + b2)
    qu = max(Pu_factored_kN, 0.0) / A
    Vu_punch = max(0.0, Pu_factored_kN - qu * (b1 / 1000.0) * (b2 / 1000.0))
    vu_direct = (Vu_punch * 1000.0) / (bo * d_mm)

    vu_moment = 0.0
    if abs(Mu_unbalanced_kNm) > 1e-3:
        gamma_v = 1.0 - 1.0 / (1.0 + (2.0 / 3.0) * math.sqrt(b1 / b2))
        Jc = (d_mm * b1 ** 3) / 6.0 + (b1 * d_mm ** 3) / 6.0 + (d_mm * b2 * b1 ** 2) / 2.0
        vu_moment = (gamma_v * abs(Mu_unbalanced_kNm) * 1e6 * (b1 / 2.0)) / max(Jc, 1.0)
    vu_total = vu_direct + vu_moment
    beta = max(c1_mm, c2_mm) / max(min(c1_mm, c2_mm), 1.0)
    vc = min(0.33, 0.17 * (1.0 + 2.0 / beta)) * math.sqrt(fc_mpa)
    phi_vc = 0.75 * vc
    punching_dc = vu_total / max(phi_vc, 1e-6)

    av = max(0.0, max(B_m, L_m) / 2.0 - max(c1_mm, c2_mm) / 2000.0 - d_mm / 1000.0)
    Vu_one = qu * av * min(B_m, L_m)
    phi_Vc_one = 0.75 * (0.17 * math.sqrt(fc_mpa)) * (min(B_m, L_m) * 1000.0) * d_mm / 1000.0
    oneway_dc = Vu_one / max(phi_Vc_one, 1e-6)
    shear_ok = (punching_dc <= 1.0) and (oneway_dc <= 1.0)

    # 4. Impractical pad / mat promotion flag
    cov_ratio = (total_footings_area_m2 / footprint_area_m2) if (footprint_area_m2 and total_footings_area_m2) else 0.0
    recommend_mat = (max(B_m, L_m) > 4.5) or (cov_ratio > 0.55)
    if recommend_mat:
        notes.append("Excessive isolated footing size/coverage (>4.5 m or >55% footprint): recommend MAT/RAFT or piles.")

    return FootingCheckResult(
        support_id=support_id,
        B_m=round(B_m, 2),
        L_m=round(L_m, 2),
        thickness_m=round(thickness_m, 2),
        q_max_kPa=round(q_max, 1),
        qa_kPa=round(qa_kpa, 1),
        bearing_passed=bearing_ok,
        net_uplift_kN=round(net_uplift, 1),
        overturning_fs=round(ot_fs, 2),
        stability_passed=stability_ok,
        punching_dc=round(punching_dc, 3),
        oneway_dc=round(oneway_dc, 3),
        shear_passed=shear_ok,
        recommend_mat_or_piles=recommend_mat,
        passed=bearing_ok and stability_ok and shear_ok,
        notes=notes,
    )


# ── Standalone Pad Footing Sizing & Shear Helpers (SBC 303-18 / 304-18) ───────

def size_square_pad_footing(
    P_kN: float, M_kNm: float, qa_kPa: float, thk_m: float = 0.60, min_B_m: float = 1.0
) -> dict[str, float | str]:
    """Required square pad footing width B for q_max = (P+Wf)/A + 6M/B^3 <= qa."""
    p, m, qa, t = float(P_kN), abs(float(M_kNm)), float(qa_kPa), float(thk_m)
    best: Optional[float] = None
    b = 0.60
    while b <= 14.0:
        wf = 24.0 * t * b * b
        a = b * b
        qmax = (p + wf) / a + 6.0 * m / (b ** 3)
        if qmax <= qa:
            best = b
            break
        b += 0.01
    if best is None:
        raise ValueError("No square pad footing size within 14 m satisfies bearing capacity.")
    b = max(math.ceil(best / 0.05) * 0.05, float(min_B_m))
    wf = 24.0 * t * b * b
    a = b * b
    qmax = (p + wf) / a + 6.0 * m / (b ** 3)
    qmin = (p + wf) / a - 6.0 * m / (b ** 3)
    return {
        "B_m": round(b, 2), "L_m": round(b, 2), "A_m2": round(a, 2),
        "W_footing_kN": round(wf, 1), "min_practical_B_m": float(min_B_m),
        "q_max_kPa": round(qmax, 1), "q_min_kPa": round(qmin, 1),
        "status": "PASS" if qmax <= qa else "FAIL",
    }


def check_pad_punching_and_oneway(
    Pu_kN: float, B_m: float, c1_mm: float, c2_mm: float, d_mm: float, fc_MPa: float, phi: float = 0.75
) -> tuple[dict[str, float | str], dict[str, float | str]]:
    """SBC 304-18 / ACI 318-14 concentric punching and one-way shear for a square pad footing."""
    pu, b, c1, c2, d, fc = float(Pu_kN), float(B_m), float(c1_mm), float(c2_mm), float(d_mm), float(fc_MPa)
    qu = pu / (b ** 2)
    b1, b2 = c1 + d, c2 + d
    vu_p = pu - qu * (b1 / 1000.0) * (b2 / 1000.0)
    bo = 2.0 * (b1 + b2)
    vc_p = 0.33 * math.sqrt(fc)
    phi_vc_p = phi * vc_p * bo * d / 1000.0
    punch = {
        "qu_kPa": round(qu, 1), "Vu_kN": round(vu_p, 1), "bo_mm": round(bo, 0),
        "vc_MPa": round(vc_p, 3), "phi_Vc_kN": round(phi_vc_p, 1),
        "dc_ratio": round(vu_p / phi_vc_p, 3), "status": "PASS" if vu_p <= phi_vc_p else "FAIL",
    }
    av = b / 2.0 - c1 / 2000.0 - d / 1000.0
    vu_1 = qu * av * b
    phi_vc_1 = phi * (0.17 * math.sqrt(fc)) * (b * 1000.0) * d / 1000.0
    oneway = {
        "av_m": round(av, 2), "Vu_kN": round(vu_1, 1), "phi_Vc_kN": round(phi_vc_1, 1),
        "dc_ratio": round(vu_1 / phi_vc_1, 3), "status": "PASS" if vu_1 <= phi_vc_1 else "FAIL",
    }
    return punch, oneway
