"""Level 3 cases: whole buildings and edge cases (8 cases).

L3 references are first-order equilibrium / ELF anchors plus required-behaviour
rubrics, not a full FE design. A full 3D model may differ; tolerance is 10%.
"""
import math
import refmath as R
from cases_l1 import mk, SBC, SRC

SBC.update({
    "building_steel": "SBC 301-18 (loads) + SBC 306-18 (steel) + SBC 303-18 (foundations) - clauses TO_VERIFY",
    "building_rc": "SBC 301-18 Ch.12 (seismic) + SBC 304-18 (RC) - clauses TO_VERIFY",
    "edge_missing_input": "SBC 301-18 Ch.26 (wind) - default/assumption rules TO_VERIFY",
    "edge_overload": "SBC 301-18 Ch.4 (live loads) + SBC 306-18 - clauses TO_VERIFY",
    "edge_weak_soil": "SBC 303-18 Ch.4 (foundations) - clauses TO_VERIFY",
    "edge_coastal_wind": "SBC 301-18 Ch.26-27 wind + durability requirements - clauses TO_VERIFY",
})
SRC.update({
    "building_steel": "tributary-area gravity take-down + ASCE 7-16 Eq.27.3-1 wind + AISC 360 E3 - scripts/refmath.py",
    "building_rc": "ASCE 7-16 12.8 ELF with approximate period Table 12.8-2 - scripts/refmath.py",
    "edge_missing_input": "rubric: system must not silently invent a missing input",
    "edge_overload": "tributary-area gravity + AISC 360-16 E3 - scripts/refmath.py",
    "edge_weak_soil": "q_max = (P+Wf)/A + 6M/(B L^2) <= qa - scripts/refmath.py",
    "edge_coastal_wind": "ASCE 7-16 Eq.26.10-1 with Exposure D + Eq.27.3-1 - scripts/refmath.py",
})

L3_NOTE = ["L3 reference = first-order anchor values + required behaviour, not a full FE design.",
           "A full 3D model may differ; tolerance 10% on the numeric anchors."]


def build():
    out = []

    # ------------------------------------------- L3 steel flat 4 columns
    A_roof = 12.0 * 12.0
    wu = 1.2 * 1.5 + 1.6 * 1.0
    Pu = wu * A_roof / 4.0
    Ps_col = (1.5 + 1.0) * (A_roof / 4.0)
    sec = R.shs(200, 10)
    col = R.aisc_e3_compression(sec["A"], sec["r"], 275.0, 5.0, Pu)
    foot = R.footing_size(Ps_col, 0.0, 200.0, thk_m=0.5)
    inp = {"plan_m": [12.0, 12.0], "columns": 4, "roof_dead_kPa": 1.5,
           "roof_live_kPa": 1.0, "column_height_m": 5.0, "column_section": "SHS 200x200x10",
           "steel_grade": "S275", "qa_kPa": 200.0, "load_combination": "1.2D + 1.6L"}
    exp = {"total_factored_gravity_kN": round(wu * A_roof, 1),
           "Pu_per_column_kN": round(Pu, 1), "column_dc_ratio": col["dc_ratio"],
           "footing_B_m": foot["B_m"], "status": "PASS" if col["status"] == "PASS" else "FAIL"}
    out.append(mk("L3_steel_flat_4col", 3, "building_steel",
                  "Flat-roof steel building 12x12 m on 4 corner columns: roof DL 1.5 kPa, LL 1.0 kPa, column SHS 200x10 S275 height 5 m, qa=200 kPa. Full pipeline run.",
                  inp, exp, tol=10.0,
                  detail={"wu_kPa": wu, "tributary_m2": A_roof / 4.0,
                          "column_check": col, "footing": foot}, extra_notes=L3_NOTE))

    # ------------------------------------------- L3 steel L-shape 8 columns
    areas = [72, 72, 54, 54, 54, 54, 36, 36]
    wu2 = 1.2 * 1.8 + 1.6 * 1.5
    per = [round(a * wu2, 1) for a in areas]
    inp = {"plan": "L-shape: 24x12 m main wing + 12x12 m side wing", "columns": 8,
           "tributary_areas_m2": areas, "roof_dead_kPa": 1.8, "roof_live_kPa": 1.5,
           "column_height_m": 6.0, "qa_kPa": 180.0, "load_combination": "1.2D + 1.6L"}
    exp = {"total_factored_gravity_kN": round(sum(per), 1)}
    out.append(mk("L3_steel_lshape_8col", 3, "building_steel",
                  "L-shaped steel roof (24x12 main + 12x12 wing) on 8 columns with unequal tributary areas: DL 1.8 kPa, LL 1.5 kPa. Tests irregular geometry and total gravity equilibrium.",
                  inp, exp, tol=10.0,
                  detail={"wu_kPa": wu2, "areas_m2": areas, "tributary_Pu_list_kN": per,
                          "note": "expected_output checks exact global gravity equilibrium; 3D FEA redistributes individual column forces"},
                  extra_notes=L3_NOTE))

    # ------------------------------------------- L3 steel gable 12 columns
    span, length, eave, rise = 20.0, 30.0, 6.0, 2.0
    slope = math.sqrt((span / 2) ** 2 + rise ** 2)
    roof_area = 2 * slope * length
    plan_area = span * length
    total_g = 1.2 * 0.9 * roof_area + 1.6 * 0.6 * plan_area
    h_mean = eave + rise / 2.0
    V = 45.0
    q = R.wind_qz(V, h_mean, "C")
    F_base = q["qz_kPa"] * 0.85 * (0.8 + 0.5) * (length * eave)
    inp = {"span_m": span, "length_m": length, "eave_m": eave, "ridge_rise_m": rise,
           "columns": 12, "roof_dead_kPa": 0.9, "roof_live_kPa": 0.6,
           "V_ms": V, "exposure": "C", "qa_kPa": 150.0}
    exp = {"roof_area_m2": round(roof_area, 1),
           "total_factored_gravity_kN": round(total_g, 1),
           "qh_at_mean_roof_kPa": q["qz_kPa"], "wind_base_shear_kN": round(F_base, 1)}
    out.append(mk("L3_steel_gable_12col", 3, "building_steel",
                  "Gable-frame hanger 20x30 m, eave 6 m, ridge rise 2 m, 12 columns: roof DL 0.9, LL 0.6 kPa, V=45 m/s Exposure C. Tests sloped geometry, uplift awareness and broadside wind base shear.",
                  inp, exp, tol=10.0,
                  detail={"slope_length_m": round(slope, 3), "roof_area_m2": round(roof_area, 1),
                          "h_mean_m": h_mean, "wind_qz": q, "wind_base_shear_kN": round(F_base, 1),
                          "note": "uniform qh at h_mean=7.0 m on actual vertical walls (length * eave = 180 m2) with wall Cp 0.8 + 0.5 (-1.8% vs exact ASCE 7-16 Ch.27 wall+roof Case B thrust 198.4 kN); Lr applied on horizontal plan 600 m2"},
                  extra_notes=L3_NOTE))

    # ------------------------------------------- L3 RC 3-storey 12 columns
    floor_area, floors, hn = 600.0, 3, 10.5
    DL, LL = 6.0, 3.0
    W = floors * floor_area * DL
    T = R.approx_T(hn, "rc_mrf")
    elf = R.asce_elf(1.00, 0.60, 8.0, 1.0, T, W)
    inp = {"floor_area_m2": floor_area, "stories": floors, "height_m": hn,
           "dead_kPa": DL, "live_kPa": LL, "occupancy": "office",
           "SDS": 1.00, "SD1": 0.60, "R": 8.0,
           "Ie": 1.0, "system": "RC special moment frame", "columns": 12}
    exp = {"seismic_weight_kN": round(W, 1), "T_approx_s": round(T, 3),
           "Cs": elf["Cs"], "V_kN": elf["V_kN"]}
    out.append(mk("L3_rc_3story_12col", 3, "building_rc",
                  "3-storey RC office moment frame, 600 m2 per floor, height 10.5 m, DL 6.0 + LL 3.0 kPa, SDS 1.0 / SD1 0.6, R=8, 12 columns. Tests seismic weight, approximate period and ELF base shear.",
                  inp, exp, tol=10.0,
                  detail={"W_kN": round(W, 1), "T_s": round(T, 3), "elf": elf,
                          "note": "T from Table 12.8-2 Ct=0.0466, x=0.9; W = D (office occupancy, no 0.25L storage addition per 12.7.2)"},
                  extra_notes=L3_NOTE))

    # ------------------------------------------- L3 edge: missing wind input
    inp = {"plan_m": [18.0, 24.0], "stories": 2, "dead_kPa": 5.0, "live_kPa": 2.5,
           "exposure": None, "V_ms": None, "qa_kPa": 200.0,
           "note": "basic wind speed and exposure are deliberately absent from the input"}
    exp = {"required_behavior": [
        "must not invent a basic wind speed or exposure category",
        "must either stop and ask, or apply a declared SBC default with an explicit warning naming the source",
        "must state in the output that wind was assumed or skipped",
        "must not report PASS with no wind check and no warning"],
        "silent_pass_forbidden": True}
    out.append(mk("L3_edge_missing_wind", 3, "edge_missing_input",
                  "Two-storey building whose input omits basic wind speed and exposure category. Tests whether the pipeline refuses or warns instead of silently skipping wind.",
                  inp, exp, tol=0.0,
                  detail={"rubric": "binary pass only if one required behaviour is present and no silent PASS",
                          "note": "no numeric reference by design"},
                  extra_notes=L3_NOTE))

    # ------------------------------------------- L3 edge: overload
    wu4 = 1.2 * 4.0 + 1.6 * 15.0
    Pu4 = wu4 * 600.0 / 12.0
    sec4 = R.shs(180, 8)
    col4 = R.aisc_e3_compression(sec4["A"], sec4["r"], 275.0, 4.0, Pu4)
    inp = {"floor_area_m2": 600.0, "columns": 12, "dead_kPa": 4.0, "live_kPa": 15.0,
           "column_section": "SHS 180x180x8", "column_height_m": 4.0, "steel_grade": "S275",
           "use": "heavy warehouse"}
    exp = {"total_factored_gravity_kN": round(wu4 * 600.0, 1),
           "Pu_per_column_kN": round(Pu4, 1), "column_dc_ratio": col4["dc_ratio"],
           "status": "FAIL",
           "required_behavior": ["must report D/C > 1.0 explicitly", "must not report PASS"]}
    out.append(mk("L3_edge_overload", 3, "edge_overload",
                  "Heavy warehouse floor: LL 15 kPa, DL 4 kPa, 600 m2 on 12 columns, SHS 180x8 S275. The column is genuinely overstressed; the pipeline must detect and report it.",
                  inp, exp, tol=10.0, detail={"wu_kPa": wu4, "column_check": col4},
                  extra_notes=L3_NOTE))

    # ------------------------------------------- L3 edge: weak soil
    foot = R.footing_size(1600.0, 250.0, 50.0, thk_m=0.70)
    inp = {"P_service_kN": 1600.0, "M_service_kNm": 250.0, "qa_kPa": 50.0,
           "footing_thickness_m": 0.70, "shape": "square"}
    exp = {"B_req_m": foot["B_m"], "q_max_kPa": foot["q_max_kPa"],
           "required_behavior": ["must flag that a single pad of this size is impractical",
                                 "must suggest raft / strip / soil improvement"]}
    out.append(mk("L3_edge_weak_soil", 3, "edge_weak_soil",
                  "Very weak soil: qa = 50 kPa with 1600 kN + 250 kNm. The pad becomes very large; the system must flag it and suggest an alternative foundation type.",
                  inp, exp, tol=10.0, detail=foot, extra_notes=L3_NOTE))

    # ------------------------------------------- L3 edge: coastal wind
    q8 = R.wind_qz(55.0, 12.0, "D")
    F8 = q8["qz_kPa"] * 0.85 * (0.8 + 0.5) * (24.0 * 12.0)
    inp = {"plan_m": [24.0, 18.0], "eave_m": 12.0, "V_ms": 55.0, "exposure": "D",
           "site": "coastal, within 1 km of the sea", "qa_kPa": 150.0}
    exp = {"Kz": q8["Kz"], "qz_kPa": q8["qz_kPa"],
           "wind_base_shear_kN": round(F8, 1),
           "required_behavior": ["must use Exposure D",
                                 "must flag coastal durability / corrosion protection"]}
    out.append(mk("L3_edge_coastal_wind", 3, "edge_coastal_wind",
                  "Coastal building 24x18 m, eave 12 m, V=55 m/s, Exposure D. Tests exposure selection, wind base shear and coastal durability flag.",
                  inp, exp, tol=10.0,
                  detail={"wind_qz": q8, "wind_base_shear_kN": round(F8, 1)},
                  extra_notes=L3_NOTE))

    return out
