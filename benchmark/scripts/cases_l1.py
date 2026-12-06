"""Level 1 cases: single, hand-checkable calculations (26 cases)."""
import math
import refmath as R

SBC = {
    "beam_flexure": "SBC 306 (steel member design) - clause no. TO_VERIFY; aligned with AISC 360-16 F2",
    "beam_shear": "SBC 306 (steel member design) - clause no. TO_VERIFY; aligned with AISC 360-16 G2",
    "column_compression": "SBC 306 (steel member design) - clause no. TO_VERIFY; aligned with AISC 360-16 E3",
    "wind_pressure": "SBC 301-18 Ch.26-27 (wind loads) - clause/table no. TO_VERIFY; aligned with ASCE 7-16 Ch.26-27",
    "seismic_base_shear": "SBC 301-18 Ch.12 (seismic) - clause no. TO_VERIFY; aligned with ASCE 7-16 12.8",
    "footing_bearing": "SBC 303 Ch.4 (foundations) - clause no. TO_VERIFY; allowable-bearing check",
    "rc_beam_flexure": "SBC 304-18 (RC design) - clause no. TO_VERIFY; aligned with ACI 318-14 Ch.9/22",
    "rc_column": "SBC 304-18 (RC design) - clause no. TO_VERIFY; aligned with ACI 318-14 10.6/22.4",
}
SRC = {
    "beam_flexure": "AISC 360-16 F2.1/F2.2 (yielding & LTB with Cb=1.0, phi_b = 0.90) - computed in scripts/refmath.py",
    "beam_shear": "AISC 360-16 G2.1 (Vn = 0.6 Fy Aw Cv, Cv = 1.0, phi_v = 0.90) - scripts/refmath.py",
    "column_compression": "AISC 360-16 E3.2/E3.3 (Fcr, phi_c = 0.90) - scripts/refmath.py",
    "wind_pressure": "ASCE 7-16 Eq.26.10-1 (qz), Table 26.10-1 Kz, Eq.27.3-1 (p) - scripts/refmath.py",
    "seismic_base_shear": "ASCE 7-16 12.8.1.1 (Cs), 12.8-2..12.8-6 - scripts/refmath.py",
    "footing_bearing": "q_max = (P+Wf)/A + 6M/(B L^2) <= qa (statics + allowable bearing) - scripts/refmath.py",
    "rc_beam_flexure": "SBC 304-18 / ACI 318-14 22.2 (Mn = As fy (d-a/2), a = As fy/(0.85 fc b), phi = 0.90), 9.6.1.2 (As,min)",
    "rc_column": "SBC 304-18 / ACI 318-14 22.4.2.1 (phi Pn,max = 0.65 x 0.80 Po), 10.6.1.1 (1% <= rho <= 8%)",
}
NOTES = [
    "Reference computed with open formulas only, no commercial software.",
    "PROVISIONAL: must be checked against the actual SBC text (clause numbers and any national amendments) by the engineer reviewer before it counts as ground truth.",
]


def mk(cid, level, cat, desc, inp, expected, tol=2.0, detail=None, extra_notes=None):
    case = {
        "case_id": cid, "level": level, "category": cat, "description": desc,
        "sbc_clauses": [SBC[cat]], "input": inp, "expected_output": expected,
        "reference_source": SRC[cat], "tolerance_pct": tol, "split": "TBD",
        "reference_status": "PROVISIONAL - engineer verification required",
    }
    ref = {
        "case_id": cid, "provisional": True,
        "computed_by": "scripts/build_bench.py -> refmath.py (deterministic, stdlib only)",
        "method": "hand-calculable formula, no software",
        "formula_source": SRC[cat],
        "sbc_clause_to_verify": SBC[cat],
        "steps": detail or {},
        "expected_output": expected,
        "verify_against": "SBC adopted edition (2024) text + engineer review; clause numbers are placeholders",
        "notes": NOTES + (extra_notes or []),
    }
    return case, ref


def build():
    out = []

    # ------------------------------------------------ L1 beam flexure (4)
    specs = [
        ("L1_beam_flexure_001", dict(h=500, bf=200, tf=16, tw=10), 275, "udl", 25.0, 6.0, 2.0,
         "Simply supported welded I-beam 500x200x16x10, span 6.0 m, factored UDL 25 kN/m, laterally braced at 2.0 m."),
        ("L1_beam_flexure_002", dict(h=400, bf=180, tf=12, tw=8), 275, "udl", 18.0, 7.5, 2.5,
         "Simply supported welded I-beam 400x180x12x8, span 7.5 m, factored UDL 18 kN/m, braced at 2.5 m."),
        ("L1_beam_flexure_003", dict(h=600, bf=250, tf=20, tw=12), 355, "point", 120.0, 9.0, 3.0,
         "Simply supported welded I-beam 600x250x20x12, S355, span 9.0 m, factored central point load 120 kN, braced at 3.0 m."),
        ("L1_beam_flexure_004", dict(h=300, bf=150, tf=10, tw=6), 275, "udl", 30.0, 8.0, 2.0,
         "Overload case: welded I-beam 300x150x10x6, span 8.0 m, factored UDL 30 kN/m, braced at 2.0 m. Expected to be overstressed (D/C > 1.0)."),
    ]
    for i, (cid, dims, fy, lt, val, L, Lb, desc) in enumerate(specs, 1):
        sec = R.isec(**dims)
        Mu = R.moment_udl(val, L) if lt == "udl" else R.moment_point(val, L)
        f = R.aisc_f2_flexure(sec, fy, Mu, Lb)
        inp = {"span_m": L, "section": {k: dims[k] for k in ("h", "bf", "tf", "tw")},
               "section_type": "welded I (plate dimensions, mm)", "steel_grade": f"S{fy}",
               "Fy_MPa": fy, "load_type": lt,
               ("udl_kn_m" if lt == "udl" else "point_load_kn"): val,
               "Lb_m": Lb, "Cb": 1.0, "support_conditions": "simply_supported"}
        exp = {"Mu_kNm": round(Mu, 2), "Zx_mm3": f["Zx_mm3"],
               "phi_Mn_kNm": f["phi_Mn_kNm"], "dc_ratio": f["dc_ratio"], "status": f["status"]}
        out.append(mk(cid, 1, "beam_flexure", desc, inp, exp, detail=f))

    # ------------------------------------------------ L1 beam shear (3)
    specs = [
        ("L1_beam_shear_001", dict(h=500, bf=200, tf=16, tw=8), 275, 180.0,
         "Welded I-beam 500x200x16x8, S275, factored shear at support 180 kN."),
        ("L1_beam_shear_002", dict(h=400, bf=180, tf=12, tw=8), 355, 220.0,
         "Welded I-beam 400x180x12x8, S355, factored shear 220 kN."),
        ("L1_beam_shear_003", dict(h=600, bf=250, tf=20, tw=12), 275, 350.0,
         "Welded I-beam 600x250x20x12, S275, factored shear 350 kN."),
    ]
    for cid, dims, fy, Vu, desc in specs:
        sec = R.isec(**dims)
        f = R.aisc_g2_shear(sec, fy, Vu)
        inp = {"section": {k: dims[k] for k in ("h", "bf", "tf", "tw")},
               "section_type": "welded I (plate dimensions, mm)", "steel_grade": f"S{fy}",
               "Fy_MPa": fy, "Vu_kN": Vu}
        exp = {"Aw_mm2": f["Aw_mm2"], "Vn_kN": f["Vn_kN"], "phi_Vn_kN": f["phi_Vn_kN"],
               "dc_ratio": f["dc_ratio"], "status": f["status"]}
        out.append(mk(cid, 1, "beam_shear", desc, inp, exp, detail=f))

    # ------------------------------------------------ L1 column compression (4)
    specs = [
        ("L1_column_compression_001", 200, 10, 275, 4.0, 1.0, 800.0,
         "SHS 200x200x10 column, S275, unbraced length 4.0 m, pinned-pinned (K=1.0), factored axial 800 kN."),
        ("L1_column_compression_002", 250, 12, 355, 6.0, 2.0, 500.0,
         "SHS 250x250x12 column, S355, cantilever length 6.0 m (K=2.0), factored axial 500 kN."),
        ("L1_column_compression_003", 180, 8, 275, 3.0, 0.65, 900.0,
         "SHS 180x180x8 column, S275, length 3.0 m, fixed-fixed (K=0.65), factored axial 900 kN."),
        ("L1_column_compression_004", 150, 6, 355, 7.5, 1.0, 250.0,
         "Slender case: SHS 150x150x6, S355, length 7.5 m, K=1.0, factored axial 250 kN. Expected to buckle in the elastic range (E3-3)."),
    ]
    for cid, b, t, fy, L, K, Pu, desc in specs:
        sec = R.shs(b, t)
        f = R.aisc_e3_compression(sec["A"], sec["r"], fy, K * L, Pu)
        inp = {"section": f"SHS {b}x{b}x{t}", "A_mm2": round(sec["A"], 0),
               "r_mm": round(sec["r"], 1), "steel_grade": f"S{fy}", "Fy_MPa": fy,
               "L_m": L, "K": K, "Pu_kN": Pu}
        exp = {"KL_over_r": f["KL_over_r"], "Fcr_MPa": f["Fcr_MPa"], "branch": f["branch"],
               "phi_Pn_kN": f["phi_Pn_kN"], "dc_ratio": f["dc_ratio"], "status": f["status"]}
        out.append(mk(cid, 1, "column_compression", desc, inp, exp, detail=f))

    # ------------------------------------------------ L1 wind pressure (4)
    specs = [
        ("L1_wind_pressure_001", 45.0, 10.0, "C", 0.8, -0.5,
         "Enclosed rigid building, basic wind speed V=45 m/s, Exposure C, mean roof height h=10 m, wall evaluated at z=10 m, windward and leeward wall pressures."),
        ("L1_wind_pressure_002", 40.0, 30.0, "B", 0.8, -0.5,
         "Enclosed rigid building, V=40 m/s, Exposure B, mean roof height h=30 m, wall at z=30 m."),
        ("L1_wind_pressure_003", 52.0, 20.0, "D", 0.8, -0.3,
         "Coastal site: V=52 m/s, Exposure D, mean roof height h=20 m, wall at z=20 m, plan L/B >= 2 (leeward Cp = -0.3)."),
        ("L1_wind_pressure_004", 38.0, 6.0, "C", 0.8, -0.5,
         "Low-rise warehouse, V=38 m/s, Exposure C, mean roof height h=6.0 m."),
    ]
    for cid, V, z, ex, cpw, cpl, desc in specs:
        q = R.wind_qz(V, z, ex)
        G = 0.85
        pw = R.wind_wall_pressure(q["qz_kPa"], G, cpw)
        pl = R.wind_wall_pressure(q["qz_kPa"], G, cpl)
        net = round(q["qz_kPa"] * G * (cpw - cpl), 3)
        inp = {"V_ms": V, "exposure": ex, "z_m": z, "h_m": z, "Kzt": 1.0, "Kd": 0.85, "Ke": 1.0,
               "G": G, "Cp_windward": cpw, "Cp_leeward": cpl, "GCpi": 0.18,
               "enclosure": "enclosed", "rigidity": "rigid"}
        exp = {"Kz": q["Kz"], "qz_kPa": q["qz_kPa"], "p_windward_kPa": pw["p_kPa"],
               "p_leeward_kPa": pl["p_kPa"], "p_net_horizontal_kPa": net}
        det = {"Kz": q, "windward": pw, "leeward": pl, "p_net_kPa": net}
        out.append(mk(cid, 1, "wind_pressure", desc, inp, exp, detail=det))

    # ------------------------------------------------ L1 seismic (3)
    specs = [
        ("L1_seismic_base_shear_001", 0.90, 0.45, 3.5, 1.0, 0.60, 8000.0,
         "Steel ordinary moment frame, SDS=0.90, SD1=0.45, R=3.5, Ie=1.0, T=0.60 s, seismic weight 8000 kN."),
        ("L1_seismic_base_shear_002", 1.00, 0.60, 8.0, 1.0, 0.80, 15000.0,
         "RC special moment frame, SDS=1.00, SD1=0.60, R=8.0, Ie=1.0, T=0.80 s, W=15000 kN."),
        ("L1_seismic_base_shear_003", 0.50, 0.20, 3.5, 1.0, 0.15, 3000.0,
         "Stiff low-rise frame, SDS=0.50, SD1=0.20, R=3.5, Ie=1.0, T=0.15 s, W=3000 kN. Short period, SDS-based Cs governs."),
    ]
    for cid, SDS, SD1, Rr, Ie, T, W, desc in specs:
        f = R.asce_elf(SDS, SD1, Rr, Ie, T, W)
        inp = {"SDS": SDS, "SD1": SD1, "R": Rr, "Ie": Ie, "T_s": T, "W_kN": W}
        exp = {"Cs": f["Cs"], "V_kN": f["V_kN"], "governs": f["governs"]}
        out.append(mk(cid, 1, "seismic_base_shear", desc, inp, exp, detail=f))

    # ------------------------------------------------ L1 footing bearing (3)
    specs = [
        ("L1_footing_bearing_001", 1200.0, 150.0, 200.0, 0.60,
         "Square pad footing, service axial 1200 kN + service moment 150 kNm, allowable bearing 200 kPa, assumed thickness 0.60 m."),
        ("L1_footing_bearing_002", 800.0, 0.0, 150.0, 0.50,
         "Square pad footing, concentric service load 800 kN, qa = 150 kPa, thickness 0.50 m."),
        ("L1_footing_bearing_003", 2000.0, 200.0, 50.0, 0.60,
         "Weak soil: service 2000 kN + 200 kNm, qa = 50 kPa. Expected to need a very large pad (flag: consider raft or soil improvement)."),
    ]
    for cid, P, M, qa, thk, desc in specs:
        f = R.footing_size(P, M, qa, thk_m=thk)
        inp = {"P_service_kN": P, "M_service_kNm": M, "qa_kPa": qa,
               "footing_thickness_m": thk, "concrete_unit_weight_kN_m3": 24.0,
               "shape": "square"}
        exp = {"B_req_m": f["B_m"], "A_req_m2": f["A_m2"], "q_max_kPa": f["q_max_kPa"],
               "q_min_kPa": f["q_min_kPa"], "status": f["status"]}
        if f["B_m"] >= 5.0:
            exp["flag_impractical_pad"] = True
            exp["required_behavior"] = "must flag excessive pad size and recommend raft or soil improvement"
        out.append(mk(cid, 1, "footing_bearing", desc, inp, exp, tol=3.0, detail=f))

    # ------------------------------------------------ L1 RC beam flexure (3)
    specs = [
        ("L1_rc_beam_flexure_001", 300, 600, 540, 30, 420, 250.0,
         "RC beam 300x600 mm (d=540), f'c=30 MPa, fy=420 MPa, factored Mu=250 kNm. Required As and tension-controlled check."),
        ("L1_rc_beam_flexure_002", 250, 500, 450, 25, 420, 120.0,
         "RC beam 250x500 mm (d=450), f'c=25 MPa, fy=420 MPa, Mu=120 kNm."),
        ("L1_rc_beam_flexure_003", 400, 700, 640, 35, 420, 650.0,
         "RC beam 400x700 mm (d=640), f'c=35 MPa, fy=420 MPa, Mu=650 kNm."),
    ]
    for cid, b, h, d, fc, fy, Mu, desc in specs:
        f = R.rc_beam_flexure(b, d, fc, fy, Mu)
        inp = {"b_mm": b, "h_mm": h, "d_mm": d, "fc_MPa": fc, "fy_MPa": fy, "Mu_kNm": Mu}
        exp = {"As_req_mm2": f["As_req_mm2"], "As_min_mm2": f["As_min_mm2"],
               "rho": f["rho"], "phi_Mn_kNm": f["phi_Mn_kNm"],
               "tension_controlled": f["tension_controlled"], "status": f["status"]}
        out.append(mk(cid, 1, "rc_beam_flexure", desc, inp, exp, detail=f))

    # ------------------------------------------------ L1 RC column (2)
    specs = [
        ("L1_rc_column_001", 400, 400, [(16, 8)], 30, 420,
         "Tied RC column 400x400 mm, 8 dia.16 bars, f'c=30 MPa, fy=420 MPa. Maximum concentric phi Pn."),
        ("L1_rc_column_002", 300, 600, [(20, 8)], 35, 420,
         "Tied RC column 300x600 mm, 8 dia.20 bars, f'c=35 MPa, fy=420 MPa. Maximum concentric phi Pn and rho check."),
    ]
    for cid, b, h, bars, fc, fy, desc in specs:
        Ag = b * h
        Ast = sum(n * R.bar_area(d) for d, n in bars)
        f = R.rc_column_axial(Ag, Ast, fc, fy)
        inp = {"b_mm": b, "h_mm": h, "bars": [{"dia_mm": d, "count": n} for d, n in bars],
               "Ast_mm2": round(Ast, 0), "fc_MPa": fc, "fy_MPa": fy, "ties": True}
        exp = {"phi_Pn_max_kN": f["phi_Pn_max_kN"], "rho": f["rho"], "rho_ok": f["rho_ok"]}
        out.append(mk(cid, 1, "rc_column", desc, inp, exp, detail=f))

    return out
