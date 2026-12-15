"""General SBC 304-18 / ACI 318-14 Reinforced Concrete beam (flexure/shear/torsion) & column (P-Mx-My) checker."""

from __future__ import annotations

import math
from pydantic import BaseModel, Field

from kernel.ir.schema import StructModel
from kernel.solver.dual_solver import SolverResults


class RCBeamCheckResult(BaseModel):
    member_id: str
    b_mm: float
    h_mm: float
    d_mm: float
    Mu_kNm: float
    Vu_kN: float
    Tu_kNm: float
    As_req_mm2: float
    As_min_mm2: float
    phi_Vc_kN: float
    phi_Tth_kNm: float
    torsion_design_required: bool
    shear_dc: float
    passed: bool
    notes: list[str] = Field(default_factory=list)


class RCColumnCheckResult(BaseModel):
    member_id: str
    b_mm: float
    h_mm: float
    Pu_kN: float
    Mux_kNm: float
    Muy_kNm: float
    phi_Pn_max_kN: float
    phi_Mnx_at_Pu_kNm: float
    phi_Mny_at_Pu_kNm: float
    biaxial_dc: float
    passed: bool
    notes: list[str] = Field(default_factory=list)


def _beta1(fc_mpa: float) -> float:
    return min(0.85, max(0.65, 0.85 - 0.05 * (fc_mpa - 28.0) / 7.0))


def check_rc_beam(
    member_id: str,
    b_mm: float,
    h_mm: float,
    cover_mm: float,
    fc_mpa: float,
    fy_mpa: float,
    Mu_kNm: float,
    Vu_kN: float,
    Tu_kNm: float = 0.0,
) -> RCBeamCheckResult:
    d_mm = max(h_mm - cover_mm - 20.0, 0.75 * h_mm)
    notes: list[str] = []

    # 1. Flexure (ACI 318-14 / SBC 304-18 22.2)
    phi_b = 0.90
    mn_req = abs(Mu_kNm) * 1e6 / phi_b
    k = fy_mpa ** 2 / (1.7 * fc_mpa * b_mm)
    disc = (fy_mpa * d_mm) ** 2 - 4.0 * k * mn_req
    if disc < 0:
        As_req = 0.04 * b_mm * d_mm
        notes.append("Section singly-reinforced flexural capacity exceeded; compression steel or deeper section required.")
        flex_ok = False
    else:
        As_req = (fy_mpa * d_mm - math.sqrt(disc)) / (2.0 * k)
        a = As_req * fy_mpa / (0.85 * fc_mpa * b_mm)
        c = a / _beta1(fc_mpa)
        eps_t = 0.003 * (d_mm - c) / max(c, 1e-3)
        flex_ok = eps_t >= 0.005
        if not flex_ok:
            notes.append(f"Not tension-controlled (eps_t={eps_t:.4f} < 0.005).")

    As_min = max(0.25 * math.sqrt(fc_mpa) / fy_mpa, 1.4 / fy_mpa) * b_mm * d_mm

    # 2. One-way shear (22.5.5.1 + 9.6.3.3)
    Vc = 0.17 * math.sqrt(fc_mpa) * b_mm * d_mm / 1000.0
    phi_Vc = 0.75 * Vc
    phi_Vn_max = 0.75 * (Vc + 0.66 * math.sqrt(fc_mpa) * b_mm * d_mm / 1000.0)
    shear_dc = abs(Vu_kN) / max(phi_Vn_max, 1e-6)
    shear_ok = shear_dc <= 1.0

    # 3. Torsion threshold (22.7.1 / 22.7.4)
    Acp = b_mm * h_mm
    pcp = 2.0 * (b_mm + h_mm)
    T_th = 0.083 * math.sqrt(fc_mpa) * (Acp ** 2 / pcp) / 1e6
    phi_Tth = 0.75 * T_th
    torsion_req = abs(Tu_kNm) > phi_Tth
    if torsion_req:
        notes.append(
            f"Torsion Tu={abs(Tu_kNm):.2f} kNm > phi*Tth={phi_Tth:.2f} kNm: closed stirrups & longitudinal torsion steel required (SBC 304-18 22.7)."
        )

    return RCBeamCheckResult(
        member_id=member_id,
        b_mm=b_mm,
        h_mm=h_mm,
        d_mm=round(d_mm, 1),
        Mu_kNm=round(Mu_kNm, 2),
        Vu_kN=round(Vu_kN, 2),
        Tu_kNm=round(Tu_kNm, 2),
        As_req_mm2=round(max(As_req, As_min), 1),
        As_min_mm2=round(As_min, 1),
        phi_Vc_kN=round(phi_Vc, 2),
        phi_Tth_kNm=round(phi_Tth, 2),
        torsion_design_required=torsion_req,
        shear_dc=round(shear_dc, 3),
        passed=flex_ok and shear_ok,
        notes=notes,
    )


def _column_pm_capacity_at_pu(
    b_mm: float,
    h_mm: float,
    cover_mm: float,
    fc_mpa: float,
    fy_mpa: float,
    Ast_mm2: float,
    Pu_kN: float,
) -> tuple[float, float]:
    """Build exact strain-compatibility P-M interaction curve (two-layer steel) and interpolate phi*Mn at Pu."""
    Ag = b_mm * h_mm
    Po = 0.85 * fc_mpa * (Ag - Ast_mm2) + fy_mpa * Ast_mm2
    phi_Pn_max = 0.65 * 0.80 * Po / 1000.0

    d = h_mm - cover_mm - 16.0
    dp = cover_mm + 16.0
    As_each = 0.5 * Ast_mm2
    b1 = _beta1(fc_mpa)
    Es = 200000.0
    ey = fy_mpa / Es

    # Sweep neutral axis depth c from very large (pure compression) to very small (pure tension)
    pts: list[tuple[float, float]] = [(phi_Pn_max, 0.0)]
    for k_c in [3.0, 2.0, 1.5, 1.2, 1.0, 0.85, 0.70, 0.60, 0.50, 0.42, 0.35, 0.28, 0.22, 0.16, 0.10]:
        c = k_c * d
        a = min(b1 * c, h_mm)
        Cc = 0.85 * fc_mpa * b_mm * a
        es_comp = 0.003 * (c - dp) / c
        es_tens = 0.003 * (d - c) / c  # positive = tension
        fs_comp = max(-fy_mpa, min(fy_mpa, es_comp * Es))
        fs_tens = max(-fy_mpa, min(fy_mpa, es_tens * Es))
        Fs_comp = As_each * (fs_comp - (0.85 * fc_mpa if a > dp else 0.0))
        Fs_tens = As_each * fs_tens
        Pn = (Cc + Fs_comp + Fs_tens) / 1000.0
        Mn = (
            Cc * (h_mm / 2.0 - a / 2.0)
            + Fs_comp * (h_mm / 2.0 - dp)
            + Fs_tens * (d - h_mm / 2.0)
        ) / 1e6

        if es_tens <= ey:
            phi = 0.65
        elif es_tens >= 0.005:
            phi = 0.90
        else:
            phi = 0.65 + 0.25 * (es_tens - ey) / max(0.005 - ey, 1e-4)

        phi_Pn = min(phi * Pn, phi_Pn_max)
        phi_Mn = max(0.0, phi * Mn)
        pts.append((phi_Pn, phi_Mn))

    # Interpolate phi_Mn at Pu_kN
    pts.sort(key=lambda p: p[0], reverse=True)
    if Pu_kN >= phi_Pn_max:
        return phi_Pn_max, 0.0
    for i in range(len(pts) - 1):
        p0, m0 = pts[i]
        p1, m1 = pts[i + 1]
        if p0 >= Pu_kN >= p1:
            t = (p0 - Pu_kN) / max(p0 - p1, 1e-6)
            return phi_Pn_max, max(m0 + t * (m1 - m0), 1e-3)
    return phi_Pn_max, max(pts[-1][1], 1e-3)


def check_rc_column(
    member_id: str,
    b_mm: float,
    h_mm: float,
    cover_mm: float,
    fc_mpa: float,
    fy_mpa: float,
    Pu_kN: float,
    Mux_kNm: float,
    Muy_kNm: float,
    rho: float = 0.015,
) -> RCColumnCheckResult:
    Ast_mm2 = rho * b_mm * h_mm
    phi_Pn_max, phi_Mnx = _column_pm_capacity_at_pu(b_mm, h_mm, cover_mm, fc_mpa, fy_mpa, Ast_mm2, Pu_kN)
    _, phi_Mny = _column_pm_capacity_at_pu(h_mm, b_mm, cover_mm, fc_mpa, fy_mpa, Ast_mm2, Pu_kN)

    notes: list[str] = []
    if Pu_kN > phi_Pn_max:
        biaxial_dc = Pu_kN / max(phi_Pn_max, 1e-6) + 1.0
        notes.append(f"Axial overload: Pu={Pu_kN:.1f} kN > phi*Pn,max={phi_Pn_max:.1f} kN.")
    else:
        alpha = 1.15  # Bresler load contour exponent
        biaxial_dc = ((abs(Mux_kNm) / max(phi_Mnx, 1e-3)) ** alpha + (abs(Muy_kNm) / max(phi_Mny, 1e-3)) ** alpha) ** (1.0 / alpha)
        if biaxial_dc > 1.0:
            notes.append(f"Biaxial P-Mx-My interaction failure (Bresler D/C={biaxial_dc:.3f} > 1.0).")

    return RCColumnCheckResult(
        member_id=member_id,
        b_mm=b_mm,
        h_mm=h_mm,
        Pu_kN=round(Pu_kN, 2),
        Mux_kNm=round(Mux_kNm, 2),
        Muy_kNm=round(Muy_kNm, 2),
        phi_Pn_max_kN=round(phi_Pn_max, 2),
        phi_Mnx_at_Pu_kNm=round(phi_Mnx, 2),
        phi_Mny_at_Pu_kNm=round(phi_Mny, 2),
        biaxial_dc=round(biaxial_dc, 3),
        passed=(Pu_kN <= phi_Pn_max) and (biaxial_dc <= 1.0),
        notes=notes,
    )


def check_rc_model(
    model: StructModel,
    solver_res: SolverResults,
    col_rho: float = 0.015,
) -> tuple[list[RCBeamCheckResult], list[RCColumnCheckResult]]:
    """Check all RC beams and columns in a StructModel."""
    beam_res: list[RCBeamCheckResult] = []
    col_res: list[RCColumnCheckResult] = []
    fy_rebar = next((m.Fy_MPa for m in model.materials.values() if m.kind == "REBAR" and m.Fy_MPa), 420.0)

    for mid, m in model.members.items():
        mat = model.materials[m.material_id]
        if mat.kind != "CONCRETE":
            continue
        sec = model.sections[m.section_id]
        b_mm = sec.width_mm or 300.0
        h_mm = sec.depth_mm or 600.0
        cover_mm = sec.cover_mm or 40.0
        fc_mpa = mat.fc_MPa or 30.0
        ev = solver_res.member_envelopes_strength.get(mid, {})

        if m.role == "COLUMN":
            col_res.append(
                check_rc_column(
                    member_id=mid,
                    b_mm=b_mm,
                    h_mm=h_mm,
                    cover_mm=cover_mm,
                    fc_mpa=fc_mpa,
                    fy_mpa=fy_rebar,
                    Pu_kN=ev.get("P_comp_kN", 0.0),
                    Mux_kNm=ev.get("My_max_kNm", 0.0),
                    Muy_kNm=ev.get("Mz_max_kNm", 0.0),
                    rho=col_rho,
                )
            )
        else:
            beam_res.append(
                check_rc_beam(
                    member_id=mid,
                    b_mm=b_mm,
                    h_mm=h_mm,
                    cover_mm=cover_mm,
                    fc_mpa=fc_mpa,
                    fy_mpa=fy_rebar,
                    Mu_kNm=ev.get("My_max_kNm", 0.0),
                    Vu_kN=max(ev.get("Vy_max_kN", 0.0), ev.get("Vz_max_kN", 0.0)),
                    Tu_kNm=ev.get("T_max_kNm", 0.0),
                )
            )
    return beam_res, col_res


# ── Standalone Component Checkers (SBC 304-18 / ACI 318-14) ───────────────────

def check_rc_beam_flexure_component(
    b_mm: float, d_mm: float, fc_MPa: float, fy_MPa: float, Mu_kNm: float, phi: float = 0.90
) -> dict[str, float | bool | str]:
    """SBC 304-18 / ACI 318-14 22.2 singly-reinforced rectangular beam flexure & 9.6.1.2 As,min."""
    b, d, fc, fy, mu = float(b_mm), float(d_mm), float(fc_MPa), float(fy_MPa), float(Mu_kNm)
    mn_req = mu * 1e6 / phi
    k = fy ** 2 / (1.7 * fc * b)
    disc = (fy * d) ** 2 - 4.0 * k * mn_req
    if disc < 0:
        raise ValueError("Section inadequate for singly reinforced design.")
    as_req = (fy * d - math.sqrt(disc)) / (2.0 * k)
    a = as_req * fy / (0.85 * fc * b)
    c = a / _beta1(fc)
    et = 0.003 * (d - c) / c
    as_min = max(0.25 * math.sqrt(fc) / fy, 1.4 / fy) * b * d
    as_des = max(as_req, as_min)
    a2 = as_des * fy / (0.85 * fc * b)
    phi_mn = phi * as_des * fy * (d - a2 / 2.0) / 1e6
    return {
        "As_req_mm2": round(as_req, 0), "As_min_mm2": round(as_min, 0),
        "As_design_mm2": round(as_des, 0), "rho": round(as_des / (b * d), 5),
        "a_mm": round(a, 1), "c_mm": round(c, 1), "eps_t": round(et, 4),
        "tension_controlled": et >= 0.005, "phi_Mn_kNm": round(phi_mn, 1),
        "status": "PASS" if phi_mn >= mu - 0.5 else "FAIL",
    }


def check_rc_beam_shear_component(
    b_mm: float, d_mm: float, fc_MPa: float, fy_MPa: float, Vu_kN: float, phi: float = 0.75
) -> dict[str, float | str]:
    """SBC 304-18 / ACI 318-14 22.5.5.1 Vc + 9.6.3.3 minimum stirrups."""
    b, d, fc, fy, vu = float(b_mm), float(d_mm), float(fc_MPa), float(fy_MPa), float(Vu_kN)
    vc = 0.17 * math.sqrt(fc) * b * d / 1000.0
    vs_req = max(vu / phi - vc, 0.0)
    avs_req = vs_req * 1000.0 / (fy * d)
    avs_min = max(0.062 * math.sqrt(fc) * b / fy, 0.35 * b / fy)
    avs = max(avs_req, avs_min)
    return {
        "Vc_kN": round(vc, 1), "Vs_req_kN": round(vs_req, 1),
        "Av_over_s_req": round(avs_req, 4), "Av_over_s_min": round(avs_min, 4),
        "Av_over_s": round(avs, 4), "governs": "strength" if avs_req >= avs_min else "minimum",
    }


def check_rc_column_axial_component(
    Ag_mm2: float, Ast_mm2: float, fc_MPa: float, fy_MPa: float, phi: float = 0.65
) -> dict[str, float | bool]:
    """SBC 304-18 / ACI 318-14 22.4.2.1 tied column concentric axial capacity 0.80*Po."""
    ag, ast, fc, fy = float(Ag_mm2), float(Ast_mm2), float(fc_MPa), float(fy_MPa)
    po = 0.85 * fc * (ag - ast) + fy * ast
    phi_pn = phi * 0.80 * po / 1000.0
    rho = ast / ag
    return {
        "Po_kN": round(po / 1000.0, 1), "phi_Pn_max_kN": round(phi_pn, 1),
        "rho": round(rho, 4), "rho_ok": (0.01 <= rho <= 0.08),
    }
