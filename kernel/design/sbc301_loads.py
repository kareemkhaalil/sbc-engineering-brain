"""Deterministic SBC 301-18 / ASCE 7-16 Wind & Seismic (ELF) Load Calculators."""

from __future__ import annotations

import math
from typing import Any, Optional

_EXPOSURE_PARAMS: dict[str, tuple[float, float]] = {
    "B": (365.76, 7.0),
    "C": (274.32, 9.5),
    "D": (213.36, 11.5),
}


def compute_kz(z_m: float, exposure: str) -> float:
    """ASCE 7-16 Table 26.10-1 velocity pressure exposure coefficient Kz."""
    exp = str(exposure).upper()
    if exp not in _EXPOSURE_PARAMS:
        raise ValueError(f"Invalid exposure category '{exposure}'. Must be one of B, C, D.")
    zg, alpha = _EXPOSURE_PARAMS[exp]
    zz = max(float(z_m), 4.6)
    return 2.01 * (zz / zg) ** (2.0 / alpha)


def compute_wind_qz(
    V_ms: float,
    z_m: float,
    exposure: str,
    Kzt: float = 1.0,
    Kd: float = 0.85,
    Ke: float = 1.0,
) -> dict[str, Any]:
    """SBC 301-18 / ASCE 7-16 Eq. 26.10-1: qz = 0.613 Kz Kzt Kd Ke V^2 (Pa -> kPa)."""
    k_val = compute_kz(z_m, exposure)
    q_pa = 0.613 * k_val * float(Kzt) * float(Kd) * float(Ke) * (float(V_ms) ** 2)
    return {
        "Kz": round(k_val, 3),
        "qz_kPa": round(q_pa / 1000.0, 3),
        "z_m": float(z_m),
        "exposure": str(exposure).upper(),
        "V_ms": float(V_ms),
    }


def compute_wind_wall_pressure(
    qz_kPa: float,
    G: float,
    Cp: float,
    GCpi: float = 0.18,
    qi_kPa: Optional[float] = None,
) -> dict[str, Any]:
    """ASCE 7-16 Eq. 27.3-1: governing sign of +/-GCpi for windward (Cp>=0 -> -GCpi) and leeward (Cp<0 -> +GCpi)."""
    qi = float(qz_kPa) if qi_kPa is None else float(qi_kPa)
    signed_gcpi = -float(GCpi) if float(Cp) >= 0.0 else float(GCpi)
    p_kpa = float(qz_kPa) * float(G) * float(Cp) - qi * signed_gcpi
    return {
        "G": float(G),
        "Cp": float(Cp),
        "GCpi": signed_gcpi,
        "p_kPa": round(p_kpa, 3),
    }


def approx_fundamental_period(h_n_m: float, system: str = "steel_mrf") -> float:
    """ASCE 7-16 Table 12.8-2 approximate fundamental period Ta = Ct * h_n^x."""
    ct, x = (0.048, 0.75) if system == "steel_mrf" else (0.0466, 0.9)
    return ct * (float(h_n_m) ** x)


def compute_seismic_elf(
    SDS: float,
    SD1: float,
    R: float,
    Ie: float,
    T_s: float,
    W_kN: float,
    TL: float = 6.0,
) -> dict[str, Any]:
    """SBC 301-18 / ASCE 7-16 Section 12.8 Equivalent Lateral Force (ELF) base shear."""
    sds, sd1, r_fac, ie, t_sec, w_kn, tl = (
        float(SDS), float(SD1), float(R), float(Ie), float(T_s), float(W_kN), float(TL)
    )
    cs1 = sds / (r_fac / ie)
    cs2 = sd1 / (t_sec * r_fac / ie) if t_sec <= tl else sd1 * tl / ((t_sec ** 2) * r_fac / ie)
    cs_min = max(0.044 * sds * ie, 0.01)
    cs = max(min(cs1, cs2), cs_min)
    v_kn = cs * w_kn
    return {
        "Cs_base": round(cs1, 4),
        "Cs_period": round(cs2, 4),
        "Cs_min": round(cs_min, 4),
        "Cs": round(cs, 4),
        "governs": "T-based" if (cs == cs2 and cs2 < cs1) else "SDS-based",
        "V_kN": round(v_kn, 1),
    }
