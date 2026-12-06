#!/usr/bin/env python3
"""
SBC Engineering Brain - Standalone Element & Code Check Library
=================================================================
Pure, deterministic structural design checks aligned with:
- SBC 306 / AISC 360-16 LRFD (Steel Flexure w/ LTB, Shear, Compression, Base Plate)
- SBC 301 Ch.9 / ASCE 7-16 12.8 (Equivalent Lateral Force Seismic)
- SBC 303 / SBC 304 / ACI 318-19 (Footing Bearing, Punching & One-Way Shear)
"""
import math
from typing import Dict, Any, List, Tuple

E_STEEL_MPA = 200000.0


def _r(x: float, n: int = 3) -> float:
    return round(float(x), n)


# ---------------------------------------------------------------------------
# Section Properties (Welded / Built-up & Hollow)
# ---------------------------------------------------------------------------
def section_props_welded_i(h: float, bf: float, tf: float, tw: float) -> Dict[str, Any]:
    hw = h - 2.0 * tf
    A = 2.0 * bf * tf + hw * tw
    Ix = (bf * h ** 3 - (bf - tw) * hw ** 3) / 12.0
    Iy = (2.0 * tf * bf ** 3 + hw * tw ** 3) / 12.0
    Sx = Ix / (h / 2.0)
    Zx = bf * tf * (h - tf) + tw * (hw ** 2) / 4.0
    return {
        "name": f"I{int(h)}x{int(bf)}x{int(tf)}x{int(tw)}",
        "h": h, "bf": bf, "tf": tf, "tw": tw, "hw": hw,
        "A": A, "Ix": Ix, "Iy": Iy, "Sx": Sx, "Zx": Zx,
        "rx": math.sqrt(Ix / A), "ry": math.sqrt(Iy / A),
    }


def section_props_shs(b: float, t: float) -> Dict[str, Any]:
    bo = b - 2.0 * t
    A = b ** 2 - bo ** 2
    I = (b ** 4 - bo ** 4) / 12.0
    return {
        "name": f"SHS{int(b)}x{int(b)}x{int(t)}",
        "b": b, "t": t, "A": A, "Ix": I, "Iy": I,
        "Sx": I / (b / 2.0), "r": math.sqrt(I / A),
    }


# ---------------------------------------------------------------------------
# Steel Checks (SBC 306 / AISC 360-16 LRFD)
# ---------------------------------------------------------------------------
def check_steel_beam_flexure(sec: Dict[str, Any], Fy: float, Mu_kNm: float, Lb_m: float, Cb: float = 1.0) -> Dict[str, Any]:
    """AISC 360-16 F2: yielding (F2-1), inelastic LTB (F2-2), elastic LTB (F2-3)."""
    ho = sec["h"] - sec["tf"]
    Cw = sec["Iy"] * (ho ** 2) / 4.0
    J = (2.0 * sec["bf"] * (sec["tf"] ** 3) + sec["hw"] * (sec["tw"] ** 3)) / 3.0
    rts = math.sqrt(math.sqrt(sec["Iy"] * Cw) / sec["Sx"])
    Lp = 1.76 * sec["ry"] * math.sqrt(E_STEEL_MPA / Fy)
    jc_sxho = J / (sec["Sx"] * ho)
    term = 0.7 * Fy / E_STEEL_MPA
    Lr = 1.95 * rts * (E_STEEL_MPA / (0.7 * Fy)) * math.sqrt(
        jc_sxho + math.sqrt(jc_sxho ** 2 + 6.76 * (term ** 2))
    )
    Mp = Fy * sec["Zx"] / 1e6
    Lb_mm = Lb_m * 1000.0
    if Lb_mm <= Lp:
        Mn = Mp
        governs = "yielding (F2-1)"
    elif Lb_mm <= Lr:
        Mn = min(Mp, Cb * (Mp - (Mp - 0.7 * Fy * sec["Sx"] / 1e6) * ((Lb_mm - Lp) / (Lr - Lp))))
        governs = "inelastic LTB (F2-2)"
    else:
        sl = Lb_mm / rts
        Fcr = (Cb * (math.pi ** 2) * E_STEEL_MPA / (sl ** 2)) * math.sqrt(1.0 + 0.078 * jc_sxho * (sl ** 2))
        Mn = min(Mp, Fcr * sec["Sx"] / 1e6)
        governs = "elastic LTB (F2-3)"
    phi_Mn = 0.90 * Mn
    dc = Mu_kNm / phi_Mn
    return {
        "Lp_mm": _r(Lp, 1), "Lr_mm": _r(Lr, 1), "Lb_mm": _r(Lb_mm, 0),
        "Zx_mm3": _r(sec["Zx"], 0), "Mp_kNm": _r(Mp, 2),
        "phi_Mn_kNm": _r(phi_Mn, 2), "dc_ratio": _r(dc, 3),
        "status": "PASS" if Mu_kNm <= phi_Mn else "FAIL",
        "governs": governs,
    }


def check_steel_beam_shear(sec: Dict[str, Any], Fy: float, Vu_kN: float) -> Dict[str, Any]:
    """AISC 360-16 G2.1 web shear."""
    Aw = sec["h"] * sec["tw"]
    lim = 1.10 * math.sqrt(5.34 * E_STEEL_MPA / Fy)
    if sec["hw"] / sec["tw"] > lim:
        return {"Aw_mm2": _r(Aw, 0), "Vn_kN": 0.0, "phi_Vn_kN": 0.0, "dc_ratio": 999.0, "status": "OUT_OF_RANGE"}
    Vn = 0.6 * Fy * Aw / 1000.0
    phi_Vn = 0.90 * Vn
    return {
        "Aw_mm2": _r(Aw, 0), "Vn_kN": _r(Vn, 2), "phi_Vn_kN": _r(phi_Vn, 2),
        "dc_ratio": _r(Vu_kN / phi_Vn, 3),
        "status": "PASS" if Vu_kN <= phi_Vn else "FAIL",
    }


def check_steel_column_compression(A_mm2: float, r_mm: float, Fy: float, KL_m: float, Pu_kN: float) -> Dict[str, Any]:
    """AISC 360-16 E3 flexural buckling."""
    lam = (KL_m * 1000.0) / r_mm
    Fe = (math.pi ** 2) * E_STEEL_MPA / (lam ** 2)
    if Fy / Fe <= 2.25:
        Fcr = (0.658 ** (Fy / Fe)) * Fy
        branch = "inelastic (E3-2)"
    else:
        Fcr = 0.877 * Fe
        branch = "elastic (E3-3)"
    phi_Pn = 0.90 * Fcr * A_mm2 / 1000.0
    return {
        "KL_over_r": _r(lam, 1), "Fcr_MPa": _r(Fcr, 2), "branch": branch,
        "phi_Pn_kN": _r(phi_Pn, 2), "dc_ratio": _r(Pu_kN / phi_Pn, 3),
        "slenderness_ok": lam <= 200.0,
        "status": "PASS" if Pu_kN <= phi_Pn else "FAIL",
    }


def check_beam_deflection_udl(w_kN_m: float, L_m: float, Ix_mm4: float, limit_ratio: float = 250.0) -> Dict[str, Any]:
    L_mm = L_m * 1000.0
    delta = 5.0 * w_kN_m * (L_mm ** 4) / (384.0 * E_STEEL_MPA * Ix_mm4)
    lim = L_mm / limit_ratio
    return {"delta_mm": _r(delta, 1), "limit_mm": _r(lim, 1), "status": "PASS" if delta <= lim else "FAIL"}


# ---------------------------------------------------------------------------
# Seismic ELF (SBC 301 Ch.9 / ASCE 7-16 12.8)
# ---------------------------------------------------------------------------
def compute_seismic_elf(SDS: float, SD1: float, R: float, Ie: float, T_s: float, W_kN: float, TL: float = 6.0) -> Dict[str, Any]:
    Cs_max = (SD1 / (T_s * (R / Ie))) if T_s <= TL else (SD1 * TL / ((T_s ** 2) * (R / Ie)))
    Cs_base = SDS / (R / Ie)
    Cs_min = max(0.044 * SDS * Ie, 0.01)
    if Cs_base > Cs_max:
        Cs, gov = Cs_max, "T-based"
    elif Cs_base < Cs_min:
        Cs, gov = Cs_min, "floor"
    else:
        Cs, gov = Cs_base, "plateau"
    return {"Cs": round(Cs, 5), "V_kN": _r(Cs * W_kN, 2), "governs": gov}


# ---------------------------------------------------------------------------
# Foundations & Base Plates (SBC 303 / SBC 304 / AISC DG1)
# ---------------------------------------------------------------------------
def check_footing_bearing(P_service_kN: float, M_service_kNm: float, qa_kPa: float, thk_m: float = 0.6, gamma_c: float = 24.0) -> Dict[str, Any]:
    B = 0.80
    while B <= 12.0:
        A = B * B
        Wf = A * thk_m * gamma_c
        q_max = (P_service_kN + Wf) / A + (6.0 * M_service_kNm) / (B ** 3)
        q_min = (P_service_kN + Wf) / A - (6.0 * M_service_kNm) / (B ** 3)
        if q_max <= qa_kPa and q_min >= 0.0:
            return {"B_req_m": _r(B, 2), "A_req_m2": _r(A, 2), "q_max_kPa": _r(q_max, 1), "q_min_kPa": _r(q_min, 1), "status": "PASS"}
        B = round(B + 0.05, 2)
    return {"B_req_m": 12.0, "A_req_m2": 144.0, "q_max_kPa": 999.0, "q_min_kPa": 0.0, "status": "FAIL"}


def check_footing_punching(Pu_kN: float, B_m: float, c1_mm: float, c2_mm: float, d_mm: float, fc_mpa: float, phi: float = 0.75) -> Dict[str, Any]:
    qu = Pu_kN / (B_m ** 2)
    b1, b2 = c1_mm + d_mm, c2_mm + d_mm
    Vu = Pu_kN - qu * (b1 / 1000.0) * (b2 / 1000.0)
    bo = 2.0 * (b1 + b2)
    phi_Vc = phi * (0.33 * math.sqrt(fc_mpa)) * bo * d_mm / 1000.0
    return {"dc_ratio": _r(Vu / phi_Vc, 3), "status": "PASS" if Vu <= phi_Vc else "FAIL"}


def check_footing_oneway(Pu_kN: float, B_m: float, c_mm: float, d_mm: float, fc_mpa: float, phi: float = 0.75) -> Dict[str, Any]:
    qu = Pu_kN / (B_m ** 2)
    av = B_m / 2.0 - c_mm / 2000.0 - d_mm / 1000.0
    Vu = max(0.0, qu * av * B_m)
    phi_Vc = phi * (0.17 * math.sqrt(fc_mpa)) * (B_m * 1000.0) * d_mm / 1000.0
    return {"dc_ratio": _r(Vu / phi_Vc, 3), "status": "PASS" if Vu <= phi_Vc else "FAIL"}


def check_base_plate(Pu_kN: float, B_mm: float, N_mm: float, fc_mpa: float, Fy_mpa: float, d_col_mm: float, A2_over_A1: float = 1.0, Mu_kNm: float = 0.0, bf_col_mm: float | None = None) -> Dict[str, Any]:
    A1 = B_mm * N_mm
    phi_Pp = 0.65 * 0.85 * fc_mpa * A1 * min(math.sqrt(A2_over_A1), 2.0) / 1000.0
    if Mu_kNm > 0 and Pu_kN > 0:
        e_mm = (Mu_kNm * 1e6) / (Pu_kN * 1000.0)
        if e_mm > N_mm / 6.0 and N_mm - 2.0 * e_mm > 0:
            fp_max = (Pu_kN * 1000.0) / (B_mm * (N_mm - 2.0 * e_mm))
        else:
            fp_max = (Pu_kN * 1000.0 / A1) + (6.0 * Mu_kNm * 1e6 / (B_mm * (N_mm ** 2)))
    else:
        fp_max = Pu_kN * 1000.0 / A1
    m = (N_mm - 0.95 * d_col_mm) / 2.0
    l_gov = m
    if bf_col_mm is not None and Pu_kN > 0:
        n = (B_mm - 0.80 * bf_col_mm) / 2.0
        X = min(max((4.0 * d_col_mm * bf_col_mm / ((d_col_mm + bf_col_mm) ** 2)) * (Pu_kN / phi_Pp), 0.0), 1.0)
        lam = min(1.0, 2.0 * math.sqrt(X) / (1.0 + math.sqrt(max(1.0 - X, 0.0))))
        lam_n_prime = lam * (math.sqrt(d_col_mm * bf_col_mm) / 4.0)
        l_gov = max(m, n, lam_n_prime)
    tp_req = math.sqrt(2.0 * fp_max * (l_gov ** 2) / (0.90 * Fy_mpa))
    return {
        "fp_max_MPa": _r(fp_max, 3), "fp_MPa": _r(fp_max, 3),
        "phi_Pp_kN": _r(phi_Pp, 1), "tp_req_mm": _r(tp_req, 1),
        "status": "PASS" if (Pu_kN <= phi_Pp and fp_max <= 0.65 * 0.85 * fc_mpa * min(math.sqrt(A2_over_A1), 2.0)) else "FAIL",
    }


def check_anchor_bolts_uplift(uplift_kN: float, Mu_kNm: float, bolt_gauge_m: float, n_bolts: int, d_bolt_mm: float, Fnt_MPa: float) -> Dict[str, Any]:
    T_total = (uplift_kN / 2.0) + (Mu_kNm / bolt_gauge_m)
    T_per_bolt = T_total / n_bolts
    Ab = math.pi * (d_bolt_mm ** 2) / 4.0
    phi_Rn = 0.75 * Fnt_MPa * Ab / 1000.0
    return {
        "T_total_kN": _r(T_total, 1),
        "T_per_bolt_kN": _r(T_per_bolt, 1),
        "phi_Rn_bolt_kN": _r(phi_Rn, 1),
        "status": "PASS" if T_per_bolt <= phi_Rn else "FAIL",
    }
