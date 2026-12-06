"""General AISC 360-16 / SBC 306-18 steel member & DesignGroup checker."""

from __future__ import annotations

import math
from pydantic import BaseModel, Field

from kernel.ir.schema import DesignGroup, MaterialSpec, Member1D, SectionSpec, StructModel
from kernel.solver.dual_solver import SolverResults


class SteelCheckResult(BaseModel):
    target_id: str
    is_group: bool
    role: str
    section_id: str
    length_m: float
    phi_Pn_comp_kN: float
    phi_Pn_tens_kN: float
    phi_Mnx_kNm: float
    phi_Mny_kNm: float
    phi_Vn_kN: float
    Pu_comp_kN: float
    Pu_tens_kN: float
    Mux_kNm: float
    Muy_kNm: float
    Vu_kN: float
    dc_axial: float
    dc_shear: float
    dc_interaction_h1: float
    h1_eq: str
    delta_mm: float
    delta_limit_mm: float
    serviceability_passed: bool
    governing_dc: float
    passed: bool
    notes: list[str] = Field(default_factory=list)


def _check_single_steel_entity(
    target_id: str,
    is_group: bool,
    role: str,
    sec: SectionSpec,
    mat: MaterialSpec,
    L_phys_m: float,
    Lb_m: float,
    Lcx_m: float,
    Lcy_m: float,
    Cb: float,
    deflection_ratio: int,
    str_env: dict[str, float],
    srv_env: dict[str, float],
) -> SteelCheckResult:
    E = mat.E_MPa
    Fy = mat.Fy_MPa or 275.0
    notes: list[str] = []

    d = sec.depth_mm or 300.0
    bf = sec.width_mm or 200.0
    tf = sec.tf_mm or 10.0
    tw = sec.tw_mm or 8.0
    A = sec.A_mm2 or (d * bf)
    Ix = sec.Ix_mm4 or (bf * d ** 3 / 12.0)
    Iy = sec.Iy_mm4 or (d * bf ** 3 / 12.0)
    Sx = sec.Wx_mm3 or (Ix / (d / 2.0))
    Sy = sec.Wy_mm3 or (Iy / (bf / 2.0))
    Zx = sec.Zx_mm3 or (1.12 * Sx)
    Zy = sec.Zy_mm3 or (1.50 * Sy)
    rx = sec.rx_mm or math.sqrt(Ix / A)
    ry = sec.ry_mm or math.sqrt(Iy / A)
    J = sec.J_mm4 or max(min(Ix, Iy) * 0.02, 1e3)
    Cw = sec.Cw_mm6 or (Iy * (d - tf) ** 2 / 4.0)

    # 1. Tension (Ch. D)
    phi_Pn_tens = 0.90 * Fy * A / 1000.0

    # 2. Compression (Ch. E + E7 slender element reduction)
    slend = max(Lcx_m * 1000.0 / rx, Lcy_m * 1000.0 / ry)
    Fe = (math.pi ** 2 * E) / max(slend ** 2, 1.0)
    if Fy / Fe <= 2.25:
        Fcr = (0.658 ** (Fy / Fe)) * Fy
    else:
        Fcr = 0.877 * Fe

    Ae = A
    if sec.shape_type == "ANGLE":
        # AISC E7.1 unstiffened single-angle leg slenderness: b/t vs 0.45*sqrt(E/Fy)
        bt = d / tw
        lam_r = 0.45 * math.sqrt(E / Fy)
        if bt > lam_r:
            c1, c2 = 0.22, 1.49
            Fel = ((c2 * lam_r / bt) ** 2) * Fy
            be = d * (1.0 - c1 * math.sqrt(Fel / Fcr)) * math.sqrt(Fel / Fcr)
            Ae = max(0.3 * A, A - 2.0 * max(d - be, 0.0) * tw)
            notes.append(f"AISC E7 slender angle reduction applied (b/t={bt:.1f} > {lam_r:.1f}, Ae/A={Ae/A:.2f}).")

    phi_Pn_comp = 0.90 * Fcr * Ae / 1000.0

    # 3. Flexure Major Axis (Ch. F: F2 + F3 FLB)
    Mp_x = Fy * Zx / 1e6
    rts = sec.rts_mm or math.sqrt(math.sqrt(Iy * Cw) / Sx)
    Lp = 1.76 * ry * math.sqrt(E / Fy)
    ho = max(d - tf, 1.0)
    jc_sxho = J / (Sx * ho)
    term = 0.7 * Fy / E
    Lr = 1.95 * rts * (E / (0.7 * Fy)) * math.sqrt(jc_sxho + math.sqrt(jc_sxho ** 2 + 6.76 * term ** 2))
    Lb_mm = Lb_m * 1000.0
    if Lb_mm <= Lp:
        Mn_ltb = Mp_x
    elif Lb_mm <= Lr:
        Mn_ltb = min(Mp_x, Cb * (Mp_x - (Mp_x - 0.7 * Fy * Sx / 1e6) * ((Lb_mm - Lp) / max(Lr - Lp, 1.0))))
    else:
        sl_ltb = Lb_mm / max(rts, 1.0)
        Fcr_ltb = (Cb * math.pi ** 2 * E / (sl_ltb ** 2)) * math.sqrt(1.0 + 0.078 * jc_sxho * (sl_ltb ** 2))
        Mn_ltb = min(Mp_x, Fcr_ltb * Sx / 1e6)

    # Flange local buckling (F3)
    Mn_flb = Mp_x
    if sec.shape_type == "I_WIDE_FLANGE":
        lam_f = bf / (2.0 * tf)
        lam_pf = 0.38 * math.sqrt(E / Fy)
        lam_rf = 1.00 * math.sqrt(E / Fy)
        if lam_f > lam_pf:
            Mn_flb = Mp_x - (Mp_x - 0.7 * Fy * Sx / 1e6) * min(1.0, (lam_f - lam_pf) / max(lam_rf - lam_pf, 1e-3))
            notes.append(f"AISC F3 flange local buckling checked (lam_f={lam_f:.2f} > {lam_pf:.2f}).")

    phi_Mnx = 0.90 * min(Mn_ltb, Mn_flb)

    # 4. Flexure Minor Axis (F6)
    Mn_y = min(Fy * Zy / 1e6, 1.6 * Fy * Sy / 1e6)
    phi_Mny = 0.90 * Mn_y

    # 5. Shear (Ch. G: Aw = d*tw)
    Aw = sec.Avz_mm2 or (d * tw)
    hw_tw = max(d - 2.0 * tf, 0.0) / tw
    if sec.kind == "STEEL_BUILTUP":
        phi_v = 0.90
        lim_v = 1.10 * math.sqrt(5.34 * E / Fy)
        Cv = 1.0 if hw_tw <= lim_v else (lim_v / hw_tw)
    else:
        lim_v = 2.24 * math.sqrt(E / Fy)
        phi_v = 1.00 if (sec.shape_type == "I_WIDE_FLANGE" and hw_tw <= lim_v) else 0.90
        Cv = 1.0 if hw_tw <= lim_v else min(1.0, 1.10 * math.sqrt(5.0 * E / Fy) / hw_tw)
    phi_Vn = phi_v * 0.6 * Fy * Aw * Cv / 1000.0

    # 6. Biaxial Interaction (Ch. H: H1-1a & H1-1b)
    Pu_c = str_env.get("P_comp_kN", 0.0)
    Pu_t = str_env.get("P_tens_kN", 0.0)
    # In Pynite/OpenSees local coords, bending about strong axis (local y) is My, weak axis (local z) is Mz
    Mux = str_env.get("My_max_kNm", 0.0)
    Muy = str_env.get("Mz_max_kNm", 0.0)
    Vu = max(str_env.get("Vy_max_kN", 0.0), str_env.get("Vz_max_kN", 0.0))

    if Pu_c >= Pu_t:
        Pr_Pc = Pu_c / max(phi_Pn_comp, 1e-6)
    else:
        Pr_Pc = Pu_t / max(phi_Pn_tens, 1e-6)

    moment_sum = (Mux / max(phi_Mnx, 1e-6)) + (Muy / max(phi_Mny, 1e-6))
    if Pr_Pc >= 0.2:
        dc_h1 = Pr_Pc + (8.0 / 9.0) * moment_sum
        h1_eq = "H1-1a"
    else:
        dc_h1 = (Pr_Pc / 2.0) + moment_sum
        h1_eq = "H1-1b"

    dc_shear = Vu / max(phi_Vn, 1e-6)

    # 7. Serviceability
    delta_mm = srv_env.get("delta_max_mm", 0.0)
    delta_limit = (L_phys_m * 1000.0) / max(deflection_ratio, 1)
    srv_ok = delta_mm <= delta_limit

    gov_dc = max(dc_h1, dc_shear)
    passed = (gov_dc <= 1.0) and srv_ok

    return SteelCheckResult(
        target_id=target_id,
        is_group=is_group,
        role=role,
        section_id=sec.id,
        length_m=round(L_phys_m, 3),
        phi_Pn_comp_kN=round(phi_Pn_comp, 2),
        phi_Pn_tens_kN=round(phi_Pn_tens, 2),
        phi_Mnx_kNm=round(phi_Mnx, 2),
        phi_Mny_kNm=round(phi_Mny, 2),
        phi_Vn_kN=round(phi_Vn, 2),
        Pu_comp_kN=round(Pu_c, 2),
        Pu_tens_kN=round(Pu_t, 2),
        Mux_kNm=round(Mux, 2),
        Muy_kNm=round(Muy, 2),
        Vu_kN=round(Vu, 2),
        dc_axial=round(Pr_Pc, 3),
        dc_shear=round(dc_shear, 3),
        dc_interaction_h1=round(dc_h1, 3),
        h1_eq=h1_eq,
        delta_mm=round(delta_mm, 2),
        delta_limit_mm=round(delta_limit, 2),
        serviceability_passed=srv_ok,
        governing_dc=round(gov_dc, 3),
        passed=passed,
        notes=notes,
    )


def check_steel_model(model: StructModel, solver_res: SolverResults) -> list[SteelCheckResult]:
    """Check all steel DesignGroups and ungrouped steel Member1Ds against AISC 360-16."""
    results: list[SteelCheckResult] = []
    grouped_members: set[str] = set()

    for gid, dg in model.design_groups.items():
        first_m = model.members[dg.member_ids[0]]
        mat = model.materials[first_m.material_id]
        if mat.kind != "STEEL":
            continue
        grouped_members.update(dg.member_ids)
        sec = model.sections[first_m.section_id]
        total_L = sum(model.member_length_m(mid) for mid in dg.member_ids)
        Lb = dg.Lb_top_m or dg.Lb_bottom_m or total_L
        Lcx = (dg.Lcx_m or total_L) * (dg.Kx or 1.0)
        Lcy = (dg.Lcy_m or total_L) * (dg.Ky or 1.0)
        results.append(
            _check_single_steel_entity(
                target_id=gid,
                is_group=True,
                role=dg.role,
                sec=sec,
                mat=mat,
                L_phys_m=total_L,
                Lb_m=Lb,
                Lcx_m=Lcx,
                Lcy_m=Lcy,
                Cb=dg.Cb or 1.0,
                deflection_ratio=dg.deflection_limit_ratio or 250,
                str_env=solver_res.group_envelopes_strength.get(gid, {}),
                srv_env=solver_res.group_envelopes_service.get(gid, {}),
            )
        )

    for mid, m in model.members.items():
        if mid in grouped_members:
            continue
        mat = model.materials[m.material_id]
        if mat.kind != "STEEL":
            continue
        sec = model.sections[m.section_id]
        L_m = model.member_length_m(mid)
        Lb = m.Lb_top_m or m.Lb_bottom_m or m.unbraced_length_m or L_m
        Lcx = (m.Lcx_m or L_m) * (m.Kx or 1.0)
        Lcy = (m.Lcy_m or L_m) * (m.Ky or 1.0)
        results.append(
            _check_single_steel_entity(
                target_id=mid,
                is_group=False,
                role=m.role,
                sec=sec,
                mat=mat,
                L_phys_m=L_m,
                Lb_m=Lb,
                Lcx_m=Lcx,
                Lcy_m=Lcy,
                Cb=m.Cb or 1.0,
                deflection_ratio=250,
                str_env=solver_res.member_envelopes_strength.get(mid, {}),
                srv_env=solver_res.member_envelopes_service.get(mid, {}),
            )
        )
    return results
