"""Level 2 cases: complete element design (16 cases)."""
import math
import refmath as R
from cases_l1 import mk, SBC, SRC

SBC.update({
    "steel_beam_full": "SBC 306 (steel) - clauses TO_VERIFY; aligned with AISC 360-16 F2/G2 + serviceability",
    "steel_column_full": "SBC 306 (steel) - clause TO_VERIFY; aligned with AISC 360-16 E3",
    "footing_full": "SBC 303 Ch.4 + SBC 304-18 (ACI 318-14) - clauses TO_VERIFY; two-way & one-way shear",
    "base_plate": "SBC 306 (steel) - clause TO_VERIFY; aligned with AISC Design Guide 1 + AISC 360-16 J3",
    "rc_beam_full": "SBC 304-18 (RC) - clauses TO_VERIFY; aligned with ACI 318-14 9.6 / 22.5",
    "rc_column_full": "SBC 304-18 (RC) - clauses TO_VERIFY; aligned with ACI 318-14 10.6 / 22.4",
})
SRC.update({
    "steel_beam_full": "AISC 360-16 F2 + G2, serviceability deflection 5 w_serv L^4/(384EI) - scripts/refmath.py",
    "steel_column_full": "AISC 360-16 E3, lightest section passing phi Pn >= Pu - scripts/refmath.py",
    "footing_full": "SBC 304-18 / ACI 318-14 22.6.5.2 (two-way) and 22.5.5.1 (one-way) shear, phi = 0.75 - scripts/refmath.py",
    "base_plate": "AISC DG1 bearing (phi_c 0.65, rectangular stress block Y=N-2e) + AISC 360-16 J3 bolts",
    "rc_beam_full": "SBC 304-18 / ACI 318-14 22.2 flexure + 22.5.5.1 Vc + 9.6.3.3 minimum stirrups",
    "rc_column_full": "SBC 304-18 / ACI 318-14 22.4.2.1 (phi Pn,max) with rho limits 10.6.1.1",
})

I_CANDS = [(300, 150, 8, 6), (350, 170, 10, 6), (400, 180, 10, 8), (450, 190, 12, 8),
           (500, 200, 12, 10), (550, 220, 14, 10), (600, 250, 16, 10), (650, 260, 16, 12)]
SHS_CANDS = [(150, 6), (160, 8), (180, 8), (200, 8), (200, 10), (220, 10), (250, 10),
             (250, 12), (300, 12)]


def pick_beam(fy, L, w_factored, w_service, Lb, limit=250.0):
    rows = []
    for dims in I_CANDS:
        sec = R.isec(*dims)
        Mu = R.moment_udl(w_factored, L)
        Vu = w_factored * L / 2.0
        f = R.aisc_f2_flexure(sec, fy, Mu, Lb)
        try:
            s = R.aisc_g2_shear(sec, fy, Vu)
        except ValueError:
            s = {"status": "OUT_OF_RANGE", "dc_ratio": None,
                 "note": "h/tw beyond Cv=1.0 range; excluded from this case set"}
        d = R.deflection_udl(w_service, L, sec["Ix"], limit)
        ok = (f["status"] == "PASS" and s["status"] == "PASS" and d["status"] == "PASS")
        rows.append(dict(sec=sec, flex=f, shear=s, defl=d, ok=ok, Mu=Mu, Vu=Vu))
    passing = [r for r in rows if r["ok"]]
    if not passing:
        raise ValueError("no candidate passes")
    best = min(passing, key=lambda r: r["sec"]["A"])
    return best, rows


def pick_column(fy, L, K, Pu):
    rows = []
    for b, t in SHS_CANDS:
        sec = R.shs(b, t)
        f = R.aisc_e3_compression(sec["A"], sec["r"], fy, K * L, Pu)
        rows.append(dict(sec=sec, f=f, ok=f["status"] == "PASS" and f["slenderness_ok"]))
    passing = [r for r in rows if r["ok"]]
    if not passing:
        raise ValueError("no candidate passes")
    return min(passing, key=lambda r: r["sec"]["A"]), rows


def build():
    out = []

    # ------------------------------------------- L2 steel beam full (3)
    specs = [
        ("L2_steel_beam_full_001", 275, 7.0, 22.0, round(22.0 / 1.4, 2), 2.5, 250,
         "Select the lightest welded I-section for a simply supported floor beam: span 7.0 m, factored UDL 22.0 kN/m (service 15.71 kN/m), braced at 2.5 m, deflection limit L/250."),
        ("L2_steel_beam_full_002", 355, 9.0, 30.0, round(30.0 / 1.4, 2), 3.0, 250,
         "Select the lightest welded I-section: span 9.0 m, factored UDL 30.0 kN/m (service 21.43 kN/m), S355, braced at 3.0 m, L/250."),
        ("L2_steel_beam_full_003", 275, 10.0, 14.0, round(14.0 / 1.4, 2), 2.0, 360,
         "Deflection-governed case: span 10.0 m, factored UDL 14.0 kN/m (service 10.0 kN/m), braced at 2.0 m, tight limit L/360."),
    ]
    for cid, fy, L, w_u, w_s, Lb, lim, desc in specs:
        best, rows = pick_beam(fy, L, w_u, w_s, Lb, lim)
        sec = best["sec"]
        inp = {"span_m": L, "udl_kn_m": w_u, "udl_service_kn_m": w_s,
               "steel_grade": f"S{fy}", "Fy_MPa": fy,
               "Lb_m": Lb, "Cb": 1.0, "deflection_limit": f"L/{lim}",
               "section_candidates": [f"I{h}x{b}x{tf}x{tw}" for h, b, tf, tw in I_CANDS]}
        exp = {"selected_section": sec["name"], "A_mm2": round(sec["A"], 0),
               "Mu_kNm": round(best["Mu"], 2), "phi_Mn_kNm": best["flex"]["phi_Mn_kNm"],
               "dc_flexure": best["flex"]["dc_ratio"], "dc_shear": best["shear"]["dc_ratio"],
               "delta_mm": best["defl"]["delta_mm"], "delta_limit_mm": best["defl"]["limit_mm"],
               "status": "PASS"}
        det = {"selected": sec["name"], "flexure": best["flex"], "shear": best["shear"],
               "deflection": best["defl"],
               "candidates": [{"section": r["sec"]["name"], "A_mm2": round(r["sec"]["A"], 0),
                               "flex": r["flex"]["dc_ratio"], "shear": r["shear"]["dc_ratio"],
                               "delta_mm": r["defl"]["delta_mm"], "ok": r["ok"]} for r in rows]}
        out.append(mk(cid, 2, "steel_beam_full", desc, inp, exp, tol=3.0, detail=det))

    # ------------------------------------------- L2 steel column full (3)
    specs = [
        ("L2_steel_column_full_001", 275, 4.5, 1.0, 900.0,
         "Select the lightest SHS column: factored axial 900 kN, length 4.5 m, K=1.0, S275."),
        ("L2_steel_column_full_002", 355, 6.0, 1.0, 1500.0,
         "Select the lightest SHS column: factored axial 1500 kN, length 6.0 m, K=1.0, S355."),
        ("L2_steel_column_full_003", 275, 3.5, 2.0, 400.0,
         "Select the lightest SHS column acting as a cantilever (K=2.0): 400 kN, 3.5 m, S275."),
    ]
    for cid, fy, L, K, Pu, desc in specs:
        best, rows = pick_column(fy, L, K, Pu)
        sec = best["sec"]
        inp = {"Pu_kN": Pu, "L_m": L, "K": K, "steel_grade": f"S{fy}", "Fy_MPa": fy,
               "section_candidates": [f"SHS{b}x{b}x{t}" for b, t in SHS_CANDS]}
        exp = {"selected_section": sec["name"], "A_mm2": round(sec["A"], 0),
               "KL_over_r": best["f"]["KL_over_r"], "phi_Pn_kN": best["f"]["phi_Pn_kN"],
               "dc_ratio": best["f"]["dc_ratio"], "status": "PASS"}
        det = {"selected": sec["name"], "check": best["f"],
               "candidates": [{"section": r["sec"]["name"], "phi_Pn_kN": r["f"]["phi_Pn_kN"],
                               "ok": r["ok"]} for r in rows]}
        out.append(mk(cid, 2, "steel_column_full", desc, inp, exp, tol=3.0, detail=det))

    # ------------------------------------------- L2 footing full (3)
    specs = [
        ("L2_footing_full_001", 1300.0, 120.0, 1800.0, 200.0, 400, 400, 550, 30, 0.70,
         "Square pad footing: service 1300 kN + 120 kNm (for bearing sizing), factored concentric Pu=1800 kN (uniform qu=Pu/A for shear), qa=200 kPa, column 400x400, effective depth 550 mm, f'c=30 MPa. Size the pad and check punching and one-way shear."),
        ("L2_footing_full_002", 900.0, 0.0, 1250.0, 150.0, 300, 300, 450, 25, 0.55,
         "Square pad footing: service 900 kN concentric, factored 1250 kN, qa=150 kPa, column 300x300, d=450 mm, f'c=25 MPa."),
        ("L2_footing_full_003", 2200.0, 300.0, 3200.0, 250.0, 400, 400, 350, 25, 0.45,
         "Punching-shear failure trap: service 2200 kN + 300 kNm (for bearing sizing), factored concentric Pu=3200 kN (uniform qu=Pu/A for shear), qa=250 kPa, column 400x400, shallow effective depth d=350 mm, f'c=25 MPa. Bearing passes, but punching shear fails."),
    ]
    for cid, Ps, Ms, Pu, qa, c1, c2, d, fc, thk, desc in specs:
        sz = R.footing_size(Ps, Ms, qa, thk_m=thk)
        pun = R.footing_punching(Pu, sz["B_m"], c1, c2, d, fc)
        one = R.footing_oneway(Pu, sz["B_m"], c1, d, fc)
        ok = sz["status"] == "PASS" and pun["status"] == "PASS" and one["status"] == "PASS"
        inp = {"P_service_kN": Ps, "M_service_kNm": Ms, "Pu_factored_kN": Pu, "qa_kPa": qa,
               "column_mm": [c1, c2], "d_mm": d, "fc_MPa": fc, "thickness_m": thk,
               "shear_basis": "uniform qu = Pu/A (concentric Pu only; M_service applies to bearing sizing)"}
        exp = {"B_m": sz["B_m"], "q_max_kPa": sz["q_max_kPa"],
               "punching_dc": pun["dc_ratio"], "oneway_dc": one["dc_ratio"],
               "status": "PASS" if ok else "FAIL"}
        det = {"sizing": sz, "punching": pun, "oneway": one,
               "note": "qu taken from Pu only; footing self-weight is not included in the shear checks (it is already inside the sizing step)"}
        out.append(mk(cid, 2, "footing_full", desc, inp, exp, tol=4.0, detail=det))

    # ------------------------------------------- L2 base plate (3)
    # 001 pure axial (I-shape column d=300, bf=300 -> l_gov = max(m, n, lam*n') = 80.0 mm)
    bp = R.base_plate(1200.0, 400, 400, 30.0, 275.0, 300.0, A2_over_A1=2.0, bf_col_mm=300.0)
    inp = {"Pu_kN": 1200.0, "plate_mm": [400, 400], "fc_MPa": 30.0, "Fy_MPa": 275.0,
           "column_depth_mm": 300.0, "column_bf_mm": 300.0, "A2_over_A1": 2.0, "condition": "axial only"}
    exp = {"phi_Pp_kN": bp["phi_Pp_kN"], "fp_MPa": bp["fp_MPa"],
           "tp_req_mm": bp["tp_req_mm"], "status": bp["status"]}
    out.append(mk("L2_base_plate_001", 2, "base_plate",
                  "Base plate 400x400 mm under a 300x300 mm I-shape column, factored axial 1200 kN, f'c=30 MPa, S275 plate, concrete pedestal A2/A1=2. Check bearing and required plate thickness.",
                  inp, exp, tol=3.0, detail=bp))

    # 002 axial + moment (AISC DG1 rectangular bearing stress block Y = N - 2e)
    Pu, B, N, M = 900.0, 450, 550, 90.0
    A1 = B * N
    e_mm = (M * 1e6) / (Pu * 1000.0)
    Y_mm = N - 2.0 * e_mm
    fp = (Pu * 1000.0) / (B * Y_mm)
    phiPp = 0.65 * 0.85 * 30.0 * A1 * math.sqrt(2.0) / 1000.0
    m_arm = (N - 0.95 * 300.0) / 2.0
    n_arm = (B - 0.80 * 300.0) / 2.0
    l_gov = max(m_arm, n_arm)
    tp = math.sqrt(2.0 * fp * l_gov ** 2 / (0.90 * 275.0))
    inp = {"Pu_kN": Pu, "Mu_kNm": M, "plate_mm": [B, N], "fc_MPa": 30.0, "Fy_MPa": 275.0,
           "column_depth_mm": 300.0, "column_bf_mm": 300.0, "A2_over_A1": 2.0, "condition": "axial + moment"}
    exp = {"fp_max_MPa": round(fp, 3), "phi_Pp_kN": round(phiPp, 1),
           "tp_req_mm": round(tp, 1), "status": "PASS" if Pu <= phiPp else "FAIL"}
    out.append(mk("L2_base_plate_002", 2, "base_plate",
                  "Base plate 450x550 mm under a 300 mm column: factored axial 900 kN + moment 90 kNm, f'c=30 MPa, S275. Max bearing pressure and plate thickness.",
                  inp, exp, tol=3.0,
                  detail={"Y_mm": round(Y_mm, 1), "fp_max_MPa": round(fp, 3),
                          "phi_Pp_kN": round(phiPp, 1), "m_mm": round(m_arm, 1),
                          "tp_req_mm": round(tp, 1),
                          "note": "AISC DG1 LRFD rectangular bearing stress block Y = N - 2e"}))

    # 003 uplift + anchors (moment equilibrium about compression flange: T = M/g + U/2)
    P_up, M2, gauge = 120.0, 60.0, 0.30
    T_total = M2 / gauge + P_up / 2.0
    T_bolt = T_total / 2.0
    Ab = math.pi * 24 ** 2 / 4
    phiRn = 0.75 * 600.0 * Ab / 1000
    inp = {"uplift_kN": P_up, "Mu_kNm": M2, "bolt_gauge_m": gauge,
           "bolts_in_tension_row": 2, "bolt": "M24 grade 8.8", "Fu_MPa": 800.0,
           "Fnt_MPa": 600.0}
    exp = {"T_total_kN": round(T_total, 1), "T_per_bolt_kN": round(T_bolt, 1),
           "phi_Rn_bolt_kN": round(phiRn, 1),
           "status": "PASS" if T_bolt <= phiRn else "FAIL"}
    out.append(mk("L2_base_plate_003", 2, "base_plate",
                  "Uplift case: net uplift 120 kN + moment 60 kNm, bolt gauge 300 mm, 2 M24 grade 8.8 bolts in the tension row. Anchor tension per bolt vs AISC 360-16 J3 tension capacity.",
                  inp, exp, tol=5.0,
                  detail={"T_total_kN": round(T_total, 1), "T_per_bolt_kN": round(T_bolt, 1),
                          "Ab_mm2": round(Ab, 1), "phi_Rn_kN": round(phiRn, 1),
                          "note": "lever arm taken as the bolt gauge; verify with the real base-plate geometry"}))

    # ------------------------------------------- L2 RC beam full (2)
    specs = [
        ("L2_rc_beam_full_001", 300, 600, 540, 30, 420, 260.0, 180.0, 10,
         "Design a 300x600 RC beam (d=540): Mu=260 kNm, Vu=180 kN, f'c=30, fy=420. Required As and stirrup spacing with 2-leg dia.10 stirrups."),
        ("L2_rc_beam_full_002", 350, 700, 630, 35, 420, 520.0, 260.0, 12,
         "Design a 350x700 RC beam (d=630): Mu=520 kNm, Vu=260 kN, f'c=35, fy=420, 2-leg dia.12 stirrups."),
    ]
    for cid, b, h, d, fc, fy, Mu, Vu, sd, desc in specs:
        fl = R.rc_beam_flexure(b, d, fc, fy, Mu)
        sh = R.rc_beam_shear(b, d, fc, fy, Vu)
        Av = 2 * R.bar_area(sd)
        s_req = Av / sh["Av_over_s"]
        s_max = min(d / 2.0, 300.0)
        s = min(s_req, s_max)
        s = math.floor(s / 25.0) * 25.0
        inp = {"b_mm": b, "h_mm": h, "d_mm": d, "fc_MPa": fc, "fy_MPa": fy,
               "Mu_kNm": Mu, "Vu_kN": Vu, "stirrup": f"2-leg dia.{sd}"}
        exp = {"As_req_mm2": fl["As_req_mm2"], "rho": fl["rho"],
               "phi_Mn_kNm": fl["phi_Mn_kNm"], "stirrup_spacing_mm": s,
               "status": "PASS" if fl["status"] == "PASS" else "FAIL"}
        out.append(mk(cid, 2, "rc_beam_full", desc, inp, exp, tol=4.0,
                      detail={"flexure": fl, "shear": sh, "Av_mm2": round(Av, 1),
                              "s_req_mm": round(s_req, 1), "s_max_mm": s_max,
                              "s_used_mm": s}))

    # ------------------------------------------- L2 RC column full (2)
    specs = [
        ("L2_rc_column_full_001", 400, 400, 30, 420, 2200.0,
         "Design the longitudinal steel for a tied column 400x400, f'c=30, fy=420, factored axial 2200 kN."),
        ("L2_rc_column_full_002", 500, 500, 35, 420, 4500.0,
         "Design the longitudinal steel for a tied column 500x500, f'c=35, fy=420, factored axial 4500 kN."),
    ]
    for cid, b, h, fc, fy, Pu, desc in specs:
        Ag = b * h
        Po_req = Pu / (0.65 * 0.80) * 1000.0
        Ast_req = (Po_req - 0.85 * fc * Ag) / (fy - 0.85 * fc)
        Ast_min = 0.01 * Ag
        Ast_design = max(Ast_req, Ast_min)
        f = R.rc_column_axial(Ag, Ast_design, fc, fy)
        inp = {"b_mm": b, "h_mm": h, "fc_MPa": fc, "fy_MPa": fy, "Pu_kN": Pu, "ties": True}
        exp = {"Ast_req_mm2": round(max(Ast_req, 0), 0), "Ast_min_mm2": round(Ast_min, 0),
               "rho": f["rho"], "phi_Pn_max_kN": f["phi_Pn_max_kN"],
               "status": "PASS" if f["phi_Pn_max_kN"] >= Pu else "FAIL"}
        out.append(mk(cid, 2, "rc_column_full", desc, inp, exp, tol=4.0,
                      detail={"Po_req_kN": round(Po_req / 1000, 1),
                              "Ast_req_mm2": round(Ast_req, 0),
                              "Ast_min_mm2": round(Ast_min, 0),
                              "Ast_design_mm2": round(Ast_design, 0),
                              "check": f}))

    return out
