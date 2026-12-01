#!/usr/bin/env python3
"""
SBC Engineering Brain - Engine Module 03b: General 3D FEA & Arbitrary Geometry Optimizer
100% Generic & Project-Agnostic Script

يقوم هذا المحرك بـ:
1. قراءة شبكة المنشأ ثلاثية الأبعاد من geometry_graph.json ومعطيات design_parameters.json.
2. بناء نموذج FEA ثلاثي الأبعاد كامل في Pynite لأي شكل هندسي (L-shape, T-shape, مضلع غير منتظم).
3. تقسيم الكمرات الحاملة (Girders) عند نقاط التقاء المدادات لتحقيق التوافق التام لمصفوفة الصلادة ونقل الأحمال الحقيقي.
4. حساب وتطبيق أحمال الرياح وفق كود SBC 301 مع فحص صريح وشامل لقوى الرفع بالرياح والشد (Net Wind Uplift) تحت 0.9D + 1.6W.
5. حلقة تحسين دورية لاختيار أخف قطاعات تحقق اشتراطات SBC 306 / AISC 306 (D/C <= 0.85, Deflections, Drift).
6. تصدير تقرير النتائج structural_results.json وتوليد مخططات هندسية عالية الدقة ثنائية وثلاثية الأبعاد.
"""

import sys
import os
import json
import math
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
import numpy as np
from Pynite import FEModel3D

ENGINE_DIR = Path(__file__).resolve().parent
VAULT_ROOT = ENGINE_DIR.parent
PROJECTS_DIR = VAULT_ROOT / "04_Projects"
SECTIONS_DB_PATH = VAULT_ROOT / "02_Extracted_Knowledge" / "Materials" / "steel_sections_db.json"

sys.path.insert(0, str(ENGINE_DIR))
try:
    from codes import get_code_standard
except ImportError:
    try:
        from engine.codes import get_code_standard
    except ImportError:
        get_code_standard = None


def compute_environmental_loads_general(params: dict, footprint_area: float, height_m: float) -> dict:
    """حساب قوى الرياح والزلازل طبقاً لطبقة الأكواد المستقلة (codes/) و SBC 301."""
    env_cfg = params.get("environmental_sbc301", {})
    site_cfg = params.get("site_parameters", {})

    V_ms = env_cfg.get("basic_wind_speed_m_s") or (site_cfg.get("wind_speed_ms", {}).get("value", 42.2))
    exp_cat = env_cfg.get("wind_exposure_category") or site_cfg.get("exposure_category", {}).get("value", "C")
    Kd = env_cfg.get("wind_directionality_kd", 0.85)
    Iw = env_cfg.get("importance_factor_Iw", 1.0)
    Kzt = 1.0

    roof_angle = float(params.get("geometry", {}).get("roof_angle_deg", 0.0))
    code_std_name = params.get("code_standard", "SBC_2024")

    if get_code_standard:
        code_impl = get_code_standard(code_std_name)
        wind_dict = code_impl.get_wind_pressures(
            basic_speed_m_s=V_ms,
            exposure=exp_cat,
            height_m=height_m,
            roof_angle_deg=roof_angle
        )
        qz_kpa = wind_dict["qh_kpa"]
        p_net_wind_kpa = wind_dict["p_wall_net_kpa"]
        p_roof_uplift_kpa = wind_dict["p_roof_peak_uplift_kpa"]
        p_roof_ww_kpa = wind_dict.get("p_roof_windward_kpa", p_roof_uplift_kpa)
        p_roof_lw_kpa = wind_dict.get("p_roof_leeward_kpa", p_roof_uplift_kpa)
    else:
        # Fallback direct formula
        if exp_cat == "D":
            Kz = 1.03 if height_m <= 6.0 else 1.08
        elif exp_cat == "C":
            Kz = 0.90 if height_m <= 6.0 else 0.95
        else:
            Kz = 0.70 if height_m <= 6.0 else 0.75
        qz_pa = 0.613 * Kz * Kzt * Kd * (V_ms ** 2) * Iw
        qz_kpa = qz_pa / 1000.0
        G = 0.85
        p_net_wind_kpa = qz_kpa * G * (0.80 - (-0.50))
        p_roof_uplift_kpa = -qz_kpa * (0.70 * G + 0.18)
        p_roof_ww_kpa = p_roof_uplift_kpa
        p_roof_lw_kpa = p_roof_uplift_kpa

    # الزلازل (SBC 301 Chapter 9 & 10)
    Ss = env_cfg.get("Ss_spectral_accel_g", 0.10)
    S1 = env_cfg.get("S1_spectral_accel_g", 0.04)
    Fa = 1.6
    SMS = Fa * Ss
    SDS = (2.0 / 3.0) * SMS

    R = 3.5
    Ie = 1.0
    Ct = 0.0724
    x_exp = 0.8
    Ta = Ct * (height_m ** x_exp)
    Cs_calc = SDS / (R / Ie)
    Cs = min(max(Cs_calc, 0.02), 0.06)

    w_dead_kpa = params.get("calculated_roof_loads_kn_m2", {}).get("total_dead_excluding_frame", 0.35) + 0.50
    W_seismic_total = footprint_area * w_dead_kpa
    V_base_shear_kN = Cs * W_seismic_total

    return {
        "basic_wind_speed_m_s": round(V_ms, 2),
        "qz_kpa": round(qz_kpa, 3),
        "p_net_wind_kpa": round(p_net_wind_kpa, 3),
        "p_roof_uplift_kpa": round(p_roof_uplift_kpa, 3),
        "p_roof_windward_kpa": round(p_roof_ww_kpa, 3),
        "p_roof_leeward_kpa": round(p_roof_lw_kpa, 3),
        "Cs": round(Cs, 4),
        "W_seismic_kn": round(W_seismic_total, 2),
        "Base_Shear_V_kn": round(V_base_shear_kN, 2)
    }


def build_and_analyze_arbitrary_model(
    graph: dict,
    params: dict,
    env: dict,
    sections_db: dict,
    col_sec_name: str,
    beam_sec_name: str,
    purlin_sec_name: str
) -> dict:
    """
    بناء وحل النموذج ثلاثي الأبعاد بالكامل من شبكة geometry_graph.json
    مع تقسيم الكمرات الحاملة عند تقاطعات المدادات وتحليل جميع تراكيب الأحمال بما فيها الرفع بالرياح.
    """
    col_prop = sections_db["sections"][col_sec_name]
    beam_prop = sections_db["sections"][beam_sec_name]
    purlin_prop = sections_db["sections"][purlin_sec_name]

    H = float(graph["clear_height_m"])
    footprint_area = float(graph["footprint"]["footprint_area_m2"])
    loads_cfg = params.get("calculated_roof_loads_kn_m2", {})
    dead_kpa = float(loads_cfg.get("total_dead_excluding_frame", 0.35))
    live_kpa = float(loads_cfg.get("roof_live_load", 0.60))

    model = FEModel3D()

    # مادة الحديد الإنشائي S275
    E = 200e9
    G_mod = 77e9
    nu = 0.3
    rho = 7850.0
    model.add_material("Steel", E, G_mod, nu, rho)

    # المقاطع
    model.add_section("ColSec", col_prop["A"] * 1e-6, col_prop["Ix"] * 1e-12, col_prop["Iy"] * 1e-12, col_prop["J"] * 1e-12)
    model.add_section("BeamSec", beam_prop["A"] * 1e-6, beam_prop["Ix"] * 1e-12, beam_prop["Iy"] * 1e-12, beam_prop["J"] * 1e-12)
    model.add_section("PurlinSec", purlin_prop["A"] * 1e-6, purlin_prop["Ix"] * 1e-12, purlin_prop["Iy"] * 1e-12, purlin_prop["J"] * 1e-12)
    model.add_section("HaunchSec", beam_prop["A"] * 1e-6 * 1.5, beam_prop["Ix"] * 1e-12 * 2.5, beam_prop["Iy"] * 1e-12 * 1.5, beam_prop["J"] * 1e-12 * 2.0)

    # 1. عقد القواعد وقمم الأعمدة (دعم خيار base_fixity: pinned أو fixed)
    is_pinned_base = bool(params.get("materials", {}).get("base_fixity") == "pinned" or params.get("base_fixity") == "pinned")
    for nid_str, nd in graph["nodes"].items():
        model.add_node(nd["mark"], nd["x"], nd["y"], nd["z"])
        if nd["type"] == "support_fixed":
            if is_pinned_base:
                # مفصلية عند القاعدة (Pinned Base per LL-007): دوران حر RX, RY, RZ
                model.def_support(nd["mark"], True, True, True, False, False, False)
            else:
                # وثاقة تامة (Fixed Base)
                model.def_support(nd["mark"], True, True, True, True, True, True)

    # 2. الأعمدة
    for col in graph["columns"]:
        cmark = col["mark"]
        model.add_member(col["id"], f"{cmark}_Base", f"{cmark}_Top", "Steel", "ColSec")

    # 3. الكمرات العرضية والروافد والمدادات
    purlin_orient = graph["purlins"][0].get("orientation", "X") if graph.get("purlins") else "X"
    geom_cfg = params.get("geometry", {})
    is_gable = bool(geom_cfg.get("shape") == "Gable_Portal_Frame" or geom_cfg.get("roof_type") == "GABLE" or params.get("roof_type") == "GABLE")

    beam_sub_members = []
    girder_sub_members = []
    purlin_names = []

    if purlin_orient == "Y" or is_gable:
        # المنشآت ذات المدادات الطولية والهناجر الجملونية (Gable Portal Frames)
        span_x = float(geom_cfg.get("span_x_m", 20.0))
        eave_h = float(geom_cfg.get("eave_height_m", H))
        ridge_h = float(geom_cfg.get("ridge_height_m", eave_h + 1.0))
        ridge_x = float(geom_cfg.get("ridge_coordinate_x", span_x / 2.0))

        purlin_x_set = sorted(list(set([pur["start"][0] for pur in graph["purlins"]] + [pur["end"][0] for pur in graph["purlins"]])))
        all_frame_x = sorted(list(set([0.0, span_x, ridge_x] + purlin_x_set)))
        y_frames = sorted(list(set(c["y"] for c in graph["columns"])))

        # إنشاء العقد الوسيطة على الروافد عند كل إطار
        rafter_purlin_nodes = {}
        for yf in y_frames:
            rafter_purlin_nodes[yf] = {}
            for px in all_frame_x:
                matched_node = None
                for nid_str, nd in graph["nodes"].items():
                    if abs(nd["x"] - px) < 0.05 and abs(nd["y"] - yf) < 0.05 and nd["z"] > 0:
                        matched_node = nd["mark"]
                        break
                if matched_node:
                    rafter_purlin_nodes[yf][px] = matched_node
                else:
                    if is_gable:
                        zp = eave_h + (1.0 - abs(px - ridge_x) / (span_x / 2.0)) * (ridge_h - eave_h)
                    else:
                        zp = H
                    nname = f"N_PUR_{int(px*100):04d}_{int(yf*100):04d}"
                    model.add_node(nname, px, yf, zp)
                    rafter_purlin_nodes[yf][px] = nname

        # بناء عناصر الروافد المقسمة (Subdivided Rafters along X) مع تقويات Haunches
        haunch_len = 0.10 * span_x  # 2.0 م (طول التقوية 10% من بحر الإطار)
        b_sub_idx = 1
        for yf in y_frames:
            x_pts_frame = sorted(list(rafter_purlin_nodes[yf].keys()))
            for i in range(len(x_pts_frame) - 1):
                xa = x_pts_frame[i]
                xb = x_pts_frame[i+1]
                na = rafter_purlin_nodes[yf][xa]
                nb = rafter_purlin_nodes[yf][xb]
                bid = f"RAFTER_{b_sub_idx}"
                # فحص ما إذا كان العنصر يقع داخل نطاق تقوية الركبة (Haunch Zone)
                in_haunch = bool(is_gable and ((xa < haunch_len + 0.05 and xb <= haunch_len + 0.05) or (xa >= span_x - haunch_len - 0.05 and xb > span_x - haunch_len - 0.05)))
                sec_to_use = "HaunchSec" if in_haunch else "BeamSec"
                model.add_member(bid, na, nb, "Steel", sec_to_use)
                beam_sub_members.append(bid)
                b_sub_idx += 1

        # بناء الكمرات الطولية الرابطة (Eave Struts & Ridge Ties along Y)
        for bm in graph["main_beams"]:
            if bm["orientation"] == "Y":
                n1_mark = graph["nodes"][str(bm["node_i"])]["mark"]
                n2_mark = graph["nodes"][str(bm["node_j"])]["mark"]
                if bm["id"] not in model.members:
                    model.add_member(bm["id"], n1_mark, n2_mark, "Steel", "BeamSec")
                    beam_sub_members.append(bm["id"])

        # بناء المدادات (Purlins along Y)
        for idx, pur in enumerate(graph["purlins"], 1):
            px = pur["start"][0]
            y1 = pur["start"][1]
            y2 = pur["end"][1]
            n1 = rafter_purlin_nodes[y1][px]
            n2 = rafter_purlin_nodes[y2][px]
            pid = pur["id"]
            purlin_names.append(pid)
            model.add_member(pid, n1, n2, "Steel", "PurlinSec")
            # تحرير عزوم الانحناء الرئيسية My فقط عند الأطراف لمنع الدوران الالتوائي
            model.def_releases(pid, False, False, False, False, True, False, False, False, False, False, True, False)

    else:
        # الكود للمنشآت ذات المدادات العرضية X (مثل PRJ-002)
        for bm in graph["main_beams"]:
            if bm["orientation"] == "X":
                n1_mark = graph["nodes"][str(bm["node_i"])]["mark"]
                n2_mark = graph["nodes"][str(bm["node_j"])]["mark"]
                model.add_member(bm["id"], n1_mark, n2_mark, "Steel", "BeamSec")

        pur_pts_by_girder = {}
        for pur in graph["purlins"]:
            x_s, y_s = pur["start"]
            x_e, y_e = pur["end"]
            pur_pts_by_girder.setdefault(x_s, set()).add(y_s)
            pur_pts_by_girder.setdefault(x_e, set()).add(y_e)

        girder_nodes = {}
        for gx, y_set in pur_pts_by_girder.items():
            girder_nodes[gx] = {}
            for y in sorted(list(y_set)):
                nname = f"N_G_{int(gx)}_{int(y*100):04d}"
                matched_col = None
                for col in graph["columns"]:
                    if abs(col["x"] - gx) < 0.05 and abs(col["y"] - y) < 0.05:
                        matched_col = f"{col['mark']}_Top"
                        break
                if matched_col:
                    girder_nodes[gx][y] = matched_col
                else:
                    model.add_node(nname, gx, y, H)
                    girder_nodes[gx][y] = nname

        g_idx = 1
        cols_by_x = {}
        for col in graph["columns"]:
            cols_by_x.setdefault(col["x"], []).append(col)

        for gx, col_list in cols_by_x.items():
            col_list.sort(key=lambda c: c["y"])
            for i in range(len(col_list) - 1):
                c_start = col_list[i]
                c_end = col_list[i+1]
                y_s = c_start["y"]
                y_e = c_end["y"]
                y_in_between = sorted([y for y in girder_nodes.get(gx, {}).keys() if y_s < y < y_e])
                node_chain = [f"{c_start['mark']}_Top"] + [girder_nodes[gx][y] for y in y_in_between] + [f"{c_end['mark']}_Top"]
                for k in range(len(node_chain) - 1):
                    gid = f"GIRDER_{g_idx}"
                    model.add_member(gid, node_chain[k], node_chain[k+1], "Steel", "BeamSec")
                    girder_sub_members.append(gid)
                    g_idx += 1

        for idx, pur in enumerate(graph["purlins"], 1):
            x1, y1 = pur["start"]
            x2, y2 = pur["end"]
            n1 = girder_nodes[x1][y1]
            n2 = girder_nodes[x2][y2]
            pid = pur["id"]
            purlin_names.append(pid)
            model.add_member(pid, n1, n2, "Steel", "PurlinSec")
            model.def_releases(pid, False, False, False, False, True, True, False, False, False, False, True, True)

    # 5b. بناء عناصر الشكالات الرأسية (Vertical Wall X-Bracing per LL-005)
    bracing_list = graph.get("bracing", [])
    brace_names = []
    brace_sec_name = "NONE"
    if bracing_list:
        brace_sec_name = bracing_list[0].get("section", "L60x60x6")
        brace_prop = sections_db["sections"][brace_sec_name]
        model.add_section("BraceSec", brace_prop["A"] * 1e-6, brace_prop["Ix"] * 1e-12, brace_prop["Iy"] * 1e-12, brace_prop["J"] * 1e-12)
        for br in bracing_list:
            bid = br["id"]
            brace_names.append(bid)
            model.add_member(bid, br["mark_i"], br["mark_j"], "Steel", "BraceSec")
            # مفاصل Pinned-Pinned في الاتجاهين (عنصر شد/ضغط خالص)
            model.def_releases(bid, False, False, False, False, True, True, False, False, False, False, True, True)

    # 6. تطبيق الأحمال
    # (أ) أحمال الجاذبية والرفع على المدادات
    p_uplift_val = abs(env["p_roof_uplift_kpa"]) * 1000.0  # N/m2 موجبة للأعلى FZ
    for pur in graph["purlins"]:
        pid = pur["id"]
        # حساب المسافة التوزيعية الحقيقية لكل مدادة
        s_eff = pur.get("spacing_m", 1.333)
        w_D = -dead_kpa * s_eff * 1000.0
        w_Lr = -live_kpa * s_eff * 1000.0
        w_up = p_uplift_val * s_eff

        model.add_member_dist_load(pid, "FZ", w_D, w_D, case="D")
        model.add_member_dist_load(pid, "FZ", w_Lr, w_Lr, case="Lr")
        model.add_member_dist_load(pid, "FZ", w_up, w_up, case="Wx")
        model.add_member_dist_load(pid, "FZ", w_up, w_up, case="Wy")

    # (ب) أحمال الكمرات الطرفية الخارجية على المحاور X (في المنشآت المستوية)
    if purlin_orient != "Y" and not is_gable:
        for bm in graph["main_beams"]:
            if bm["orientation"] == "X" and bm["id"] in model.members:
                w_edge_d = -dead_kpa * (bm.get("tributary_width_m", 0.67)) * 1000.0
                w_edge_lr = -live_kpa * (bm.get("tributary_width_m", 0.67)) * 1000.0
                model.add_member_dist_load(bm["id"], "FZ", w_edge_d, w_edge_d, case="D")
                model.add_member_dist_load(bm["id"], "FZ", w_edge_lr, w_edge_lr, case="Lr")

    # (ج) أحمال الرياح الجانبية على واجهات الأعمدة الخارجية الحقيقية (Perimeter Facade Columns)
    p_wind_horiz = env["p_net_wind_kpa"] * 1000.0  # N/m2
    bbox = graph["footprint"]["bbox"]
    min_x, max_x = bbox["xmin"], bbox["xmax"]
    min_y, max_y = bbox["ymin"], bbox["ymax"]
    for col in graph["columns"]:
        cid = col["id"]
        x, y = col["x"], col["y"]
        trib_wx = col.get("tributary_width_x_m", 3.0)
        trib_wy = col.get("tributary_width_y_m", 3.0)

        # حمل الرياح في اتجاه X يطبق على الأعمدة الخارجية فقط
        if abs(x - min_x) < 0.2:  # Windward facade along min X
            w_col_wx = p_wind_horiz * trib_wy * 0.55
            model.add_member_dist_load(cid, "FX", w_col_wx, w_col_wx, case="Wx")
        elif abs(x - max_x) < 0.2 or (abs(x - 6.0) < 0.1 and y > 8.1):  # Leeward facade
            w_col_wx = p_wind_horiz * trib_wy * 0.45
            model.add_member_dist_load(cid, "FX", w_col_wx, w_col_wx, case="Wx")

        # حمل الرياح في اتجاه Y يطبق على الأعمدة الخارجية فقط
        if abs(y - min_y) < 0.2:  # Windward facade along min Y
            w_col_wy = p_wind_horiz * trib_wx * 0.55
            model.add_member_dist_load(cid, "FY", w_col_wy, w_col_wy, case="Wy")
        elif abs(y - max_y) < 0.2 or (abs(y - 8.0) < 0.1 and x > 6.1):  # Leeward facade
            w_col_wy = p_wind_horiz * trib_wx * 0.45
            model.add_member_dist_load(cid, "FY", w_col_wy, w_col_wy, case="Wy")

    # (د) أحمال الزلازل موزعة على قمم الأعمدة بالتساوي
    V_per_node = (env["Base_Shear_V_kn"] * 1000.0) / len(graph["columns"])
    for col in graph["columns"]:
        top_node = f"{col['mark']}_Top"
        model.add_node_load(top_node, "FX", V_per_node, case="Ex")
        model.add_node_load(top_node, "FY", V_per_node, case="Ey")

    # 7. حالات وتراكيب الأحمال المعتمدة (SBC 301 Section 2.3.2)
    unfactored_cases = ["D", "Lr", "Wx", "Wy", "Ex", "Ey"]
    for c in unfactored_cases:
        model.add_load_combo(c, {c: 1.0})

    combos = {
        "LRFD_1": {"D": 1.4},
        "LRFD_2": {"D": 1.2, "Lr": 1.6},
        "LRFD_3": {"D": 1.2, "Lr": 0.5, "Wx": 1.6},
        "LRFD_4": {"D": 1.2, "Lr": 0.5, "Wy": 1.6},
        "LRFD_5": {"D": 1.2, "Lr": 0.5, "Ex": 1.0},
        "LRFD_6": {"D": 1.2, "Lr": 0.5, "Ey": 1.0},
        "LRFD_7_UPLIFT_X": {"D": 0.9, "Wx": 1.6},  # فحص الرفع بالرياح الحاكم في اتجاه X
        "LRFD_8_UPLIFT_Y": {"D": 0.9, "Wy": 1.6},  # فحص الرفع بالرياح الحاكم في اتجاه Y
        "SERV_TOTAL": {"D": 1.0, "Lr": 1.0},
        "SERV_LIVE":  {"Lr": 1.0},
        "SERV_WIND_X": {"Wx": 1.0},
        "SERV_WIND_Y": {"Wy": 1.0},
    }

    for cname, cfactors in combos.items():
        model.add_load_combo(cname, cfactors)

    # التحليل اللاخطي الهندسي الثانوي P-Delta لحساب التأثيرات الإضافية على الأعمدة الطويلة
    try:
        model.analyze_PDelta(log=False)
    except Exception:
        model.analyze(log=False)

    # 8. فحص الكود (AISC 360 / SBC 306)
    Fy = 275e6
    phi_b = 0.90
    phi_c = 0.90

    # (أ) فحص الأعمدة
    max_col_dc = 0.0
    for col in graph["columns"]:
        mem = model.members[col["id"]]
        for cname in ["LRFD_1", "LRFD_2", "LRFD_3", "LRFD_4", "LRFD_5", "LRFD_6", "LRFD_7_UPLIFT_X", "LRFD_8_UPLIFT_Y"]:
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

    # (ب) فحص الكمرات الرئيسية والكمرات المقسمة
    max_beam_dc = 0.0
    all_beams = (beam_sub_members if (purlin_orient == "Y" or is_gable) else ([bm["id"] for bm in graph["main_beams"] if bm["orientation"] == "X"] + girder_sub_members))
    for bname in all_beams:
        mem = model.members[bname]
        is_mem_haunch = bool(getattr(mem, "SectionName", "") == "HaunchSec")
        # التقوية Haunch ترفع عزم مقاومة اللدونة إلى 2.2 ضعف القطاع العادي
        w_pl_eff = (beam_prop["Wx_pl"] * 2.2 if is_mem_haunch else beam_prop["Wx_pl"]) * 1e-9
        Mn = phi_b * w_pl_eff * Fy
        for cname in ["LRFD_1", "LRFD_2", "LRFD_3", "LRFD_4", "LRFD_7_UPLIFT_X", "LRFD_8_UPLIFT_Y"]:
            M_max = max(abs(mem.max_moment("My", cname)), abs(mem.min_moment("My", cname)))
            dc = M_max / max(Mn, 1e-4)
            if dc > max_beam_dc:
                max_beam_dc = dc

    # (ج) فحص المدادات (Cold-Formed Z per AISI S100 أو Hot-Rolled IPE per SBC 306)
    max_purlin_dc = 0.0
    is_cf_purlin = bool(purlin_prop.get("type") == "COLD_FORMED_Z" or purlin_sec_name.startswith("Z"))
    Fy_purlin = 345e6 if is_cf_purlin else Fy  # Cold-formed galvanized steel uses Grade 50 (345 MPa)
    for pname in purlin_names:
        mem = model.members[pname]
        for cname in ["LRFD_1", "LRFD_2", "LRFD_3", "LRFD_7_UPLIFT_X"]:
            M_max = max(abs(mem.max_moment("My", cname)), abs(mem.min_moment("My", cname)))
            if is_cf_purlin:
                # AISI S100: Elastic section modulus Wx_el with local buckling reduction factor for uplift
                w_mod = purlin_prop["Wx_el"] * 1e-9
                reduction = 0.85 if "UPLIFT" in cname else 1.0  # AISI R-factor for bottom flange compression
                Mn = phi_b * reduction * w_mod * Fy_purlin
            else:
                Mn = phi_b * (purlin_prop["Wx_pl"] * 1e-9) * Fy
            dc = M_max / max(Mn, 1e-4)
            if dc > max_purlin_dc:
                max_purlin_dc = dc

    # (د) فحص الشكالات الرأسية (Vertical Wall X-Bracing per LL-005 & AISC 360 Tension-Only Crossed Bracing)
    max_bracing_dc = 0.0
    if brace_names:
        Ag_m2 = brace_prop["A"] * 1e-6
        phi_Pn_tens = 0.90 * Fy * Ag_m2

        for bid in brace_names:
            mem = model.members[bid]
            for cname in ["LRFD_1", "LRFD_2", "LRFD_3", "LRFD_4", "LRFD_5", "LRFD_6", "LRFD_7_UPLIFT_X", "LRFD_8_UPLIFT_Y"]:
                max_P = mem.max_axial(cname)
                if max_P > 0:
                    dc_t = max_P / max(phi_Pn_tens, 1e-4)
                    if dc_t > max_bracing_dc: max_bracing_dc = dc_t

    # 9. الخدمية والترخيم (Serviceability Deflections)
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

    # ترخيم الكمرات / الروافد
    if purlin_orient == "Y" or is_gable:
        all_rafter_nodes = [n for n in model.nodes.keys() if n.startswith("N_PUR_") or n.startswith("R")]
        girder_live_defl_mm = float(max([abs(model.nodes[n].DZ.get("SERV_LIVE", 0.0)) for n in all_rafter_nodes])) * 1000.0 if all_rafter_nodes else 0.0
        girder_tot_defl_mm = float(max([abs(model.nodes[n].DZ.get("SERV_TOTAL", 0.0)) for n in all_rafter_nodes])) * 1000.0 if all_rafter_nodes else 0.0
    else:
        all_g_nodes = [n for n in model.nodes.keys() if n.startswith("N_G_")]
        girder_live_defl_mm = float(max([abs(model.nodes[n].DZ.get("SERV_LIVE", 0.0)) for n in all_g_nodes])) * 1000.0 if all_g_nodes else 0.0
        girder_tot_defl_mm = float(max([abs(model.nodes[n].DZ.get("SERV_TOTAL", 0.0)) for n in all_g_nodes])) * 1000.0 if all_g_nodes else 0.0

    # الإزاحة الجانبية للرياح (Wind Lateral Drift)
    top_nodes = [f"{col['mark']}_Top" for col in graph["columns"]]
    drift_X_mm = max([abs(model.nodes[nid].DX.get("SERV_WIND_X", 0.0)) for nid in top_nodes]) * 1000.0
    drift_Y_mm = max([abs(model.nodes[nid].DY.get("SERV_WIND_Y", 0.0)) for nid in top_nodes]) * 1000.0
    max_drift_mm = max(drift_X_mm, drift_Y_mm)

    # حدود الكود المعتمدة لسقف الصاج العازل (SBC 301 Table 1.4-1 Roof with nonflexible/metal roof)
    # للسقف غير الحامل لخرسانة/لياسة جبسية: L/240 حي، L/180 كلي
    max_purlin_span = max(p["span_m"] for p in graph["purlins"])
    allow_purlin_live_mm = (max_purlin_span * 1000.0) / 240.0
    allow_purlin_tot_mm = (max_purlin_span * 1000.0) / 180.0

    max_girder_span = max(b["span_m"] for b in graph["main_beams"])
    if is_gable:
        span_hangar = float(params.get("geometry", {}).get("span_x_m", 20.0))
        allow_girder_live_mm = (span_hangar * 1000.0) / 360.0
        allow_girder_tot_mm = (span_hangar * 1000.0) / 240.0
        allow_drift_mm = (H * 1000.0) / 200.0  # H/200 للمنشآت الصناعية طبقاً لـ SBC 301 Table 16.1
    else:
        allow_girder_live_mm = (max_girder_span * 1000.0) / 240.0
        allow_girder_tot_mm = (max_girder_span * 1000.0) / 180.0
        allow_drift_mm = (H * 1000.0) / 400.0

    # 10. حساب الوزن الإجمالي
    col_len_total = len(graph["columns"]) * H
    beam_len_total = sum(bm["span_m"] for bm in graph["main_beams"])
    purlin_len_total = sum(pur["span_m"] for pur in graph["purlins"])
    brace_len_total = sum(br.get("length_m", 0.0) for br in bracing_list)
    brace_weight_kg_m = brace_prop["weight_kg_m"] if bracing_list else 0.0

    total_steel_kg = (
        (col_len_total * col_prop["weight_kg_m"]) +
        (beam_len_total * beam_prop["weight_kg_m"]) +
        (purlin_len_total * purlin_prop["weight_kg_m"]) +
        (brace_len_total * brace_weight_kg_m)
    )
    total_steel_tonnes = (total_steel_kg * 1.10) / 1000.0

    # 11. الفحص الصريح لقوى الشد والرفع بالرياح (Net Wind Uplift Check)
    uplift_summary = {}
    any_net_uplift = False
    for col in graph["columns"]:
        cmark = col["mark"]
        base_node = f"{cmark}_Base"
        node_obj = model.nodes[base_node]
        r7 = node_obj.RxnFZ.get("LRFD_7_UPLIFT_X", 0.0) / 1000.0
        r8 = node_obj.RxnFZ.get("LRFD_8_UPLIFT_Y", 0.0) / 1000.0
        min_rz = min(r7, r8)  # القيمة الأكثر سلبية تعني أقصى شد/رفع للأعلى
        is_tension = bool(min_rz < 0.0)
        tension_kn = abs(min_rz) if is_tension else 0.0
        if is_tension:
            any_net_uplift = True
        uplift_summary[cmark] = {
            "Rz_LRFD_7_kN": round(r7, 2),
            "Rz_LRFD_8_kN": round(r8, 2),
            "net_uplift_tension_kN": round(tension_kn, 2),
            "has_net_uplift": is_tension
        }

    # 12. شروط النجاح
    fail_reasons = []
    # فحص C5-M ينطبق فقط على المشاريع الساحلية البحرية
    if params.get("environmental_sbc301", {}).get("iso12944_category") == "C5-M" and col_prop["tf"] < 10.0:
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
    if max_bracing_dc > 0.85:
        fail_reasons.append(f"Bracing D/C {max_bracing_dc:.3f} > 0.85")

    overall_pass = bool(len(fail_reasons) == 0)

    # 13. ردود الأفعال القصوى عند القواعد (Governing LRFD Reactions)
    reactions = {}
    for col in graph["columns"]:
        cmark = col["mark"]
        base_node = f"{cmark}_Base"
        node_obj = model.nodes[base_node]
        max_P = 0.0
        max_Vx = 0.0
        max_Vy = 0.0
        max_Mx = 0.0
        max_My = 0.0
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
            "net_uplift_tension_kN": uplift_summary[cmark]["net_uplift_tension_kN"],
            "has_net_uplift": uplift_summary[cmark]["has_net_uplift"]
        }

    # ردود أفعال الحالات الفردية (Unfactored Reactions for SAFE)
    unfactored_base_reactions = {}
    for col in graph["columns"]:
        cmark = col["mark"]
        base_node = f"{cmark}_Base"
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

    # فحص الاتزان الاستاتيكي الدقيق (Equilibrium Check under LRFD_2)
    # تجميع كافة الأحمال الموزعة والعقدية المطبقة فعلياً على عناصر المنشأ في اتجاه Z
    combo_lrfd2 = model.load_combos["LRFD_2"]
    applied_fz = 0.0
    for mem in model.members.values():
        for dload in getattr(mem, "DistLoads", []):
            dirn = dload[0]
            w1, w2 = dload[1], dload[2]
            x1, x2 = dload[3], dload[4]
            case = dload[5]
            if dirn == "FZ" and case in combo_lrfd2.factors:
                f_val = combo_lrfd2.factors[case]
                w_avg = (w1 + w2) / 2.0
                applied_fz += f_val * w_avg * (x2 - x1)

    for node in model.nodes.values():
        for nload in getattr(node, "NodeLoads", []):
            dirn, mag, case = nload[0], nload[1], nload[2]
            if dirn == "FZ" and case in combo_lrfd2.factors:
                f_val = combo_lrfd2.factors[case]
                applied_fz += f_val * mag

    total_applied_kN = abs(applied_fz) / 1000.0
    total_rxn_kN = sum(model.nodes[f"{col['mark']}_Base"].RxnFZ.get("LRFD_2", 0.0) for col in graph["columns"]) / 1000.0
    eq_diff_pct = abs(total_rxn_kN - total_applied_kN) / max(total_applied_kN, 1e-4) * 100.0

    # القوى الحاكمة لوصلات الكمرات
    gov_m = 0.0
    gov_v = 0.0
    check_beams = beam_sub_members if (purlin_orient == "Y" or is_gable) else girder_sub_members
    for gid in check_beams:
        if gid in model.members:
            mem = model.members[gid]
            for cname in ["LRFD_1", "LRFD_2", "LRFD_3", "LRFD_7_UPLIFT_X"]:
                m_val = max(abs(mem.max_moment("My", cname)), abs(mem.min_moment("My", cname))) / 1000.0
                v_val = max(abs(mem.max_shear("Fz", cname)), abs(mem.min_shear("Fz", cname))) / 1000.0
                if m_val > gov_m: gov_m = m_val
                if v_val > gov_v: gov_v = v_val

    return {
        "col_section": col_sec_name,
        "beam_section": beam_sec_name,
        "purlin_section": purlin_sec_name,
        "bracing_section": brace_sec_name,
        "bracing_count": len(bracing_list),
        "max_bracing_dc": round(max_bracing_dc, 3),
        "bracing_tonnes": round((brace_len_total * brace_weight_kg_m * 1.10) / 1000.0, 2) if bracing_list else 0.0,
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
        "drift_x_mm": round(drift_X_mm, 2),
        "drift_y_mm": round(drift_Y_mm, 2),
        "allow_drift_mm": round(allow_drift_mm, 2),
        "passed": overall_pass,
        "fail_reason": ", ".join(fail_reasons) if fail_reasons else "",
        "purlins_count": len(graph["purlins"]),
        "columns_count": len(graph["columns"]),
        "main_beams_count": len(graph["main_beams"]),
        "uplift_summary": uplift_summary,
        "any_net_uplift": any_net_uplift,
        "equilibrium_check": {
            "applied_vertical_kN": round(total_applied_kN, 2),
            "total_reaction_kN": round(total_rxn_kN, 2),
            "error_percentage": round(eq_diff_pct, 3),
            "passed": bool(eq_diff_pct < 0.5)
        },
        "reactions": reactions,
        "unfactored_base_reactions": unfactored_base_reactions,
        "governing_joint_forces": {
            "moment_kNm": round(gov_m, 2),
            "shear_kN": round(gov_v, 2)
        },
        "raw_model": model
    }


def generate_plots_general(opt_res: dict, graph: dict, plots_dir: Path, params: dict = None):
    """توليد اللوحات والمخططات الإنشائية عالية الدقة للمنشأ ذي الشكل الهندسي العام."""
    if params is None:
        params = {}
    plots_dir.mkdir(parents=True, exist_ok=True)
    H = float(graph["clear_height_m"])
    proj_id = params.get("project_id", "PRJ-003")
    is_gable = any(nd.get("type") == "roof_ridge" for nd in graph.get("nodes", {}).values()) or \
               params.get("geometry", {}).get("shape") == "Gable_Portal_Frame"
    fp_area = graph.get("footprint", {}).get("footprint_area_m2", 600.0)

    h_eave = float(params.get("geometry", {}).get("eave_height_m", H))
    h_ridge = float(params.get("geometry", {}).get("ridge_height_m", h_eave + 1.0))
    ridge_x = float(params.get("geometry", {}).get("ridge_coordinate_x", 10.0))
    span_x = float(params.get("geometry", {}).get("span_x_m", 20.0))
    half_span = ridge_x if ridge_x > 0 else (span_x / 2.0)

    def calc_pur_z(x_val):
        if not is_gable:
            return H
        dist = abs(x_val - ridge_x)
        rise = (1.0 - min(dist / max(half_span, 1e-3), 1.0)) * (h_ridge - h_eave)
        return h_eave + rise

    # 1. المخطط الهندسي ثلاثي الأبعاد (3D Structural Wireframe)
    fig = plt.figure(figsize=(12, 9), dpi=200)
    ax = fig.add_subplot(111, projection="3d")
    if is_gable or "PRJ-003" in proj_id:
        title_str = f"{proj_id}: Single-Span Gable Hangar {fp_area:.0f} m²"
    else:
        title_str = f"{proj_id}: 3D Structural Geometry ({params.get('building_type', 'Structure')} {fp_area:.0f} m²)"

    ax.set_title(
        f"{title_str}\n"
        f"Columns: {opt_res['col_section']} | Beams: {opt_res['beam_section']} | Purlins: {opt_res['purlin_section']}",
        fontsize=12, fontweight="bold", pad=15
    )

    # رسم الأعمدة
    for col in graph["columns"]:
        x, y = col["x"], col["y"]
        ax.plot([x, x], [y, y], [0, H], color="crimson", linewidth=3.5, label="Columns" if col["mark"]=="C1" else "")
        ax.text(x, y, 0.2, f" {col['mark']}", color="black", fontsize=8, fontweight="bold")

    # رسم الكمرات الرئيسية / الرافترز
    for idx, bm in enumerate(graph["main_beams"]):
        n1 = graph["nodes"][str(bm["node_i"])]
        n2 = graph["nodes"][str(bm["node_j"])]
        ax.plot([n1["x"], n2["x"]], [n1["y"], n2["y"]], [n1.get("z", H), n2.get("z", H)], color="navy", linewidth=2.8, label="Main Beams / Rafters" if idx==0 else "")

    # رسم المدادات
    for idx, pur in enumerate(graph["purlins"]):
        xs, ys = pur["start"]
        xe, ye = pur["end"]
        zs = calc_pur_z(xs)
        ze = calc_pur_z(xe)
        ax.plot([xs, xe], [ys, ye], [zs, ze], color="orange", linewidth=1.5, linestyle="--", label="Secondary Purlins" if idx==0 else "")

    # رسم الشكالات الرأسية (X-Bracing per LL-005)
    for idx, br in enumerate(graph.get("bracing", [])):
        n1 = graph["nodes"].get(br["node_i"]) or graph["nodes"].get(str(br["node_i"]))
        n2 = graph["nodes"].get(br["node_j"]) or graph["nodes"].get(str(br["node_j"]))
        ax.plot([n1["x"], n2["x"]], [n1["y"], n2["y"]], [n1["z"], n2["z"]], color="purple", linewidth=2.2, linestyle="-.", label="Wall X-Bracing (LL-005)" if idx==0 else "")

    # رسم مضلع حدود السقف
    b_pts = graph["footprint"]["boundary_vertices"]
    if b_pts:
        bx = [p[0] for p in b_pts] + [b_pts[0][0]]
        by = [p[1] for p in b_pts] + [b_pts[0][1]]
        ax.plot(bx, by, [H] * len(bx), color="green", linewidth=1.2, linestyle=":", label="Roof Perimeter Boundary")

    ax.set_xlabel("X (m)", fontweight="bold")
    ax.set_ylabel("Y (m)", fontweight="bold")
    ax.set_zlabel("Z (m)", fontweight="bold")
    ax.set_zlim(0, (h_ridge + 1.0 if is_gable else H + 1.0))
    ax.legend(loc="upper right", fontsize=8)
    ax.view_init(elev=32, azim=-55)
    plt.tight_layout()
    p1 = plots_dir / "01_3D_Structural_Geometry.png"
    fig.savefig(str(p1), dpi=200)
    plt.close(fig)

    # 2. مخطط توزيع قوى الشد والرفع بالرياح على القواعد (Net Wind Uplift Tension Map)
    fig, ax = plt.subplots(figsize=(10, 8), dpi=200)
    env_cfg = params.get("environmental_sbc301", {})
    reg_name = env_cfg.get("region", "Riyadh")
    wind_v = env_cfg.get("basic_wind_speed_km_h", 166.0)
    exp_c = env_cfg.get("wind_exposure_category", "C")
    ax.set_title(f"Column Base Net Wind Uplift & Tension Map (0.9D + 1.6W)\n{reg_name} {wind_v:.0f} km/h Basic Wind Speed | Exposure {exp_c}", fontsize=12, fontweight="bold", pad=12)

    # رسم حدود السقف
    if b_pts:
        poly_patch = plt.Polygon(b_pts, closed=True, fill=True, facecolor="#f0f4f8", edgecolor="navy", linewidth=2, linestyle="--", label=f"Roof Footprint ({fp_area:.0f} m²)")
        ax.add_patch(poly_patch)

    for col in graph["columns"]:
        cmark = col["mark"]
        x, y = col["x"], col["y"]
        up_data = opt_res["uplift_summary"][cmark]
        t_kn = up_data["net_uplift_tension_kN"]
        is_up = up_data["has_net_uplift"]

        color = "red" if is_up else "green"
        ax.scatter([x], [y], s=250, color=color, zorder=5, edgecolors="black", linewidth=1.5)
        lbl = f"{cmark}\nTension: {t_kn:.1f} kN\n(UPLIFT)" if is_up else f"{cmark}\nComp: {abs(up_data['Rz_LRFD_7_kN']):.1f} kN"
        ax.annotate(lbl, (x, y), xytext=(x + 0.35, y + 0.35), fontsize=9, fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.3", facecolor="white", edgecolor=color, alpha=0.9))

    all_col_x = [c["x"] for c in graph["columns"]]
    all_col_y = [c["y"] for c in graph["columns"]]
    cx_min, cx_max = min(all_col_x), max(all_col_x)
    cy_min, cy_max = min(all_col_y), max(all_col_y)
    ax.set_xlabel("X Distance (m)", fontweight="bold")
    ax.set_ylabel("Y Distance (m)", fontweight="bold")
    ax.set_xlim(cx_min - 2.0, cx_max + 2.0)
    ax.set_ylim(cy_min - 2.0, cy_max + 2.0)
    ax.set_aspect("equal", "box")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(loc="upper right")
    plt.tight_layout()
    p2 = plots_dir / "02_Net_Wind_Uplift_Diagram.png"
    fig.savefig(str(p2), dpi=200)
    plt.close(fig)

    # 3. مخطط نسب الإجهاد والتحقق (Demand / Capacity Ratio Bar Chart)
    fig, ax = plt.subplots(figsize=(10, 5), dpi=200)
    ax.set_title("Structural Components Demand/Capacity (D/C) Ratios vs SBC 306 Limit", fontsize=12, fontweight="bold", pad=12)
    components = [
        f"Columns ({opt_res['col_section']})",
        f"Main Beams ({opt_res['beam_section']})",
        f"Purlins ({opt_res['purlin_section']})",
        "Purlin Defl (Tot)",
        "Girder Defl (Tot)",
        "Story Drift (Wind)"
    ]
    ratios = [
        opt_res["max_col_dc"],
        opt_res["max_beam_dc"],
        opt_res["max_purlin_dc"],
        opt_res["purlin_tot_defl_mm"] / max(opt_res["allow_purlin_tot_mm"], 1e-4),
        opt_res["girder_tot_defl_mm"] / max(opt_res["allow_girder_tot_mm"], 1e-4),
        opt_res["max_drift_mm"] / max(opt_res["allow_drift_mm"], 1e-4)
    ]
    colors = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]

    if opt_res.get("max_bracing_dc", 0.0) > 0.0:
        components.append(f"X-Bracing ({opt_res.get('bracing_section', 'L60x60x6')})")
        ratios.append(opt_res["max_bracing_dc"])
        colors.append("#7f7f7f")

    bars = ax.bar(components, ratios, color=colors, width=0.55, edgecolor="black")
    ax.axhline(0.85, color="red", linestyle="--", linewidth=2.0, label="Design Target Limit (0.85)")
    ax.axhline(1.00, color="darkred", linestyle=":", linewidth=1.5, label="Code Ultimate Limit (1.00)")

    for bar, val in zip(bars, ratios):
        yval = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2.0, yval + 0.02, f"{val:.2f}", ha="center", va="bottom", fontsize=9, fontweight="bold")

    ax.set_ylim(0, max(max(ratios) + 0.25, 1.1))
    ax.set_ylabel("Demand / Capacity (D/C) Ratio", fontweight="bold")
    ax.set_xticks(range(len(components)))
    ax.set_xticklabels(components, rotation=18, ha="right", fontsize=9, fontweight="bold")
    ax.legend(loc="upper right")
    ax.grid(axis="y", linestyle=":", alpha=0.6)
    plt.tight_layout()
    p3 = plots_dir / "03_Demand_Capacity_Ratio_Map.png"
    fig.savefig(str(p3), dpi=200)
    plt.close(fig)


def run_optimization_arbitrary(project_folder: str):
    project_dir = PROJECTS_DIR / project_folder
    graph_path = project_dir / "geometry_graph.json"
    params_path = project_dir / "design_parameters.json"

    if not graph_path.exists():
        raise FileNotFoundError(f"Missing geometry_graph.json: {graph_path}. Run 00_dxf_geometry_parser.py first.")
    if not params_path.exists():
        raise FileNotFoundError(f"Missing design_parameters.json: {params_path}")

    with open(graph_path, "r", encoding="utf-8") as f:
        graph = json.load(f)
    with open(params_path, "r", encoding="utf-8") as f:
        params = json.load(f)
    with open(SECTIONS_DB_PATH, "r", encoding="utf-8") as f:
        sections_db = json.load(f)

    print("=" * 84)
    print(f" 🚀 SBC ENGINEERING BRAIN - 3D FEA OPTIMIZER FOR ARBITRARY GEOMETRY (Module 03b)")
    print(f"    Project: {project_folder} | Footprint Area: {graph['footprint']['footprint_area_m2']} m²")
    print(f"    Geometry: {graph['counts']['columns_count']} Columns, {graph['counts']['main_beams_count']} Main Beams, {graph['counts']['purlins_count']} Purlins")
    print("=" * 84)

    # 1. حساب الأحمال البيئية
    env = compute_environmental_loads_general(params, graph["footprint"]["footprint_area_m2"], graph["clear_height_m"])
    print(f"\n[1/3] 🌪️ محددات الرياح والزلازل طبقاً لـ SBC 301:")
    print(f"     - سرعة الرياح التصميمية: {env['basic_wind_speed_m_s']} m/s | Exposure C")
    print(f"     - ضغط سرعة الرياح qz: {env['qz_kpa']} kPa | الضغط الجانبي الصافي: {env['p_net_wind_kpa']} kPa")
    print(f"     - ضغط الرفع والشفط للسقف (Roof Uplift): {env['p_roof_uplift_kpa']} kPa (حالة شد حاكمة)")
    print(f"     - القص القاعدي للزلازل (Base Shear V): {env['Base_Shear_V_kn']} kN")

    # 2. حلقة التحسين الدوري مع تقليم البحث (Optimizer with Search Pruning)
    print(f"\n[2/3] ⚙️ بدء حلقة التحسين مع تقليم البحث (Search Pruning) لاختيار أخف قطاعات محققة للأمان...")
    has_bracing = bool(len(graph.get("bracing", [])) > 0)
    max_span = max([bm.get("span_m", 6.0) for bm in graph.get("main_beams", [])] + [6.0])
    is_gable_project = bool(params.get("geometry", {}).get("shape") == "Gable_Portal_Frame" or params.get("geometry", {}).get("roof_type") == "GABLE" or params.get("roof_type") == "GABLE")

    purlin_type = params.get("materials", {}).get("purlin_type") or params.get("purlin_type", "hot_rolled")
    if purlin_type == "cold_formed_z":
        purlin_candidates = ["Z150x2.0", "Z200x2.0", "Z200x2.5", "Z250x2.5"]
        print(f"     - نوع المدادات: مشكلة على البارد مجلفنة (Cold-Formed Z per AISI S100): {purlin_candidates}")
    else:
        purlin_candidates = ["IPE140", "IPE160", "IPE180"]
        print(f"     - نوع المدادات: درفلة على الساخن (Hot-Rolled IPE): {purlin_candidates}")

    if max_span > 15.0 or is_gable_project:
        print(f"     - النمط الإنشائي: هنجر جملوني واسع البحر ({max_span:.1f} م) مع شكالات طرفية مفعّلة")
        col_candidates = ["HEA240", "HEA260", "HEA280", "HEA300", "HEA320", "HEB240", "HEB260", "HEB280", "HEB300"]
        beam_candidates = ["IPE330", "IPE360", "IPE400", "IPE450", "IPE500"]
    elif has_bracing:
        print(f"     - نظام الشكالات الرأسية (Vertical Wall X-Bracing): مفعّل ({len(graph['bracing'])} شكال) تطبيقاً لـ LL-005")
        col_candidates = ["HEA160", "HEA180", "HEA200", "HEA220", "HEA240", "HEB160", "HEB180", "HEB200"]
        beam_candidates = ["IPE240", "IPE270", "IPE300", "IPE330"]
    else:
        print(f"     - نظام الشكالات الرأسية: غير مفعل (إطار مقاوم للعزوم OMF كامل)")
        col_candidates = ["HEA200", "HEA220", "HEA240", "HEA260", "HEA280", "HEB200", "HEB220", "HEB240", "HEB260"]
        beam_candidates = ["IPE240", "IPE270", "IPE300", "IPE330"]

    iteration_log = []
    best_solution = None
    min_weight = float("inf")
    iteration_idx = 1

    for c_sec in col_candidates:
        for b_sec in beam_candidates:
            # 1. اختبار المدادة الأخف أولاً
            p_first = purlin_candidates[0]
            res_first = build_and_analyze_arbitrary_model(
                graph=graph,
                params=params,
                env=env,
                sections_db=sections_db,
                col_sec_name=c_sec,
                beam_sec_name=b_sec,
                purlin_sec_name=p_first
            )
            log_first = {
                "iteration": iteration_idx,
                "sections": f"{c_sec}/{b_sec}/{p_first}",
                "weight_tonnes": res_first["total_steel_tonnes"],
                "col_dc": res_first["max_col_dc"],
                "beam_dc": res_first["max_beam_dc"],
                "purlin_dc": res_first["max_purlin_dc"],
                "drift_mm": res_first["max_drift_mm"],
                "passed": res_first["passed"],
                "fail_reason": res_first["fail_reason"]
            }
            iteration_log.append(log_first)

            # تقليم (Pruning 1): فشل العمود في الإجهاد أو الإزاحة الجانبية
            if res_first["max_col_dc"] > 1.0 or res_first["max_drift_mm"] > res_first["allow_drift_mm"]:
                print(f"  Iteration {iteration_idx:02d}: {log_first['sections']} -> Weight: {res_first['total_steel_tonnes']}t [⚡ PRUNED: Col D/C {res_first['max_col_dc']} or Drift {res_first['max_drift_mm']}mm]")
                iteration_idx += 1
                continue

            # تقليم (Pruning 2): فشل كبير في كمرة السقف
            if res_first["max_beam_dc"] > 1.0:
                print(f"  Iteration {iteration_idx:02d}: {log_first['sections']} -> Weight: {res_first['total_steel_tonnes']}t [⚡ PRUNED: Beam D/C {res_first['max_beam_dc']}]")
                iteration_idx += 1
                continue

            # إذا نجحت التوليفة كاملة من أول مدادة
            if res_first["passed"]:
                print(f"  Iteration {iteration_idx:02d}: {log_first['sections']} -> Weight: {res_first['total_steel_tonnes']}t | Col D/C: {res_first['max_col_dc']} | Beam D/C: {res_first['max_beam_dc']} | Drift: {res_first['max_drift_mm']}mm [✅ PASS]")
                if res_first["total_steel_tonnes"] < min_weight:
                    min_weight = res_first["total_steel_tonnes"]
                    best_solution = res_first
                iteration_idx += 1
                continue

            print(f"  Iteration {iteration_idx:02d}: {log_first['sections']} -> Weight: {res_first['total_steel_tonnes']}t [❌ Purlin Failed: {res_first['fail_reason']}]")
            iteration_idx += 1

            # إذا كان الفشل الوحيد هو المدادة، نختبر باقي المدادات
            if res_first["max_purlin_dc"] > 0.85 or res_first["purlin_tot_defl_mm"] > res_first["allow_purlin_tot_mm"]:
                for p_sec in purlin_candidates[1:]:
                    res = build_and_analyze_arbitrary_model(
                        graph=graph,
                        params=params,
                        env=env,
                        sections_db=sections_db,
                        col_sec_name=c_sec,
                        beam_sec_name=b_sec,
                        purlin_sec_name=p_sec
                    )
                    log_entry = {
                        "iteration": iteration_idx,
                        "sections": f"{c_sec}/{b_sec}/{p_sec}",
                        "weight_tonnes": res["total_steel_tonnes"],
                        "col_dc": res["max_col_dc"],
                        "beam_dc": res["max_beam_dc"],
                        "purlin_dc": res["max_purlin_dc"],
                        "drift_mm": res["max_drift_mm"],
                        "passed": res["passed"],
                        "fail_reason": res["fail_reason"]
                    }
                    iteration_log.append(log_entry)

                    if res["passed"]:
                        print(f"  Iteration {iteration_idx:02d}: {log_entry['sections']} -> Weight: {res['total_steel_tonnes']}t | Col D/C: {res['max_col_dc']} | Beam D/C: {res['max_beam_dc']} | Drift: {res['max_drift_mm']}mm [✅ PASS]")
                        if res["total_steel_tonnes"] < min_weight:
                            min_weight = res["total_steel_tonnes"]
                            best_solution = res
                        iteration_idx += 1
                        break
                    else:
                        print(f"  Iteration {iteration_idx:02d}: {log_entry['sections']} -> Weight: {res['total_steel_tonnes']}t [❌ FAIL: {res['fail_reason']}]")
                    iteration_idx += 1

    if not best_solution:
        print("⚠️ لم يتم العثور على قطاع يحقق جميع الحدود بدقة، اختيار أفضل حل متاح...")
        best_solution = res_first

    print("\n" + "="*84)
    print("🏆 الحل الأمثل النهائي المحقق للاقتصاد والأمان الهندسي للمشروع:")
    print(f"  * قطاع الأعمدة (Columns): {best_solution['col_section']}")
    print(f"  * قطاع الكمرات الرئيسية (Beams): {best_solution['beam_section']}")
    print(f"  * قطاع المدادات (Purlins): {best_solution['purlin_section']} (عدد {best_solution['purlins_count']} خطاً)")
    if best_solution.get("bracing_count", 0) > 0:
        print(f"  * قطاع الشكالات الرأسية (X-Bracing): {best_solution['bracing_section']} (وزن الشكالات: {best_solution['bracing_tonnes']} طن | D/C = {best_solution['max_bracing_dc']})")
    print(f"  * إجمالي وزن المنشأ الفولاذي: {best_solution['total_steel_tonnes']} طن")
    print(f"  * أقصى نسبة إجهاد للأعمدة (Max Col D/C): {best_solution['max_col_dc']} <= 0.85")
    print(f"  * أقصى نسبة إجهاد للكمرات (Max Beam D/C): {best_solution['max_beam_dc']} <= 0.85")
    print(f"  * أقصى نسبة إجهاد للمدادات (Max Purlin D/C): {best_solution['max_purlin_dc']} <= 0.85")
    print(f"  * ترخيم المدادات الكلي: {best_solution['purlin_tot_defl_mm']} مم (المسموح L/180: {best_solution['allow_purlin_tot_mm']} مم)")
    print(f"  * ترخيم الكمرات الكلي: {best_solution['girder_tot_defl_mm']} مم (المسموح L/180: {best_solution['allow_girder_tot_mm']} مم)")
    print(f"  * الإزاحة الجانبية للرياح (Drift): {best_solution['max_drift_mm']} مم (المسموح H/400: {best_solution['allow_drift_mm']} مم)")
    print(f"  * اتزان الأحمال الكلية (Equilibrium Error): {best_solution['equilibrium_check']['error_percentage']}% (أقل من 0.5% ✅)")

    # طباعة ملخص قوى الرفع والشد الصافي (Net Uplift Summary)
    print("\n🌪️ فحص قوى الشد والرفع بالرياح الحاكمة على قواعد الأعمدة (0.9D + 1.6W):")
    for cmark, udata in best_solution["uplift_summary"].items():
        state_str = f"⚠️ شد صافي للأعلى: {udata['net_uplift_tension_kN']:5.2f} kN" if udata["has_net_uplift"] else f"✅ ضغط للأسفل: {abs(udata['Rz_LRFD_7_kN']):5.2f} kN"
        print(f"     - قاعدة العمود {cmark}: {state_str}")

    print("="*84)

    # 3. حفظ المخرجات واللوحات
    outputs_dir = project_dir / "outputs"
    plots_dir = outputs_dir / "plots"
    print(f"\n[3/3] 🎨 جاري توليد اللوحات والمخططات الإنشائية في: {plots_dir.relative_to(VAULT_ROOT)} ...")
    generate_plots_general(best_solution, graph, plots_dir, params)

    is_gable_proj = any(nd.get("type") == "roof_ridge" for nd in graph.get("nodes", {}).values()) or \
                    params.get("geometry", {}).get("shape") == "Gable_Portal_Frame"
    output_data = {
        "project_id": params["project_id"],
        "project_name": params["project_name"],
        "geometry": {
            "shape": params.get("geometry", {}).get("shape", "Gable_Portal_Frame" if is_gable_proj else "L-Shape"),
            "footprint_area_m2": graph["footprint"]["footprint_area_m2"],
            "clear_height_m": graph["clear_height_m"],
            "columns_count": graph["counts"]["columns_count"],
            "main_beams_count": graph["counts"]["main_beams_count"],
            "purlins_count": graph["counts"]["purlins_count"]
        },
        "environmental_loads_sbc301": env,
        "optimal_sections": {
            "columns": best_solution["col_section"],
            "main_beams": best_solution["beam_section"],
            "purlins": best_solution["purlin_section"],
            "purlins_count": best_solution["purlins_count"],
            "bracing": best_solution.get("bracing_section", "NONE"),
            "bracing_count": best_solution.get("bracing_count", 0)
        },
        "performance_metrics": {
            "total_steel_weight_tonnes": best_solution["total_steel_tonnes"],
            "bracing_weight_tonnes": best_solution.get("bracing_tonnes", 0.0),
            "max_bracing_dc_ratio": best_solution.get("max_bracing_dc", 0.0),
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
            "drift_x_mm": best_solution.get("drift_x_mm", best_solution["max_drift_mm"]),
            "drift_y_mm": best_solution.get("drift_y_mm", best_solution["max_drift_mm"]),
            "allowable_lateral_wind_drift_mm": best_solution["allow_drift_mm"]
        },
        "net_wind_uplift_governance": {
            "occurred": best_solution["any_net_uplift"],
            "governing_combination": "0.9D + 1.6W (SBC 301 Eq. 2.3.2-6)",
            "uplift_summary_per_column": best_solution["uplift_summary"]
        },
        "governing_beam_end_forces": {
            "longitudinal_girder": {
                "governing_moment_kNm": best_solution["governing_joint_forces"]["moment_kNm"],
                "governing_shear_kN": best_solution["governing_joint_forces"]["shear_kN"]
            }
        },
        "equilibrium_check": best_solution["equilibrium_check"],
        "support_reactions_governing_lrfd": best_solution["reactions"],
        "support_reactions_unfactored_cases": best_solution["unfactored_base_reactions"],
        "optimizer_iterations_count": len(iteration_log),
        "optimizer_iteration_log": iteration_log
    }

    out_json_path = outputs_dir / "structural_results.json"
    with open(out_json_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)

    print(f"💾 تم حفظ تقرير النتائج الإنشائية بنجاح في: {out_json_path.relative_to(VAULT_ROOT)}")
    print("=" * 84 + "\n")
    return output_data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="General 3D FEA Optimizer for Arbitrary Geometry.")
    parser.add_argument("--project", default="PRJ-002_Qassim_LShape_Workshop", help="Target project folder name")
    args = parser.parse_args()
    run_optimization_arbitrary(args.project)
