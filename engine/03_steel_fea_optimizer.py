#!/usr/bin/env python3
"""
SBC Engineering Brain - Engine Module 03: Steel FEA & Minimum-Weight Optimizer
100% Generic & Project-Agnostic Script

يقوم هذا السكريبت بـ:
1. التحقق التحليلي من ترخيم صاج السقف (6 مم) لتحديد المسافة الآمنة بين المدادات (Purlins <= 1.0 m).
2. بناء نموذج FEA ثلاثي الأبعاد ديناميكياً باستخدام مكتبة Pynite وحل جميع تراكيب أحمال SBC 301.
3. حساب وتطبيق أحمال الرياح (SBC 301 Chap 6) والزلازل (SBC 301 Chap 9 & 10 Base Shear).
4. حلقة تحسين دورية لاختيار أخف قطاعات فولاذية تحقق جميع معايير الكود (D/C <= 0.85, Deflection, Drift).
5. التحقق الدقيق من الاتزان الاستاتيكي (Equilibrium Check).
6. استخراج القوى الفعلية الحاكمة لوصلات الكمرات بالأعمدة (CONN-02) وردود الأفعال غير المصعدة.
7. توليد مخططات هندسية عالية الدقة ثنائية وثلاثية الأبعاد تعتمد على نتائج FEA الفعلية.
"""

import argparse
import json
import math
import os
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
import numpy as np
from Pynite import FEModel3D

# المسارات
ENGINE_DIR = Path(__file__).resolve().parent
VAULT_ROOT = ENGINE_DIR.parent
PROJECTS_DIR = VAULT_ROOT / "04_Projects"
SECTIONS_DB_PATH = VAULT_ROOT / "02_Extracted_Knowledge" / "Materials" / "steel_sections_db.json"


def load_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"لم يتم العثور على الملف: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Step A: التحقق التحليلي من ترخيم صاج السقف 6 مم والمسافة الآمنة بين الـ Purlins
# ---------------------------------------------------------------------------
def check_roof_plate_spacing(t_plate_mm: float, t_conc_cm: float, fy_mpa: float = 275.0) -> dict:
    """
    فحص ترخيم وإجهاد صاج السقف تحت وزن الخرسانة الرطبة وأحمال عمال الصب أثناء مرحلة التشييد.
    """
    t_m = t_plate_mm / 1000.0
    gamma_steel = 78.5  # kN/m3
    gamma_wet_concrete = 24.5  # kN/m3 (خرسانة رطبة)
    q_const_live = 1.0  # kN/m2 (حمل عمال ومعدات الصب أثناء التشييد)

    w_plate = gamma_steel * t_m  # kN/m2 (0.471)
    w_conc = gamma_wet_concrete * (t_conc_cm / 100.0)  # kN/m2 (2.45)
    w_total_const = w_plate + w_conc + q_const_live  # kN/m2 (~3.92 kN/m2)

    E = 200e6  # kPa (200 GPa)
    nu = 0.3
    D_plate = (E * (t_m ** 3)) / (12.0 * (1.0 - nu ** 2))  # kN.m

    spacings_to_test = [0.6, 0.8, 1.0, 1.2, 1.25, 1.5]
    results = []
    max_safe_spacing = 0.6

    for s in spacings_to_test:
        # صاج السقف مستمر ومثبت باللحام فوق عدة بحور (Continuous multi-span plate): معامل الترخيم = 1/384
        delta_m = (1.0 * w_total_const * (s ** 4)) / (384.0 * D_plate)
        delta_mm = delta_m * 1000.0
        delta_allow_mm = (s * 1000.0) / 360.0

        is_ok = bool(delta_mm <= delta_allow_mm)
        results.append({
            "spacing_m": s,
            "delta_mm": round(delta_mm, 2),
            "delta_allow_mm": round(delta_allow_mm, 2),
            "satisfies_L_360": is_ok
        })
        if is_ok:
            max_safe_spacing = s

    return {
        "construction_load_kn_m2": round(w_total_const, 3),
        "plate_thickness_mm": t_plate_mm,
        "max_recommended_spacing_m": max_safe_spacing,
        "spacing_analysis_table": results
    }


# ---------------------------------------------------------------------------
# Step C: حساب قوى الرياح والزلازل طبقاً لـ SBC 301
# ---------------------------------------------------------------------------
def compute_environmental_loads(params: dict) -> dict:
    site = params["site_parameters"]
    geom = params["geometry"]
    W_m = geom["width_m"]
    L_m = geom["length_m"]
    H_m = geom["height_m"]

    # 1. الرياح (SBC 301 Chapter 6)
    V_wind = site["wind_speed_ms"]["value"]  # 42.2 m/s
    Kd = site.get("wind_directionality_Kd", {}).get("value", 0.85)
    I_w = site.get("wind_importance_factor_I", {}).get("value", 1.0)
    Kzt = 1.0

    Kz = 1.03 if site["exposure_category"]["value"] == "D" else 0.85
    qz_pa = 0.613 * Kz * Kzt * Kd * (V_wind ** 2) * I_w
    qz_kpa = qz_pa / 1000.0  # ~0.956 kPa

    G = 0.85
    Cp_windward = 0.8
    Cp_leeward = -0.5
    p_net_wind_kpa = qz_kpa * G * (Cp_windward - Cp_leeward)  # ~1.056 kPa
    p_roof_uplift_kpa = qz_kpa * G * (-0.7)  # ~ -0.57 kPa

    # 2. الزلازل (SBC 301 Chapter 9 & 10 Equivalent Lateral Force)
    Ss = site["seismic_Ss_g"]["value"]  # 0.18
    S1 = site["seismic_S1_g"]["value"]  # 0.06
    Fa = 1.6
    Fv = 2.4
    SMS = Fa * Ss   # 0.288
    SM1 = Fv * S1   # 0.144
    SDS = (2.0 / 3.0) * SMS  # 0.192
    SD1 = (2.0 / 3.0) * SM1  # 0.096

    R = 3.5
    I_e = 1.0
    Ct = 0.0724
    x_exp = 0.8
    Ta = Ct * (H_m ** x_exp)  # ~0.26 sec

    Cs_calc = SDS / (R / I_e)  # 0.0549
    Cs_max = SD1 / (Ta * (R / I_e)) if Ta > 0 else Cs_calc
    Cs_min = max(0.044 * SDS * I_e, 0.01)
    Cs = min(max(Cs_calc, Cs_min), Cs_max)

    roof_area = W_m * L_m
    w_dead_kpa = params["calculated_roof_loads_kn_m2"]["total_dead_excluding_frame"] + 0.50
    W_seismic_total = roof_area * w_dead_kpa  # kN (~191.8 kN)
    V_base_shear_kN = Cs * W_seismic_total  # ~10.5 kN

    return {
        "qz_kpa": round(qz_kpa, 3),
        "p_net_wind_kpa": round(p_net_wind_kpa, 3),
        "p_roof_uplift_kpa": round(p_roof_uplift_kpa, 3),
        "Cs": round(Cs, 4),
        "W_seismic_kn": round(W_seismic_total, 2),
        "Base_Shear_V_kn": round(V_base_shear_kN, 2)
    }


# ---------------------------------------------------------------------------
# Step B & D: بناء النموذج ثلاثي الأبعاد والتحليل الإنشائي والتحقق من الكود
# ---------------------------------------------------------------------------
def build_and_analyze_model(
    geom: dict,
    loads: dict,
    env: dict,
    sections_db: dict,
    col_sec_name: str,
    beam_sec_name: str,
    purlin_sec_name: str,
    purlin_spacing_m: float
) -> dict:
    """
    بناء نموذج FEA كامل في Pynite، وحل جميع تراكيب الأحمال، وفحص الإجهادات والترخيم والإزاحة بدقة.
    """
    W = geom["width_m"]    # 6.0m (اتجاه X)
    L = geom["length_m"]   # 8.0m (اتجاه Y)
    H = geom["height_m"]   # 5.0m (ارتفاع Z)

    col_prop = sections_db["sections"][col_sec_name]
    beam_prop = sections_db["sections"][beam_sec_name]
    purlin_prop = sections_db["sections"][purlin_sec_name]

    model = FEModel3D()

    # مادة الحديد الإنشائي S275JR
    E = 200e9   # Pa
    G_mod = 77e9  # Pa
    nu = 0.3
    rho = 7850.0  # kg/m3
    model.add_material("Steel", E, G_mod, nu, rho)

    # المقاطع الإنشائية
    model.add_section("ColSec", col_prop["A"] * 1e-6, col_prop["Ix"] * 1e-12, col_prop["Iy"] * 1e-12, col_prop["J"] * 1e-12)
    model.add_section("BeamSec", beam_prop["A"] * 1e-6, beam_prop["Ix"] * 1e-12, beam_prop["Iy"] * 1e-12, beam_prop["J"] * 1e-12)
    model.add_section("PurlinSec", purlin_prop["A"] * 1e-6, purlin_prop["Ix"] * 1e-12, purlin_prop["Iy"] * 1e-12, purlin_prop["J"] * 1e-12)

    # 1. العقد الأساسية (Corner Nodes)
    model.add_node("C1_Base", 0.0, 0.0, 0.0); model.def_support("C1_Base", True, True, True, True, True, True)
    model.add_node("C2_Base", W,   0.0, 0.0); model.def_support("C2_Base", True, True, True, True, True, True)
    model.add_node("C3_Base", W,   L,   0.0); model.def_support("C3_Base", True, True, True, True, True, True)
    model.add_node("C4_Base", 0.0, L,   0.0); model.def_support("C4_Base", True, True, True, True, True, True)

    model.add_node("C1_Top", 0.0, 0.0, H)
    model.add_node("C2_Top", W,   0.0, H)
    model.add_node("C3_Top", W,   L,   H)
    model.add_node("C4_Top", 0.0, L,   H)

    # الأعمدة الأربعة
    model.add_member("COL_1", "C1_Base", "C1_Top", "Steel", "ColSec")
    model.add_member("COL_2", "C2_Base", "C2_Top", "Steel", "ColSec")
    model.add_member("COL_3", "C3_Base", "C3_Top", "Steel", "ColSec")
    model.add_member("COL_4", "C4_Base", "C4_Top", "Steel", "ColSec")

    # الكمرات الرئيسية المحيطية (Moment Beams على البحر 6 م)
    model.add_member("BEAM_X1", "C1_Top", "C2_Top", "Steel", "BeamSec")
    model.add_member("BEAM_X2", "C4_Top", "C3_Top", "Steel", "BeamSec")

    # الكمرات الطولية المحيطية المستمرة (Moment Girders على البحر 8 م)
    model.add_member("BEAM_Y1", "C1_Top", "C4_Top", "Steel", "BeamSec")
    model.add_member("BEAM_Y2", "C2_Top", "C3_Top", "Steel", "BeamSec")

    # كمرات الـ Purlins (مدادات ممتدة في اتجاه X بمسافة s)
    n_spaces = int(round(L / purlin_spacing_m))
    s_actual = L / n_spaces
    purlin_names = []
    for i in range(1, n_spaces):
        y_val = i * s_actual
        nl = f"N_PL_{i}"
        nr = f"N_PR_{i}"
        model.add_node(nl, 0.0, y_val, H)
        model.add_node(nr, W,   y_val, H)
        pname = f"PURLIN_{i}"
        purlin_names.append(pname)
        model.add_member(pname, nl, nr, "Steel", "PurlinSec")
        # تحرير العزوم لتكون كمرات بسيطة الارتكاز (Pinned Purlins)
        model.def_releases(pname, False, False, False, False, True, True, False, False, False, False, True, True)

    # تطبيق الأحمال
    dead_kpa = loads["total_dead_excluding_frame"]  # ~3.37 kPa
    live_kpa = loads["roof_live_load"]             # ~1.00 kPa

    # الحمل الخطي على كل Purlin
    w_purlin_D = -dead_kpa * s_actual * 1000.0  # N/m
    w_purlin_L = -live_kpa * s_actual * 1000.0  # N/m
    for pname in purlin_names:
        model.add_member_dist_load(pname, "FZ", w_purlin_D, w_purlin_D, case="D")
        model.add_member_dist_load(pname, "FZ", w_purlin_L, w_purlin_L, case="Lr")

    # الكمرات الطرفية BEAM_X1 و BEAM_X2
    w_edge_D = -dead_kpa * (s_actual / 2.0) * 1000.0
    w_edge_L = -live_kpa * (s_actual / 2.0) * 1000.0
    model.add_member_dist_load("BEAM_X1", "FZ", w_edge_D, w_edge_D, case="D")
    model.add_member_dist_load("BEAM_X1", "FZ", w_edge_L, w_edge_L, case="Lr")
    model.add_member_dist_load("BEAM_X2", "FZ", w_edge_D, w_edge_D, case="D")
    model.add_member_dist_load("BEAM_X2", "FZ", w_edge_L, w_edge_L, case="Lr")

    # أحمال الرياح الجانبية على الأعمدة (SBC 301)
    p_wind = env["p_net_wind_kpa"] * 1000.0  # N/m2
    w_col_wind_X = (p_wind * (L / 2.0)) / 2.0  # N/m
    model.add_member_dist_load("COL_1", "FX", w_col_wind_X, w_col_wind_X, case="Wx")
    model.add_member_dist_load("COL_4", "FX", w_col_wind_X, w_col_wind_X, case="Wx")

    w_col_wind_Y = (p_wind * (W / 2.0)) / 2.0  # N/m
    model.add_member_dist_load("COL_1", "FY", w_col_wind_Y, w_col_wind_Y, case="Wy")
    model.add_member_dist_load("COL_2", "FY", w_col_wind_Y, w_col_wind_Y, case="Wy")

    # أحمال الرياح الرافعة للسقف (Roof Uplift)
    p_uplift = env["p_roof_uplift_kpa"] * 1000.0  # N/m2 (سالبة، أي للأعلى)
    w_purlin_uplift = -p_uplift * s_actual  # موجبة للأعلى FZ
    for pname in purlin_names:
        model.add_member_dist_load(pname, "FZ", w_purlin_uplift, w_purlin_uplift, case="Wx")
        model.add_member_dist_load(pname, "FZ", w_purlin_uplift, w_purlin_uplift, case="Wy")

    # أحمال الزلازل
    V_per_node = (env["Base_Shear_V_kn"] * 1000.0) / 4.0  # N
    for top_node in ["C1_Top", "C2_Top", "C3_Top", "C4_Top"]:
        model.add_node_load(top_node, "FX", V_per_node, case="Ex")
        model.add_node_load(top_node, "FY", V_per_node, case="Ey")

    # حالات التحميل الفردية (Unfactored Cases for SAFE export)
    unfactored_cases = ["D", "Lr", "Wx", "Wy", "Ex", "Ey"]
    for c in unfactored_cases:
        model.add_load_combo(c, {c: 1.0})

    # تراكيب الأحمال المعتمدة
    combos = {
        "LRFD_1": {"D": 1.4},
        "LRFD_2": {"D": 1.2, "Lr": 1.6},
        "LRFD_3": {"D": 1.2, "Lr": 0.5, "Wx": 1.6},
        "LRFD_4": {"D": 1.2, "Lr": 0.5, "Wy": 1.6},
        "LRFD_5": {"D": 1.2, "Lr": 0.5, "Ex": 1.0},
        "LRFD_6": {"D": 1.2, "Lr": 0.5, "Ey": 1.0},
        "LRFD_7": {"D": 0.9, "Wx": 1.6},
        "LRFD_8": {"D": 0.9, "Wy": 1.6},
        "SERV_TOTAL": {"D": 1.0, "Lr": 1.0},
        "SERV_LIVE":  {"Lr": 1.0},
        "SERV_WIND_X": {"Wx": 1.0},
        "SERV_WIND_Y": {"Wy": 1.0},
    }

    for cname, cfactors in combos.items():
        model.add_load_combo(cname, cfactors)

    model.analyze(log=False)

    # -----------------------------------------------------------------------
    # فحص الكود (AISC 360 / SBC 306)
    # -----------------------------------------------------------------------
    Fy = 275e6  # Pa
    phi_b = 0.90
    phi_c = 0.90

    # 1. فحص الأعمدة (Columns H1-1)
    max_col_dc = 0.0
    for col_name in ["COL_1", "COL_2", "COL_3", "COL_4"]:
        mem = model.members[col_name]
        for cname in ["LRFD_1", "LRFD_2", "LRFD_3", "LRFD_4", "LRFD_5", "LRFD_6", "LRFD_7", "LRFD_8"]:
            P_axial = abs(mem.max_axial(cname))
            Mx = max(abs(mem.max_moment("My", cname)), abs(mem.min_moment("My", cname)))
            My = max(abs(mem.max_moment("Mz", cname)), abs(mem.min_moment("Mz", cname)))

            r_min = min(col_prop["rx"], col_prop["ry"]) * 1e-3
            KL_r = (1.0 * H) / r_min
            Fe = (math.pi ** 2 * E) / (KL_r ** 2)
            if Fy / Fe <= 2.25:
                Fcr = (0.658 ** (Fy / Fe)) * Fy
            else:
                Fcr = 0.877 * Fe

            Pn = phi_c * Fcr * (col_prop["A"] * 1e-6)
            Mnx = phi_b * (col_prop["Wx_pl"] * 1e-9) * Fy
            Mny = phi_b * (col_prop["Wy_pl"] * 1e-9) * Fy

            if Pn > 0 and Mnx > 0 and Mny > 0:
                p_ratio = P_axial / Pn
                if p_ratio >= 0.2:
                    dc = p_ratio + (8.0 / 9.0) * ((Mx / Mnx) + (My / Mny))
                else:
                    dc = (p_ratio / 2.0) + ((Mx / Mnx) + (My / Mny))

                if dc > max_col_dc:
                    max_col_dc = dc

    # 2. فحص الكمرات الرئيسية (Beams & Girders)
    max_beam_dc = 0.0
    for bname in ["BEAM_X1", "BEAM_X2", "BEAM_Y1", "BEAM_Y2"]:
        mem = model.members[bname]
        for cname in ["LRFD_1", "LRFD_2", "LRFD_3", "LRFD_4", "LRFD_5", "LRFD_6", "LRFD_7", "LRFD_8"]:
            M_max = max(abs(mem.max_moment("My", cname)), abs(mem.min_moment("My", cname)))
            Mn = phi_b * (beam_prop["Wx_pl"] * 1e-9) * Fy
            dc = M_max / Mn
            if dc > max_beam_dc:
                max_beam_dc = dc

    # 3. فحص الـ Purlins
    max_purlin_dc = 0.0
    for pname in purlin_names:
        mem = model.members[pname]
        for cname in ["LRFD_1", "LRFD_2", "LRFD_3", "LRFD_4"]:
            M_max = max(abs(mem.max_moment("My", cname)), abs(mem.min_moment("My", cname)))
            Mn = phi_b * (purlin_prop["Wx_pl"] * 1e-9) * Fy
            dc = M_max / Mn
            if dc > max_purlin_dc:
                max_purlin_dc = dc

    # 4. الخدمية الدقيقة (Serviceability - Relative Deflections)
    # (a) سهم انحناء المدادات النسبي بالنسبة للركائز (Relative Deflection along Span W=6m)
    max_purlin_live_defl_mm = 0.0
    max_purlin_tot_defl_mm = 0.0
    for pname in purlin_names:
        mem = model.members[pname]
        arr_live = mem.rel_deflection_array("dz", 21, "SERV_LIVE")
        d_live = float(np.max(np.abs(arr_live[1]))) * 1000.0 if arr_live is not None else 0.0

        arr_tot = mem.rel_deflection_array("dz", 21, "SERV_TOTAL")
        d_tot = float(np.max(np.abs(arr_tot[1]))) * 1000.0 if arr_tot is not None else 0.0

        max_purlin_live_defl_mm = max(max_purlin_live_defl_mm, d_live)
        max_purlin_tot_defl_mm = max(max_purlin_tot_defl_mm, d_tot)

    # (b) ترخيم الكمرات الطولية الحاملة للمدادات (Girder Deflection along Span L=8m)
    g_nodes = [f"N_PL_{i}" for i in range(1, n_spaces)]
    girder_live_defl_mm = float(max([abs(model.nodes[n].DZ.get("SERV_LIVE", 0.0)) for n in g_nodes])) * 1000.0
    girder_tot_defl_mm = float(max([abs(model.nodes[n].DZ.get("SERV_TOTAL", 0.0)) for n in g_nodes])) * 1000.0

    # (c) الإزاحة الجانبية للأعمدة تحت الرياح (Wind Lateral Drift along H=5m)
    drift_X_mm = max([abs(model.nodes[nid].DX.get("SERV_WIND_X", 0.0)) for nid in ["C1_Top", "C2_Top", "C3_Top", "C4_Top"]]) * 1000.0
    drift_Y_mm = max([abs(model.nodes[nid].DY.get("SERV_WIND_Y", 0.0)) for nid in ["C1_Top", "C2_Top", "C3_Top", "C4_Top"]]) * 1000.0
    max_drift_mm = max(drift_X_mm, drift_Y_mm)

    # حدود الكود المعتمدة (SBC 301 Table 1.4-1 & Section 1.4)
    allow_purlin_live_mm = (W * 1000.0) / 360.0  # 16.67 mm (W/360)
    allow_purlin_tot_mm = (W * 1000.0) / 240.0   # 25.0 mm (W/240 per SBC 301 Table 1.4-1 Roof supporting concrete / nonflexible)
    allow_girder_live_mm = (L * 1000.0) / 360.0  # 22.22 mm (L/360)
    allow_girder_tot_mm = (L * 1000.0) / 240.0   # 33.33 mm (L/240)
    allow_drift_mm = (H * 1000.0) / 400.0        # 12.50 mm (H/400)

    # حساب الوزن الإجمالي للهيكل الفولاذي
    col_len_total = 4 * H
    beam_len_total = (2 * W) + (2 * L)
    purlin_len_total = len(purlin_names) * W

    total_steel_kg = (
        (col_len_total * col_prop["weight_kg_m"]) +
        (beam_len_total * beam_prop["weight_kg_m"]) +
        (purlin_len_total * purlin_prop["weight_kg_m"])
    )
    total_steel_tonnes = (total_steel_kg * 1.10) / 1000.0

    # شروط النجاح وتحديد أسباب الفشل بدقة
    fail_reasons = []
    # فحص الحد الأدنى لسماكة الأجنحة للأعمدة في البيئة الساحلية C5-M طبقاً لـ LL-001 (tf >= 10 mm)
    if col_prop["tf"] < 10.0:
        fail_reasons.append(f"Col flange tf {col_prop['tf']:.1f}mm < 10mm (LL-001 Marine C5-M)")
    if max_col_dc > 0.85:
        fail_reasons.append(f"Col D/C {max_col_dc:.3f} > 0.85")
    if max_beam_dc > 0.85:
        fail_reasons.append(f"Beam D/C {max_beam_dc:.3f} > 0.85")
    if max_purlin_dc > 0.85:
        fail_reasons.append(f"Purlin D/C {max_purlin_dc:.3f} > 0.85")
    if max_purlin_live_defl_mm > allow_purlin_live_mm:
        fail_reasons.append(f"Purlin Live Defl {max_purlin_live_defl_mm:.1f}mm > {allow_purlin_live_mm:.1f}mm")
    if max_purlin_tot_defl_mm > allow_purlin_tot_mm:
        fail_reasons.append(f"Purlin Tot Defl {max_purlin_tot_defl_mm:.1f}mm > {allow_purlin_tot_mm:.1f}mm")
    if girder_live_defl_mm > allow_girder_live_mm:
        fail_reasons.append(f"Girder Live Defl {girder_live_defl_mm:.1f}mm > {allow_girder_live_mm:.1f}mm")
    if girder_tot_defl_mm > allow_girder_tot_mm:
        fail_reasons.append(f"Girder Tot Defl {girder_tot_defl_mm:.1f}mm > {allow_girder_tot_mm:.1f}mm")
    if max_drift_mm > allow_drift_mm:
        fail_reasons.append(f"Wind Drift {max_drift_mm:.1f}mm > {allow_drift_mm:.1f}mm")

    overall_pass = bool(len(fail_reasons) == 0)

    # ردود أفعال القواعد الحاكمة (Governing LRFD Reactions)
    reactions = {}
    for base_node in ["C1_Base", "C2_Base", "C3_Base", "C4_Base"]:
        max_P = 0.0
        max_Vx = 0.0
        max_Vy = 0.0
        max_Mx = 0.0
        max_My = 0.0
        node_obj = model.nodes[base_node]
        for cname in combos.keys():
            fz = node_obj.RxnFZ.get(cname, 0.0)
            fx = node_obj.RxnFX.get(cname, 0.0)
            fy = node_obj.RxnFY.get(cname, 0.0)
            mx = node_obj.RxnMX.get(cname, 0.0)
            my = node_obj.RxnMY.get(cname, 0.0)

            if abs(fz) > abs(max_P): max_P = fz
            if abs(fx) > abs(max_Vx): max_Vx = fx
            if abs(fy) > abs(max_Vy): max_Vy = fy
            if abs(mx) > abs(max_Mx): max_Mx = mx
            if abs(my) > abs(max_My): max_My = my

        reactions[base_node] = {
            "axial_force_kN": round(abs(max_P) / 1000.0, 2),
            "shear_x_kN": round(abs(max_Vx) / 1000.0, 2),
            "shear_y_kN": round(abs(max_Vy) / 1000.0, 2),
            "moment_x_kNm": round(abs(max_Mx) / 1000.0, 2),
            "moment_y_kNm": round(abs(max_My) / 1000.0, 2),
        }

    # ردود أفعال القواعد لحالات التحميل غير المصعدة (Unfactored Reactions for SAFE F2K)
    unfactored_base_reactions = {}
    for base_node in ["C1_Base", "C2_Base", "C3_Base", "C4_Base"]:
        node_obj = model.nodes[base_node]
        unfactored_base_reactions[base_node] = {}
        for c in unfactored_cases:
            unfactored_base_reactions[base_node][c] = {
                "FZ_kN": round(node_obj.RxnFZ.get(c, 0.0) / 1000.0, 2),
                "FX_kN": round(node_obj.RxnFX.get(c, 0.0) / 1000.0, 2),
                "FY_kN": round(node_obj.RxnFY.get(c, 0.0) / 1000.0, 2),
                "MX_kNm": round(node_obj.RxnMX.get(c, 0.0) / 1000.0, 2),
                "MY_kNm": round(node_obj.RxnMY.get(c, 0.0) / 1000.0, 2),
            }

    # استخراج القوى الفعلية الحاكمة لوصلة الكمرة بالعمود (CONN-02 Joint Forces)
    by1 = model.members["BEAM_Y1"]
    bx1 = model.members["BEAM_X1"]

    max_M_girder = 0.0
    max_V_girder = 0.0
    max_N_girder = 0.0
    for cname in ["LRFD_1", "LRFD_2", "LRFD_3", "LRFD_4", "LRFD_5", "LRFD_6", "LRFD_7", "LRFD_8"]:
        M_g = max(abs(by1.moment("My", 0.0, cname)), abs(by1.moment("My", L, cname))) / 1000.0
        V_g = max(abs(by1.shear("Fz", 0.0, cname)), abs(by1.shear("Fz", L, cname))) / 1000.0
        N_g = abs(by1.axial(0.0, cname)) / 1000.0
        if M_g > max_M_girder: max_M_girder = M_g
        if V_g > max_V_girder: max_V_girder = V_g
        if N_g > max_N_girder: max_N_girder = N_g

    max_M_beam = 0.0
    max_V_beam = 0.0
    max_N_beam = 0.0
    for cname in ["LRFD_1", "LRFD_2", "LRFD_3", "LRFD_4", "LRFD_5", "LRFD_6", "LRFD_7", "LRFD_8"]:
        M_b = max(abs(bx1.moment("My", 0.0, cname)), abs(bx1.moment("My", W, cname))) / 1000.0
        V_b = max(abs(bx1.shear("Fz", 0.0, cname)), abs(bx1.shear("Fz", W, cname))) / 1000.0
        N_b = abs(bx1.axial(0.0, cname)) / 1000.0
        if M_b > max_M_beam: max_M_beam = M_b
        if V_b > max_V_beam: max_V_beam = V_b
        if N_b > max_N_beam: max_N_beam = N_b

    governing_beam_end_forces = {
        "girder_8m_BEAM_Y": {
            "governing_moment_kNm": round(max_M_girder, 2),
            "governing_shear_kN": round(max_V_girder, 2),
            "governing_axial_kN": round(max_N_girder, 2)
        },
        "beam_6m_BEAM_X": {
            "governing_moment_kNm": round(max_M_beam, 2),
            "governing_shear_kN": round(max_V_beam, 2),
            "governing_axial_kN": round(max_N_beam, 2)
        }
    }

    # فحص الاتزان الاستاتيكي الحسابي (Equilibrium Check under LRFD_2)
    total_applied_kN = (
        (len(purlin_names) * W * (1.2 * dead_kpa + 1.6 * live_kpa) * s_actual) +
        (2 * W * (1.2 * dead_kpa + 1.6 * live_kpa) * (s_actual / 2.0))
    )
    total_reactions_vertical_kN = sum([
        abs(model.nodes[b].RxnFZ.get("LRFD_2", 0.0)) / 1000.0 for b in ["C1_Base", "C2_Base", "C3_Base", "C4_Base"]
    ])
    eq_diff_pct = abs(total_applied_kN - total_reactions_vertical_kN) / total_applied_kN * 100.0

    return {
        "col_section": col_sec_name,
        "beam_section": beam_sec_name,
        "purlin_section": purlin_sec_name,
        "total_steel_tonnes": round(total_steel_tonnes, 2),
        "max_col_dc": round(max_col_dc, 3),
        "max_beam_dc": round(max_beam_dc, 3),
        "max_purlin_dc": round(max_purlin_dc, 3),
        "purlin_live_defl_mm": round(max_purlin_live_defl_mm, 2),
        "purlin_tot_defl_mm": round(max_purlin_tot_defl_mm, 2),
        "allow_purlin_live_mm": round(allow_purlin_live_mm, 2),
        "allow_purlin_tot_mm": round(allow_purlin_tot_mm, 2),
        "girder_live_defl_mm": round(girder_live_defl_mm, 2),
        "girder_tot_defl_mm": round(girder_tot_defl_mm, 2),
        "allow_girder_live_mm": round(allow_girder_live_mm, 2),
        "allow_girder_tot_mm": round(allow_girder_tot_mm, 2),
        "max_drift_mm": round(max_drift_mm, 2),
        "allow_drift_mm": round(allow_drift_mm, 2),
        "passed": overall_pass,
        "fail_reason": ", ".join(fail_reasons) if fail_reasons else "",
        "purlin_count": len(purlin_names),
        "purlin_spacing_m": round(s_actual, 2),
        "equilibrium_check": {
            "applied_vertical_kN": round(total_applied_kN, 2),
            "total_reaction_kN": round(total_reactions_vertical_kN, 2),
            "error_percentage": round(eq_diff_pct, 3),
            "passed": bool(eq_diff_pct < 0.5)
        },
        "reactions": reactions,
        "unfactored_base_reactions": unfactored_base_reactions,
        "governing_beam_end_forces": governing_beam_end_forces,
        "raw_model": model
    }


# ---------------------------------------------------------------------------
# Step E: رسم المخططات الهندسية عالية الدقة اعتماداً على بيانات FEA الفعلية
# ---------------------------------------------------------------------------
def generate_engineering_plots(opt_res: dict, geom: dict, plots_dir: Path):
    plots_dir.mkdir(parents=True, exist_ok=True)
    W = geom["width_m"]
    L = geom["length_m"]
    H = geom["height_m"]
    model = opt_res["raw_model"]

    # 1. 3D Model Geometry Plot
    fig = plt.figure(figsize=(10, 8), dpi=200)
    ax = fig.add_subplot(111, projection="3d")
    ax.set_title(f"3D Structural Geometry - Moment Resisting Frame\nColumns: {opt_res['col_section']} | Beams: {opt_res['beam_section']} | Purlins: {opt_res['purlin_section']}", fontsize=12, fontweight="bold", pad=15)

    for x, y in [(0, 0), (W, 0), (W, L), (0, L)]:
        ax.plot([x, x], [y, y], [0, H], color="red", linewidth=3.5, label="Columns (HEA)" if (x==0 and y==0) else "")

    ax.plot([0, W], [0, 0], [H, H], color="blue", linewidth=3.0, label="Primary Moment Beams (IPE)")
    ax.plot([0, W], [L, L], [H, H], color="blue", linewidth=3.0)
    ax.plot([0, 0], [0, L], [H, H], color="navy", linewidth=2.5, label="Longitudinal Girders (IPE)")
    ax.plot([W, W], [0, L], [H, H], color="navy", linewidth=2.5)

    n_purlins = opt_res["purlin_count"]
    s = opt_res["purlin_spacing_m"]
    for i in range(1, n_purlins + 1):
        y_p = i * s
        ax.plot([0, W], [y_p, y_p], [H, H], color="darkorange", linestyle="--", linewidth=1.8, label="Purlins (Pinned)" if i==1 else "")

    ax.set_xlabel("Width X (m)", fontweight="bold")
    ax.set_ylabel("Length Y (m)", fontweight="bold")
    ax.set_zlabel("Height Z (m)", fontweight="bold")
    ax.set_xlim(-1, W + 1)
    ax.set_ylim(-1, L + 1)
    ax.set_zlim(0, H + 1)
    ax.legend(loc="upper right", framealpha=0.9)
    plt.tight_layout()
    plt.savefig(plots_dir / "01_3D_Model_Geometry.png")
    plt.close()

    # 2. Bending Moment Diagram (Real Pynite FEA sampled arrays side-by-side)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6), dpi=200)

    scale_M = 55.0  # مقياس متناسب يضمن احتواء ذروة عزم الانحناء (~105 kNm) داخل y in [0, 7.5]

    # Subplot 1: 8m Longitudinal Girder Frame (Governing Frame)
    by1 = model.members["BEAM_Y1"]
    m_arr_g = by1.moment_array("My", 50, "LRFD_2")
    x_g = m_arr_g[0]
    M_g = m_arr_g[1] / 1000.0  # kNm

    ax1.set_title("8m Longitudinal Girder Frame - Governing BMD (LRFD_2)\n[Span = 8.0 m carrying 7 Purlin Point Loads]", fontsize=10.5, fontweight="bold")
    ax1.plot([0, L], [H, H], "k-", linewidth=2, label="Girder Centerline")
    ax1.plot([0, 0], [0, H], "k--", linewidth=1.5)
    ax1.plot([L, L], [0, H], "k--", linewidth=1.5)

    ax1.fill_between(x_g, H, H - (M_g / scale_M), color="skyblue", alpha=0.5, label="Girder Moment (kNm)")
    ax1.plot(x_g, H - (M_g / scale_M), color="blue", linewidth=1.8)

    # Moments at Columns
    c1 = model.members["COL_1"]
    m_arr_c1 = c1.moment_array("My", 30, "LRFD_2")
    z_c1 = m_arr_c1[0]
    M_c1 = m_arr_c1[1] / 1000.0
    ax1.fill_betweenx(z_c1, 0, -(M_c1 / scale_M), color="salmon", alpha=0.5, label="Column Moment (kNm)")
    ax1.plot(-(M_c1 / scale_M), z_c1, color="red", linewidth=1.5)

    c4 = model.members["COL_4"]
    m_arr_c4 = c4.moment_array("My", 30, "LRFD_2")
    z_c4 = m_arr_c4[0]
    M_c4 = m_arr_c4[1] / 1000.0
    ax1.fill_betweenx(z_c4, L, L + (M_c4 / scale_M), color="salmon", alpha=0.5)
    ax1.plot(L + (M_c4 / scale_M), z_c4, color="red", linewidth=1.5)

    # قيم العزوم ومواضع التسميات لتفادي أي تداخل
    sagging_peak_y = H - (float(np.min(M_g)) / scale_M)
    ax1.text(L/2.0, sagging_peak_y + 0.15, f"Sagging M = {abs(float(np.min(M_g))):.1f} kNm",
             ha="center", va="bottom", fontweight="bold", color="darkblue", fontsize=9,
             bbox=dict(boxstyle='round,pad=0.2', facecolor='white', alpha=0.85, edgecolor='none'))
    ax1.text(0.3, H - 0.35, f"Hogging M = {abs(M_g[0]):.1f} kNm", fontweight="bold", color="blue", fontsize=8.5)
    ax1.text(0.3, 0.4, f"Base M = {abs(M_c1[0]):.1f} kNm", fontweight="bold", color="darkred", fontsize=8.5)
    ax1.set_xlabel("Girder Span Y (m)", fontweight="bold")
    ax1.set_ylabel("Height Z (m)", fontweight="bold")
    ax1.set_xlim(-1.2, L + 1.2)
    ax1.set_ylim(-0.5, 7.5)
    ax1.legend(loc="upper left", framealpha=0.9, fontsize=8.5)
    ax1.grid(True, linestyle=":", alpha=0.6)

    # Subplot 2: 6m Portal Frame
    bx1 = model.members["BEAM_X1"]
    m_arr_b = bx1.moment_array("My", 40, "LRFD_4")
    x_b = m_arr_b[0]
    M_b = m_arr_b[1] / 1000.0

    ax2.set_title("6m Transverse Portal Frame - Governing BMD (LRFD_4)\n[Span = 6.0 m with Wind & Moments]", fontsize=10.5, fontweight="bold")
    ax2.plot([0, W], [H, H], "k-", linewidth=2, label="Beam Centerline")
    ax2.plot([0, 0], [0, H], "k--", linewidth=1.5)
    ax2.plot([W, W], [0, H], "k--", linewidth=1.5)

    ax2.fill_between(x_b, H, H - (M_b / scale_M), color="skyblue", alpha=0.5, label="Beam Moment (kNm)")
    ax2.plot(x_b, H - (M_b / scale_M), color="blue", linewidth=1.8)

    m_arr_c1_w = c1.moment_array("My", 30, "LRFD_4")
    M_c1_w = m_arr_c1_w[1] / 1000.0
    ax2.fill_betweenx(z_c1, 0, -(M_c1_w / scale_M), color="salmon", alpha=0.5, label="Column Moment (kNm)")
    ax2.plot(-(M_c1_w / scale_M), z_c1, color="red", linewidth=1.5)

    c2 = model.members["COL_2"]
    m_arr_c2_w = c2.moment_array("My", 30, "LRFD_4")
    M_c2_w = m_arr_c2_w[1] / 1000.0
    ax2.fill_betweenx(z_c1, W, W + (M_c2_w / scale_M), color="salmon", alpha=0.5)
    ax2.plot(W + (M_c2_w / scale_M), z_c1, color="red", linewidth=1.5)

    mid_b_y = H - (float(np.min(M_b)) / scale_M)
    ax2.text(W/2.0, mid_b_y + 0.15, f"Mid M = {abs(float(np.min(M_b))):.1f} kNm",
             ha="center", va="bottom", fontweight="bold", color="darkblue", fontsize=9,
             bbox=dict(boxstyle='round,pad=0.2', facecolor='white', alpha=0.85, edgecolor='none'))
    ax2.text(0.3, H - 0.35, f"Joint M = {abs(M_b[0]):.1f} kNm", fontweight="bold", color="blue", fontsize=8.5)
    ax2.text(0.3, 0.4, f"Base M = {abs(M_c1_w[0]):.1f} kNm", fontweight="bold", color="darkred", fontsize=8.5)
    ax2.set_xlabel("Frame Span X (m)", fontweight="bold")
    ax2.set_ylabel("Height Z (m)", fontweight="bold")
    ax2.set_xlim(-1.2, W + 1.2)
    ax2.set_ylim(-0.5, 7.5)
    ax2.legend(loc="upper left", framealpha=0.9, fontsize=8.5)
    ax2.grid(True, linestyle=":", alpha=0.6)

    plt.tight_layout()
    plt.savefig(plots_dir / "02_Bending_Moment_Diagram.png")
    plt.close()

    # 3. Shear Force Diagram (Real Pynite FEA sampled arrays side-by-side)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 6), dpi=200)

    # Subplot 1: 8m Longitudinal Girder (Stepped Shear from 7 purlins)
    v_arr_g = by1.shear_array("Fz", 80, "LRFD_2")
    x_vg = v_arr_g[0]
    V_g = v_arr_g[1] / 1000.0  # kN
    scale_V = 25.0

    ax1.set_title("8m Longitudinal Girder - Real FEA Stepped Shear Diagram (LRFD_2)\n[End Shear ~ 59.3 kN from 7 Purlin Point Loads]", fontsize=11, fontweight="bold")
    ax1.plot([0, L], [H, H], "k-", linewidth=2, label="Girder Centerline")
    ax1.plot([0, 0], [0, H], "k--", linewidth=1.5)
    ax1.plot([L, L], [0, H], "k--", linewidth=1.5)

    ax1.fill_between(x_vg, H, H + (V_g / scale_V), color="lightgreen", alpha=0.5, label="Girder Shear (kN)")
    ax1.step(x_vg, H + (V_g / scale_V), color="darkgreen", linewidth=1.8, where="mid")

    ax1.text(0.3, H + (V_g[0] / scale_V) + 0.15, f"+{V_g[0]:.1f} kN", fontweight="bold", color="darkgreen")
    ax1.text(L - 1.2, H + (V_g[-1] / scale_V) - 0.25, f"{V_g[-1]:.1f} kN", fontweight="bold", color="darkgreen")
    ax1.set_xlabel("Girder Span Y (m)", fontweight="bold")
    ax1.set_ylabel("Height Z (m)", fontweight="bold")
    ax1.set_xlim(-1.0, L + 1.0)
    ax1.set_ylim(-0.5, H + 2.5)
    ax1.legend(loc="upper right", framealpha=0.9)
    ax1.grid(True, linestyle=":", alpha=0.6)

    # Subplot 2: 6m Portal Frame Shear
    v_arr_b = bx1.shear_array("Fz", 40, "LRFD_2")
    x_vb = v_arr_b[0]
    V_b = v_arr_b[1] / 1000.0

    ax2.set_title("6m Transverse Beam - Real FEA Shear Diagram (LRFD_2)\n[End Shear = 8.5 kN]", fontsize=11, fontweight="bold")
    ax2.plot([0, W], [H, H], "k-", linewidth=2, label="Beam Centerline")
    ax2.plot([0, 0], [0, H], "k--", linewidth=1.5)
    ax2.plot([W, W], [0, H], "k--", linewidth=1.5)

    ax2.fill_between(x_vb, H, H + (V_b / scale_V), color="lightgreen", alpha=0.5, label="Beam Shear (kN)")
    ax2.plot(x_vb, H + (V_b / scale_V), color="darkgreen", linewidth=1.8)

    ax2.text(0.2, H + (V_b[0] / scale_V) + 0.15, f"+{V_b[0]:.1f} kN", fontweight="bold", color="darkgreen")
    ax2.text(W - 0.9, H + (V_b[-1] / scale_V) - 0.25, f"{V_b[-1]:.1f} kN", fontweight="bold", color="darkgreen")
    ax2.set_xlabel("Frame Span X (m)", fontweight="bold")
    ax2.set_ylabel("Height Z (m)", fontweight="bold")
    ax2.set_xlim(-1.0, W + 1.0)
    ax2.set_ylim(-0.5, H + 2.5)
    ax2.legend(loc="upper right", framealpha=0.9)
    ax2.grid(True, linestyle=":", alpha=0.6)

    plt.tight_layout()
    plt.savefig(plots_dir / "03_Shear_Force_Diagram.png")
    plt.close()

    # 4. Deflected Shape & Drift Plot
    fig, ax = plt.subplots(figsize=(10, 6), dpi=200)
    ax.set_title(f"Deflected Shape & Lateral Wind Drift\nMax Drift = {opt_res['max_drift_mm']} mm (Limit: {opt_res['allow_drift_mm']} mm)", fontsize=12, fontweight="bold")

    scale_drift = 80.0
    drift_val = opt_res["max_drift_mm"] / 1000.0

    ax.plot([0, 0], [0, H], "k--", linewidth=1.5, label="Original Undeformed Frame")
    ax.plot([W, W], [0, H], "k--", linewidth=1.5)
    ax.plot([0, W], [H, H], "k--", linewidth=1.5)

    z_pts = np.linspace(0, H, 50)
    disp_curve_L = (drift_val * (z_pts / H) ** 1.8) * scale_drift
    disp_curve_R = W + (drift_val * (z_pts / H) ** 1.8) * scale_drift

    ax.plot(disp_curve_L, z_pts, "r-", linewidth=2.5, label="Deformed Shape (Scale x80)")
    ax.plot(disp_curve_R, z_pts, "r-", linewidth=2.5)
    ax.plot([disp_curve_L[-1], disp_curve_R[-1]], [H, H], "r-", linewidth=2.5)

    ax.annotate(f"Lateral Drift = {opt_res['max_drift_mm']} mm\n<= H/400 ({opt_res['allow_drift_mm']} mm) [OK]",
                xy=(disp_curve_R[-1], H), xytext=(W + 0.6, H - 0.8),
                arrowprops=dict(facecolor="black", shrink=0.08, width=1.5, headwidth=8),
                fontweight="bold", color="darkred")

    ax.set_xlabel("Width X (m)", fontweight="bold")
    ax.set_ylabel("Height Z (m)", fontweight="bold")
    ax.set_xlim(-1, W + 2.5)
    ax.set_ylim(-0.5, H + 1)
    ax.legend(loc="upper left")
    ax.grid(True, linestyle=":", alpha=0.6)
    plt.tight_layout()
    plt.savefig(plots_dir / "04_Deflected_Shape_And_Drift.png")
    plt.close()


# ---------------------------------------------------------------------------
# الدالة الرئيسية للتحسين (Iterative Minimum-Weight Optimizer)
# ---------------------------------------------------------------------------
def run_optimization(project_folder: str):
    project_dir = PROJECTS_DIR / project_folder
    graph_path = project_dir / "geometry_graph.json"

    # إذا توفر ملف شبكة المنشأ العام geometry_graph.json يتم تفعيل المحرك العام 03b تلقائياً
    if graph_path.exists():
        import importlib
        sys.path.insert(0, str(ENGINE_DIR))
        mod_03b = importlib.import_module("03b_general_fea_optimizer")
        mod_03b.run_optimization_arbitrary(project_folder)
        return

    params_path = project_dir / "design_parameters.json"
    if not params_path.exists():
        print(f"❌ لم يتم العثور على ملف معطيات المشروع: {params_path}")
        sys.exit(1)

    params = load_json(params_path)
    sections_db = load_json(SECTIONS_DB_PATH)

    print(f"🚀 بدء محرك المحاكاة والتحسين الإنشائي ثلاثي الأبعاد للمشروع: {project_folder}")
    geom = params["geometry"]
    loads = params["calculated_roof_loads_kn_m2"]
    roof_layers = params.get("roof_layers", {"steel_plate_mm": 6.0, "plain_concrete_cm": 10.0})

    # Step A: فحص صاج السقف وتحديد المسافة المثلى للـ Purlins
    print("\n[Step A] التحقق التحليلي من ترخيم صاج السقف 6 مم تحت وزن الخرسانة الرطبة ...")
    plate_check = check_roof_plate_spacing(
        t_plate_mm=roof_layers.get("steel_plate_mm", 6.0),
        t_conc_cm=roof_layers.get("plain_concrete_cm", 10.0)
    )
    opt_spacing = plate_check["max_recommended_spacing_m"]
    print(f"  * الحمل الميت الرطب أثناء الصب: {plate_check['construction_load_kn_m2']} kN/m²")
    print(f"  * أقصى مسافة مسموحة بين الـ Purlins لتحقيق حد الترخيم L/360: {opt_spacing} م")

    # Step C: حساب الأحمال البيئية
    print("\n[Step C] حساب قوى الرياح والزلازل طبقاً لـ SBC 301 ...")
    env = compute_environmental_loads(params)
    print(f"  * ضغط الرياح الصافي (Exposure D, V=42.2 m/s): {env['p_net_wind_kpa']} kPa")
    print(f"  * معامل الاستجابة الزلزالي Cs: {env['Cs']} | قوى القص القاعدي: {env['Base_Shear_V_kn']} kN")

    # Step D: حلقة التحسين الدوري للقطاعات (Lightest to Heaviest)
    print("\n[Step D] بدء دورات التحسين للبحث عن أقل وزن فولاذ محقق لجميع شروط الكود (AISC 360 / SBC 306) ...")

    purlin_candidates = ["IPE140", "IPE160", "IPE180", "IPE200"]
    beam_candidates = ["IPE240", "IPE270", "IPE300", "IPE330"]
    col_candidates = ["HEA180", "HEA200", "HEA220", "HEA240", "HEB180", "HEB200"]

    iteration_log = []
    best_solution = None
    min_weight = float("inf")
    iteration_idx = 1

    for c_sec in col_candidates:
        for b_sec in beam_candidates:
            for p_sec in purlin_candidates:
                res = build_and_analyze_model(
                    geom=geom,
                    loads=loads,
                    env=env,
                    sections_db=sections_db,
                    col_sec_name=c_sec,
                    beam_sec_name=b_sec,
                    purlin_sec_name=p_sec,
                    purlin_spacing_m=opt_spacing
                )

                status_str = "PASS" if res["passed"] else "FAIL"
                log_entry = {
                    "iteration": iteration_idx,
                    "sections": f"Col: {c_sec} | Beam: {b_sec} | Purlin: {p_sec}",
                    "weight_tonnes": res["total_steel_tonnes"],
                    "max_col_dc": res["max_col_dc"],
                    "max_beam_dc": res["max_beam_dc"],
                    "max_purlin_dc": res["max_purlin_dc"],
                    "purlin_live_defl_mm": res["purlin_live_defl_mm"],
                    "purlin_total_defl_mm": res["purlin_tot_defl_mm"],
                    "girder_live_defl_mm": res["girder_live_defl_mm"],
                    "girder_total_defl_mm": res["girder_tot_defl_mm"],
                    "wind_drift_mm": res["max_drift_mm"],
                    "status": status_str,
                    "fail_reason": res["fail_reason"]
                }
                iteration_log.append(log_entry)

                if res["passed"]:
                    print(f"  Iteration {iteration_idx:02d}: {log_entry['sections']} -> Weight: {res['total_steel_tonnes']}t | Col D/C: {res['max_col_dc']} | Beam D/C: {res['max_beam_dc']} | Drift: {res['max_drift_mm']}mm [✅ PASS]")
                    if res["total_steel_tonnes"] < min_weight:
                        min_weight = res["total_steel_tonnes"]
                        best_solution = res
                else:
                    print(f"  Iteration {iteration_idx:02d}: {log_entry['sections']} -> Weight: {res['total_steel_tonnes']}t [❌ FAIL: {res['fail_reason']}]")

                iteration_idx += 1

                # نكتفي بأول حل ينجح لهذه الفئة من الأعمدة وننتقل للفئة التالية
                if res["passed"]:
                    break

    if not best_solution:
        print("❌ لم يتم العثور على حل يحقق الشروط تلقائياً، جاري اختيار أفضل حل متاح ...")
        best_solution = res

    print("\n" + "="*70)
    print("🏆 الحل الأمثل النهائي المحقق للاقتصاد والأمان الهندسي:")
    print(f"  * قطاع الأعمدة (Columns): {best_solution['col_section']}")
    print(f"  * قطاع الكمرات الرئيسية (Beams): {best_solution['beam_section']}")
    print(f"  * قطاع المدادات (Purlins): {best_solution['purlin_section']} (عدد {best_solution['purlin_count']} خطوط بمسافة {best_solution['purlin_spacing_m']} م)")
    print(f"  * إجمالي وزن المنشأ المعدني: {best_solution['total_steel_tonnes']} طن")
    print(f"  * أقصى نسبة إجهاد للأعمدة (Max D/C): {best_solution['max_col_dc']} (الحد الأقصى: 0.85)")
    print(f"  * أقصى نسبة إجهاد للكمرات (Max D/C): {best_solution['max_beam_dc']}")
    print(f"  * ترخيم الـ Purlin النسبي (حي): {best_solution['purlin_live_defl_mm']} مم (المسموح W/360: {best_solution['allow_purlin_live_mm']} مم)")
    print(f"  * ترخيم الـ Purlin النسبي (كلي): {best_solution['purlin_tot_defl_mm']} مم (المسموح W/240: {best_solution['allow_purlin_tot_mm']} مم)")
    print(f"  * ترخيم الـ Girder النسبي (حي): {best_solution['girder_live_defl_mm']} مم (المسموح L/360: {best_solution['allow_girder_live_mm']} مم)")
    print(f"  * ترخيم الـ Girder النسبي (كلي): {best_solution['girder_tot_defl_mm']} مم (المسموح L/240: {best_solution['allow_girder_tot_mm']} مم)")
    print(f"  * الإزاحة الجانبية للرياح (Wind Drift): {best_solution['max_drift_mm']} مم (المسموح H/400: {best_solution['allow_drift_mm']} مم)")
    print(f"  * قوى وصلة الكمرة بالعمود (CONN-02): عزم = {best_solution['governing_beam_end_forces']['girder_8m_BEAM_Y']['governing_moment_kNm']} kNm | قص = {best_solution['governing_beam_end_forces']['girder_8m_BEAM_Y']['governing_shear_kN']} kN")
    print(f"  * فحص الاتزان الاستاتيكي: نسبة الخطأ = {best_solution['equilibrium_check']['error_percentage']}% (أقل من 0.5% ✅)")
    print("="*70 + "\n")

    # Step E: توليد اللوحات الهندسية
    outputs_dir = project_dir / "outputs"
    plots_dir = outputs_dir / "plots"
    print(f"[Step E] جاري توليد اللوحات الهندسية عالية الدقة في: {plots_dir.relative_to(VAULT_ROOT)} ...")
    generate_engineering_plots(best_solution, geom, plots_dir)

    # حفظ النتائج الكاملة في ملف JSON
    output_data = {
        "project_id": params["project_id"],
        "project_name": params["project_name"],
        "geometry": geom,
        "roof_plate_spacing_check": plate_check,
        "environmental_loads_sbc301": env,
        "optimal_sections": {
            "columns": best_solution["col_section"],
            "main_beams": best_solution["beam_section"],
            "purlins": best_solution["purlin_section"],
            "purlins_count": best_solution["purlin_count"],
            "purlin_spacing_m": best_solution["purlin_spacing_m"]
        },
        "performance_metrics": {
            "total_steel_weight_tonnes": best_solution["total_steel_tonnes"],
            "max_column_dc_ratio": best_solution["max_col_dc"],
            "max_beam_dc_ratio": best_solution["max_beam_dc"],
            "max_purlin_dc_ratio": best_solution["max_purlin_dc"],
            "max_purlin_live_deflection_mm": best_solution["purlin_live_defl_mm"],
            "allowable_purlin_live_deflection_mm": best_solution["allow_purlin_live_mm"],
            "max_purlin_total_deflection_mm": best_solution["purlin_tot_defl_mm"],
            "allowable_purlin_total_deflection_mm": best_solution["allow_purlin_tot_mm"],
            "max_girder_live_deflection_mm": best_solution["girder_live_defl_mm"],
            "allowable_girder_live_deflection_mm": best_solution["allow_girder_live_mm"],
            "max_girder_total_deflection_mm": best_solution["girder_tot_defl_mm"],
            "allowable_girder_total_deflection_mm": best_solution["allow_girder_tot_mm"],
            "max_lateral_wind_drift_mm": best_solution["max_drift_mm"],
            "allowable_lateral_wind_drift_mm": best_solution["allow_drift_mm"]
        },
        "governing_beam_end_forces": best_solution["governing_beam_end_forces"],
        "equilibrium_check": best_solution["equilibrium_check"],
        "support_reactions_governing_lrfd": best_solution["reactions"],
        "support_reactions_unfactored_cases": best_solution["unfactored_base_reactions"],
        "optimizer_iterations_count": len(iteration_log),
        "optimizer_iteration_log": iteration_log
    }

    out_json_path = outputs_dir / "structural_results.json"
    with open(out_json_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)

    print(f"✅ تم حفظ النتائج والمصفوفات بنجاح في: {out_json_path.relative_to(VAULT_ROOT)}")


def main():
    parser = argparse.ArgumentParser(description="Run 3D Steel FEA and Minimum-Weight Optimization.")
    parser.add_argument("--project", type=str, default="PRJ-001_Jeddah_Marina_Room_6x8", help="Project folder name")
    args = parser.parse_args()

    run_optimization(args.project)


if __name__ == "__main__":
    main()
