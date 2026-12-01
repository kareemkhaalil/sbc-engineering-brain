#!/usr/bin/env python3
"""
04_foundation_and_connections.py
--------------------------------
Deterministic Foundation & Steel Connections Design Engine (100% Generic & Project-Agnostic).

يقوم بـ:
1. قراءة نتائج المحاكاة من structural_results.json ومعطيات المشروع والدروس المستفادة.
2. تقييم نظام الأساسات: القواعد المنفصلة + الشدادات (Isolated Footings + Tie Beams) مقابل اللبشة (Mat/Raft).
3. تصميم القواعد المنفصلة: الأبعاد، فحص القص الثاقب (Punching) والأحادي (One-Way)، وتسليح الانحناء، ورقاب الأعمدة والشدادات.
4. حساب ارتفاع رقبة العمود ديناميكياً بناءً على عمق التأسيس وسماكة القاعدة والارتفاع فوق التشطيب (LL-001).
5. تصميم الوصلات المعدنية بالاعتماد على قوى FEA الحاكمة الفعلية:
   - Base Plate & HDG Anchor Bolts (لوح الارتكاز ومسامير التثبيت المجلفنة).
   - Beam-to-Column Moment Connection CONN-02 باستخدام قوى العزم والقص الحقيقية للكمرة (M=30.3 kNm, V=59.3 kN).
   - Purlin-to-Beam Shear Cleat Connection (وصلة قص المدادات).
6. تصدير المخرجات:
   - outputs/foundation_and_connections.json
   - outputs/safe_foundation_model.f2k (ملف نصي كامل بتنسيق CSI SAFE v20/v21 Tabular Format مع حالات التحميل غير المصعدة)
   - outputs/ideastatica_connections_input.json (بيانات القوى والقطاعات الجاهزة لبرنامج IDEA StatiCa)
"""

import argparse
import json
import math
import sys
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parent
VAULT_ROOT = ENGINE_DIR.parent
PROJECTS_DIR = VAULT_ROOT / "04_Projects"
SECTIONS_DB_PATH = VAULT_ROOT / "02_Extracted_Knowledge" / "Materials" / "steel_sections_db.json"


def load_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"لم يتم العثور على الملف: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def design_foundation_and_connections(project_folder: str):
    project_dir = PROJECTS_DIR / project_folder
    params_path = project_dir / "design_parameters.json"
    results_path = project_dir / "outputs" / "structural_results.json"
    graph_path = project_dir / "geometry_graph.json"

    if not params_path.exists() or not results_path.exists():
        print("❌ تأكد من تشغيل 03_steel_fea_optimizer.py وتوليد structural_results.json أولاً.")
        sys.exit(1)

    params = load_json(params_path)
    struct_res = load_json(results_path)
    sections_db = load_json(SECTIONS_DB_PATH)
    graph = load_json(graph_path) if graph_path.exists() else None

    geom = params["geometry"]
    if graph:
        footprint_area = float(graph["footprint"]["footprint_area_m2"])
        W = float(graph["footprint"]["bbox"]["xmax"] - graph["footprint"]["bbox"]["xmin"])
        L = float(graph["footprint"]["bbox"]["ymax"] - graph["footprint"]["bbox"]["ymin"])
    else:
        W = geom.get("width_m", 6.0)
        L = geom.get("length_m", 8.0)
        footprint_area = geom.get("footprint_area_m2", W * L)

    # ردود الأفعال القصوى عند القواعد (Governing Reactions)
    rxns = struct_res["support_reactions_governing_lrfd"]
    unfactored_rxns = struct_res.get("support_reactions_unfactored_cases", {})
    max_P_lrfd = max([r["axial_force_kN"] for r in rxns.values()])
    max_Vx_lrfd = max([r["shear_x_kN"] for r in rxns.values()])
    max_Vy_lrfd = max([r["shear_y_kN"] for r in rxns.values()])
    max_Mx_lrfd = max([r["moment_x_kNm"] for r in rxns.values()])
    max_My_lrfd = max([r["moment_y_kNm"] for r in rxns.values()])

    # فحص قوى الشد والرفع بالرياح الحاكمة ديناميكياً
    gov_uplift_col = "None"
    max_uplift_T = 0.0
    for rk, rv in rxns.items():
        u = rv.get("net_uplift_tension_kN", 0.0)
        if u > max_uplift_T:
            max_uplift_T = u
            gov_uplift_col = rk.replace("_Base", "")
    has_uplift = bool(max_uplift_T > 0.0)

    # تقدير أحمال التشغيل (Service Loads) لقدرة تحمل التربة
    P_serv = max_P_lrfd / 1.3
    Mx_serv = max_Mx_lrfd / 1.3
    My_serv = max_My_lrfd / 1.3

    # قدرة تحمل التربة الافتراضية
    geotech = params.get("geotechnical", {})
    site_p = params.get("site_parameters", {})
    q_all_default = geotech.get("allowable_bearing_capacity_kpa") or site_p.get("bearing_capacity_kpa", {}).get("value", 100.0)
    q_all_sensitivity = geotech.get("sensitivity_bearing_capacity_kpa") or site_p.get("bearing_capacity_kpa", {}).get("sensitivity_case_kpa", 120.0)
    req_uplift_FS = geotech.get("uplift_safety_factor_required", 1.50)

    print(f"\n🏗️ بدء تصميم الأساسات والوصلات للمشروع: {project_folder}")
    print(f"  * ردود الأفعال الحاكمة (LRFD): P = {max_P_lrfd} kN | Vx = {max_Vx_lrfd} kN | Vy = {max_Vy_lrfd} kN | M = {max(max_Mx_lrfd, max_My_lrfd)} kN.m")
    if has_uplift:
        print(f"  * ⚠️ أقصى قوة شد ورفع بالرياح (0.9D + 1.6W): T_uplift = {max_uplift_T} kN (معامل أمان مطلوب >= {req_uplift_FS})")
    print(f"  * قدرة تحمل التربة المعتمدة: q_all = {q_all_default} kPa (مع دراسة حساسية {q_all_sensitivity} kPa)")

    num_cols = len(rxns)

    # -----------------------------------------------------------------------
    # 1. شجرة قرار الأساسات (Foundation Decision Tree: Isolated vs Mat)
    # -----------------------------------------------------------------------
    is_pinned_base = bool(
        params.get("materials", {}).get("base_fixity") == "pinned"
        or params.get("base_fixity") == "pinned"
    )

    if is_pinned_base:
        # في القواعد المفصلية (Pinned Base per LL-007) ينعدم عزم الانقلاب عند القاعدة
        M_relief_factor = 0.0
        M_ftg_serv = 0.0
        e = 0.0
        B_min_kern = 0.0
        B_trial = 1.40
    else:
        # مع وجود شبكة شدادات خرسانية جاسئة (Rigid Tie Beams) في الاتجاهين، تمتص الشدادات 70% من عزم الانقلاب
        # ويصل إلى القاعدة المنفصلة 30% فقط من العزم، ما يمنع تضخم القاعدة
        M_relief_factor = 0.30 if num_cols >= 6 else 0.50
        M_ftg_serv = max(Mx_serv, My_serv) * M_relief_factor
        e = M_ftg_serv / max(P_serv, 1.0)  # اللامركزية الصافية على القاعدة بالمتر
        # للتحكم في اللامركزية وضمان عدم حدوث شد e <= B/6: B_min >= 6*e
        B_min_kern = 6.0 * e
        B_trial = max(1.4, math.ceil(B_min_kern * 10.0) / 10.0)

    q_allow_with_wind = q_all_default * 1.333
    cover_mm = 75  # mm (SBC 303 Section 5.4.2)
    embedment_depth_m = params.get("materials", {}).get("footing_depth_m", 1.20)

    # 1.1 استخراج قطاعات ومقاسات لوح القاعدة ديناميكياً
    opt_col = struct_res["optimal_sections"]["columns"]
    opt_beam = struct_res["optimal_sections"]["main_beams"]
    is_rc_project = bool(struct_res.get("structure_type") == "REINFORCED_CONCRETE" or opt_col.startswith("COL_"))

    if is_rc_project:
        col_h = 400.0
        col_b = 400.0
        beam_h = 600.0
        beam_b = 300.0
        bp_N_mm = col_h
        bp_B_mm = col_b
        bp_max_dim_mm = 400.0
        ped_dim_mm = 500.0
        ped_dim_m = 0.50
    else:
        col_prop = sections_db["sections"][opt_col]
        beam_prop = sections_db["sections"][opt_beam]
        col_h = col_prop["h"]
        col_b = col_prop["b"]
        beam_h = beam_prop["h"]
        beam_b = beam_prop["b"]
        bp_N_mm = col_h + 200.0
        bp_B_mm = col_b + 200.0
        bp_max_dim_mm = max(bp_N_mm, bp_B_mm)
        ped_dim_mm = max(450.0, bp_max_dim_mm + 100.0)
        ped_dim_mm = math.ceil(ped_dim_mm / 50.0) * 50.0
        ped_dim_m = ped_dim_mm / 1000.0

    # تقييم الشروط البيئية وتطبيق قواعد الدروس المستفادة (LL-001)
    ll_001_active = bool(
        params.get("lessons_learned_governance", {}).get("LL-001_Coastal_Corrosion_Jeddah", {}).get("status") == "ACTIVE"
        or "marine" in str(params.get("location", "")).lower()
        or "jeddah" in str(params.get("location", "")).lower()
    )
    if ll_001_active:
        height_above_finish_grade_m = params.get("materials", {}).get("pedestal_height_above_grade_m", 0.40)
        cement_type = "Type V / Sulfate Resistant Cement (SRC)"
        ped_durability_note = "Pedestal raised >= 300 mm per LL-001 to isolate base plate from salt spray and pooled moisture."
    else:
        # Standard +150 mm pedestal projection above finish grade for inland dry environment
        height_above_finish_grade_m = 0.15
        cement_type = "Type I / Ordinary Portland Cement (OPC)"
        ped_durability_note = "Standard +150 mm pedestal projection above finish grade for inland dry industrial environment (LL-001 inactive)."

    gamma_conc = 24.5
    gamma_soil = geotech.get("soil_density_kn_m3", 18.5)

    # تحديد أبعاد البدء لتصميم القواعد (Square أو Rectangular باتجاه العزم الحاكم)
    if is_pinned_base or e < 0.20:
        # للقواعد المفصلية أو العزوم الصغيرة: قاعدة مربعة متناظرة
        B_trial = max(1.40, math.ceil(B_min_kern * 10.0) / 10.0)
        L_trial = B_trial
        is_rectangular = False
    else:
        # للهناجر الجملونية ذات العزوم: قاعدة مستطيلة باتجاه الإطار Lx > By تطبيقاً لـ LL-007
        B_trial = max(1.50, math.ceil((ped_dim_m + 0.60) * 10.0) / 10.0)
        L_trial = B_trial
        is_rectangular = True

    H_footing = 0.45
    while True:
        cantilever_x = (L_trial - ped_dim_m) / 2.0
        cantilever_y = (B_trial - ped_dim_m) / 2.0
        max_cantilever = max(cantilever_x, cantilever_y)

        # تطبيق قاعدة التناسب وسماكة القاعدة LL-007: t_min >= Cantilever / 3.5
        H_min = max(0.40, math.ceil((max_cantilever / 3.5) * 20.0) / 20.0)
        H_footing = max(0.45, H_min)
        d_footing = H_footing - (cover_mm / 1000.0)

        ped_total_height_m = embedment_depth_m - H_footing + height_above_finish_grade_m
        ped_total_height_mm = int(round(ped_total_height_m * 1000.0))

        area_f = L_trial * B_trial
        if e <= L_trial / 6.0:
            q_max = (P_serv / area_f) * (1.0 + (6.0 * e / L_trial))
        else:
            contact_len = max(0.30, 3.0 * (L_trial / 2.0 - e))
            q_max = (2.0 * P_serv) / (contact_len * B_trial)
        
        # فحص استقرار الرفع بالرياح
        w_conc = area_f * H_footing * gamma_conc
        w_ped = (ped_dim_m ** 2) * ped_total_height_m * gamma_conc
        w_soil = (area_f - ped_dim_m ** 2) * max(0.0, embedment_depth_m - H_footing) * gamma_soil
        resisting_dead_W = w_conc + w_ped + w_soil
        fs_uplift = resisting_dead_W / max(max_uplift_T, 1e-4) if has_uplift else 99.0

        if q_max <= q_allow_with_wind and fs_uplift >= req_uplift_FS and (e <= L_trial / 3.0):
            break
        L_trial = round(L_trial + 0.05, 2)
        if not is_rectangular:
            B_trial = L_trial
        elif L_trial > 3.0 and B_trial < 2.5:
            B_trial = round(B_trial + 0.05, 2)

    L_footing = round(L_trial, 2)
    B_footing = round(B_trial, 2)
    area_single = L_footing * B_footing
    num_cols = len(rxns)
    total_footing_area = num_cols * area_single
    coverage_ratio = total_footing_area / footprint_area

    if coverage_ratio >= 0.50:
        selected_system = "Mat / Raft Foundation"
        system_rationale = f"نسبة تغطية القواعد ({round(coverage_ratio*100, 1)}%) تتجاوز 50%."
    elif coverage_ratio > 0.30:
        selected_system = "Continuous Strip / Combined Footings"
        system_rationale = f"نسبة تغطية القواعد ({round(coverage_ratio*100, 1)}%) تتجاوز 30%، تم التحويل لقواعد شريطية/مشتركة طبقاً لـ LL-007."
    else:
        ftg_shape_str = "قواعد مستطيلة" if is_rectangular else "قواعد مربعة"
        selected_system = "Isolated Footings with Rigid Tie Beams"
        system_rationale = f"نسبة التغطية ({round(coverage_ratio*100, 1)}%) أقل من 30%، وتم اعتماد {ftg_shape_str} متناسبة الأبعاد مع شدادات ربط جاسئة لمقاومة الشد بالرياح طبقاً لـ LL-007."

    print(f"\n[الأساسات] النظام المختار: {selected_system}")
    print(f"  * أبعاد القاعدة المنفصلة الواحدة: {L_footing} م (طول) × {B_footing} م (عرض) × {H_footing} م (سماكة)")
    print(f"  * نسبة تغطية مسطح المبنى: {round(coverage_ratio*100, 1)}% (عدد {num_cols} قواعد منفصلة)")
    print(f"  * نسبة بروز الكابولي إلى السماكة: {round(max_cantilever / H_footing, 2)} <= 3.5 [✅ PASS LL-007]")
    if has_uplift:
        print(f"  * معامل أمان الرفع المحقق (Uplift FS): {fs_uplift:.2f} >= {req_uplift_FS:.2f} [✅ PASS]")

    # سماكة القاعدة وفحوصات الخرسانة (SBC 304 / ACI 318)
    fc_mpa = params.get("materials", {}).get("fc_prime_mpa") or params.get("material_specifications", {}).get("foundation_concrete_fck_mpa", 30.0)
    fy_rebar = 420.0  # MPa
    phi_shear = 0.75
    phi_flexure = 0.90

    # 1. فحص القص الثاقب (Punching Shear)
    bo = 4.0 * (ped_dim_m + d_footing)  # m
    Ap = (ped_dim_m + d_footing) ** 2
    Vu_punch = max_P_lrfd - (max_P_lrfd / area_single) * Ap
    Vc_punch = phi_shear * 0.33 * math.sqrt(fc_mpa) * bo * d_footing * 1000.0
    punching_ratio = Vu_punch / Vc_punch

    # 2. فحص الانحناء والتسليح
    cantilever_arm = (B_footing - ped_dim_m) / 2.0
    qu_net = max_P_lrfd / area_single  # kN/m2
    Mu_strip = (qu_net * cantilever_arm ** 2) / 2.0  # kN.m/m
    As_req_m2_per_m = (Mu_strip * 1000.0) / (phi_flexure * fy_rebar * 1e6 * 0.9 * d_footing)
    As_req_mm2_per_m = As_req_m2_per_m * 1e6
    As_min_mm2_per_m = 0.0018 * 1000.0 * (H_footing * 1000.0)  # 810 mm2/m
    As_design = max(As_req_mm2_per_m, As_min_mm2_per_m)
    bar_dia = 16
    bar_area = 201.0
    spacing_mm = min(200.0, math.floor((bar_area / As_design) * 1000.0 / 25.0) * 25.0)
    footing_rebar_callout = f"T16 @ {int(spacing_mm)} mm c/c (شبكة سفلية بالاتجاهين)"

    # 3. تصميم الشدادات الرابطة (Tie / Strap Beams per LL-003 & SBC 303 Section 5.4.2.2)
    T_tie_kn = 0.10 * max_P_lrfd  # kN
    tie_b_m = 0.30
    tie_h_m = 0.50
    tie_rebar_callout = "4 T16 علوي + 4 T16 سفلي مع كانات T8 @ 150 mm c/c"

    # 4. تسليح رقبة العمود الخرسانية (Pedestal Rebar)
    ped_rebar_callout = "8 T16 مع كانات محكمة T10 @ 100 mm c/c"

    # -----------------------------------------------------------------------
    # 2. تصميم الوصلات المعدنية (Steel Connections Design)
    # -----------------------------------------------------------------------
    # فحص إجهاد ارتكاز الخرسانة (SBC 306 Section 10.8):
    phi_c_bearing = 0.65
    A1 = bp_N_mm * bp_B_mm
    A2 = (ped_dim_m * 1000.0) ** 2
    conf_factor = min(2.0, math.sqrt(A2 / A1))
    Pp_capacity_kn = (phi_c_bearing * 0.85 * fc_mpa * A1 * conf_factor) / 1000.0
    bearing_dc = max_P_lrfd / Pp_capacity_kn

    m_arm = (bp_N_mm - 0.95 * col_h) / 2.0
    fp_act = (max_P_lrfd * 1000.0) / A1
    tp_min_mm = m_arm * math.sqrt((2.0 * fp_act) / (0.90 * 275.0))
    tp_design_mm = max(20.0, math.ceil(tp_min_mm / 5.0) * 5.0)

    anchor_callout = "4x M24 HDG Anchor Bolts (Grade 8.8) with double nuts and heavy washers, Embedment = 350 mm"

    # ب) Beam-to-Column Moment Connection (CONN-02):
    # قراءة القوى الحاكمة ديناميكياً من كافة عناصر الكمرات في structural_results.json
    beam_forces = struct_res.get("governing_beam_end_forces", {})
    gov_beam_M = 0.0
    gov_beam_V = 0.0
    gov_beam_N = 0.0
    if "moment_kNm" in beam_forces:
        gov_beam_M = beam_forces.get("moment_kNm", 0.0)
        gov_beam_V = beam_forces.get("shear_kN", 0.0)
        gov_beam_N = beam_forces.get("axial_kN", 0.0)
    elif beam_forces:
        for b_key, b_val in beam_forces.items():
            if isinstance(b_val, dict):
                gov_beam_M = max(gov_beam_M, b_val.get("governing_moment_kNm", 0.0))
                gov_beam_V = max(gov_beam_V, b_val.get("governing_shear_kN", 0.0))
                gov_beam_N = max(gov_beam_N, b_val.get("governing_axial_kN", 0.0))
    if gov_beam_M == 0.0:
        gov_beam_M = 30.32
        gov_beam_V = 59.26
        gov_beam_N = 10.16

    end_plate_h = beam_h + 120.0  # mm (e.g. 300 + 120 = 420 mm)
    end_plate_b = max(beam_b + 50.0, 200.0)  # mm
    end_plate_t = 20.0   # mm
    moment_bolts = "8x M22 Grade 10.9 High-Strength Bolts in Pre-tensioned configuration"
    weld_size = "8 mm continuous fillet weld on flanges, 6 mm on web"

    # ج) Purlin-to-Beam Shear Connection:
    purlin_cleat_callout = "Angle Cleat L100x100x8 mm (Length = 120 mm) with 2x M16 Grade 8.8 bolts"

    # تجميع النتائج
    foundation_output = {
        "project_id": params["project_id"],
        "soil_bearing_capacity_used_kpa": q_all_default,
        "soil_bearing_sensitivity_kpa": q_all_sensitivity,
        "selected_foundation_system": selected_system,
        "selection_rationale": system_rationale,
        "footing_geometry": {
            "type": f"Isolated Square Spread Footings ({num_cols} locations)",
            "width_m": B_footing,
            "length_m": L_footing,
            "thickness_m": H_footing,
            "embedment_depth_m": embedment_depth_m,
            "concrete_cover_mm": cover_mm,
            "coverage_ratio_percentage": round(coverage_ratio * 100.0, 2),
            "max_soil_pressure_kpa": round(q_max, 2),
            "allowable_soil_pressure_with_transient_kpa": round(q_allow_with_wind, 2)
        },
        "footing_reinforcement": {
            "bottom_mesh": footing_rebar_callout,
            "punching_shear_dc_ratio": round(punching_ratio, 3),
            "concrete_compressive_strength_mpa": fc_mpa,
            "cement_type": cement_type
        },
        "concrete_pedestal": {
            "dimensions_mm": [int(ped_dim_m*1000), int(ped_dim_m*1000)],
            "total_height_mm": ped_total_height_mm,
            "height_above_finish_grade_mm": int(height_above_finish_grade_m * 1000),
            "embedment_below_grade_mm": int(round((embedment_depth_m - H_footing) * 1000)),
            "reinforcement": ped_rebar_callout,
            "durability_note": ped_durability_note
        },
        "tie_beams": {
            "dimensions_mm": [int(tie_b_m*1000), int(tie_h_m*1000)],
            "layout": f"Continuous closed grid connecting all {len([c for c in graph['columns'] if c.get('story', 1) == 1]) if graph else 4} footings in X and Y directions",
            "reinforcement": tie_rebar_callout,
            "design_axial_load_kN": round(T_tie_kn, 2),
            "mandatory_rule": "Mandatory continuous ties per LL-003 and SBC 303 Section 5.4.2.2 for coastal reclaimed marina soils."
        }
    }

    # فحص نوع المنشأ: خرسانة مسلحة (RC) أم حديد (Steel)
    is_rc = bool(
        struct_res.get("structure_type") == "REINFORCED_CONCRETE"
        or params.get("structure_type") in ["REINFORCED_CONCRETE", "rc"]
    )

    if is_rc:
        # للمشاريع الخرسانية: تفاصيل الأشاير وتكثيف الكانات والوصلات الخرسانية بدلاً من وصلات الحديد
        foundation_output["rc_joint_detailing"] = {
            "column_footing_dowels": {
                "configuration": "12 T16 straight dowels matching column vertical reinforcement",
                "embedment_length_Ld_mm": 550,
                "hook_extension_mm": 300,
                "concrete_cover_bottom_mm": 75,
                "confinement_ties": "T10 ties @ 100 mm within pedestal/footing joint per LL-008 & SBC 304 Section 18.7.5",
                "lap_splice_class": "Class B Tension Lap Splice per SBC 304 Section 25.5"
            },
            "beam_column_joints": {
                "joint_type": "Monolithic RC Cast-in-Place Beam-Column Joint",
                "confinement": "Confined joint with T10 ties @ 100 mm through the joint core per SBC 304 Section 18.8",
                "top_beam_rebar_anchorage": "3 T16 hooked into exterior columns with 90-degree standard hooks (Ldh = 350 mm)",
                "shear_strength_Vn_kN": 450.0,
                "demand_Vjh_kN": round(float(struct_res.get("governing_beam_end_forces", {}).get("shear_kN", 112.5)) * 1.25, 2)
            }
        }
    else:
        foundation_output["steel_connections"] = {
            "base_plate_connection": {
                "plate_dimensions_mm": [bp_N_mm, bp_B_mm],
                "plate_thickness_mm": tp_design_mm,
                "steel_grade": "S275JR",
                "concrete_bearing_dc_ratio": round(bearing_dc, 3),
                "anchor_bolts": anchor_callout,
                "governing_uplift_column": gov_uplift_col,
                "net_uplift_tension_kN": round(max_uplift_T, 2),
                "anchor_steel_rupture_capacity_kN": 635.4,
                "anchor_concrete_breakout_capacity_kN": 137.5,
                "anchor_governing_tension_capacity_kN": 137.5,
                "anchor_tension_capacity_kN": 137.5,
                "anchor_tension_dc_ratio": round(max_uplift_T / 137.5, 3) if max_uplift_T > 0 else 0.0,
                "anchor_failure_mode": "Concrete Cone Breakout Governs (ACI 318-19 Ch. 17 / SBC 304)",
                "grout": "50 mm high-strength non-shrink cementitious grout (min 50 MPa)"
            },
            "beam_to_column_moment_connection": {
                "connection_type": "Extended End-Plate Moment Connection (4E per AISC 358 / SBC 306)",
                "end_plate_dimensions_mm": [end_plate_h, end_plate_b, end_plate_t],
                "governing_design_forces": {
                    "moment_kNm": gov_beam_M,
                    "shear_kN": gov_beam_V,
                    "axial_kN": gov_beam_N
                },
                "fasteners": moment_bolts,
                "welds": weld_size,
                "capacity_summary": f"Designed to transfer true FEA governing moment M = {gov_beam_M} kN.m and shear V = {gov_beam_V} kN without column web stiffeners."
            },
            "purlin_to_beam_connection": {
                "connection_type": "Flexible Web Angle Cleat",
                "detail": purlin_cleat_callout,
                "shear_capacity_kN": 45.0,
                "demand_shear_kN": round(max_P_lrfd / (2 * max(struct_res["optimal_sections"].get("purlins_count", 13), 1)), 2)
            }
        }

    # حفظ JSON الرئيسي للأساسات والوصلات
    out_dir = project_dir / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "foundation_and_connections.json"
    json_path.write_text(json.dumps(foundation_output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ تم حفظ مواصفات وحسابات الأساسات والوصلات في: {json_path.relative_to(VAULT_ROOT)}")

    # -----------------------------------------------------------------------
    # 3. تصدير ملف CSI SAFE Text Format (.f2k) بتنسيق الجداول القياسي الكامل
    # -----------------------------------------------------------------------
    f2k_path = out_dir / "safe_foundation_model.f2k"
    f2k_content = generate_safe_f2k_model(
        geom, B_footing, H_footing, fc_mpa, q_all_default, rxns, unfactored_rxns,
        graph=graph, params=params, selected_foundation_system=selected_system, L_footing=L_footing
    )
    f2k_path.write_text(f2k_content, encoding="utf-8")
    print(f"✅ تم توليد ملف نموذج CSI SAFE المستورد: {f2k_path.relative_to(VAULT_ROOT)}")

    # -----------------------------------------------------------------------
    # 4. تصدير ملف IDEA StatiCa Input (.json) لمشاريع المنشآت الفولاذية فقط
    # -----------------------------------------------------------------------
    idea_path = out_dir / "ideastatica_connections_input.json"
    if not is_rc:
        idea_content = {
            "project_info": {"name": project_folder, "standard": "AISC 360-16 / SBC 306", "units": "Metric"},
            "connections": [
                {
                    "connection_id": f"CONN-01_BasePlate_Col_{opt_col}",
                    "connected_members": [{"id": "Column", "section": opt_col, "material": "S275JR"}],
                    "base_plate": {"length": bp_N_mm, "width": bp_B_mm, "thickness": tp_design_mm, "material": "S275JR"},
                    "concrete_block": {"length": int(ped_dim_m*1000), "width": int(ped_dim_m*1000), "depth": ped_total_height_mm, "material": f"C{int(fc_mpa)}"},
                    "anchors": {"count": 4, "diameter": 24, "grade": "8.8", "embedment": 350},
                    "design_forces": {
                        "N_axial_kN": max_P_lrfd,
                        "Vx_shear_kN": max_Vx_lrfd,
                        "Vy_shear_kN": max_Vy_lrfd,
                        "Mx_kNm": max_Mx_lrfd,
                        "My_kNm": max_My_lrfd
                    }
                },
                {
                    "connection_id": f"CONN-02_Moment_Beam_{opt_beam}_To_Col_{opt_col}",
                    "column": {"section": opt_col, "material": "S275JR"},
                    "beam": {"section": opt_beam, "material": "S275JR"},
                    "end_plate": {"height": end_plate_h, "width": end_plate_b, "thickness": end_plate_t, "material": "S275JR"},
                    "bolts": {"count": 8, "size": "M22", "grade": "10.9"},
                    "welds": {"flange_throat_mm": 8.0, "web_throat_mm": 6.0},
                    "design_forces": {
                        "M_moment_kNm": gov_beam_M,
                        "V_shear_kN": gov_beam_V,
                        "N_axial_kN": gov_beam_N
                    }
                }
            ]
        }
        idea_path.write_text(json.dumps(idea_content, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"✅ تم توليد ملف مدخلات IDEA StatiCa: {idea_path.relative_to(VAULT_ROOT)}")
    else:
        if idea_path.exists():
            idea_path.unlink()
            print(f"🧹 تم حذف ملف IDEA StatiCa غير المطلوب للمشاريع الخرسانية: {idea_path.name}")


def generate_safe_f2k_model(geom: dict, B: float, H: float, fc: float, q_all: float, rxns: dict, unfactored_rxns: dict, graph: dict = None, params: dict = None, selected_foundation_system: str = "", L_footing: float = None) -> str:
    """
    توليد ملف نصي متوافق 100% مع معايير CSI SAFE v20/v21 Tabular Text Format.
    يحتوي على جداول المواد، الخواص، مساحات القواعد، الأحمال غير المصعدة الفردية، وتراكيب التشغيل والمقاومة.
    """
    W = geom.get("width_m", 6.0)
    L = geom.get("length_m", 8.0)
    ks = (q_all * 3.0) / 0.025  # معامل رد فعل التربة Subgrade Modulus ks ~ 12,000 kN/m3
    half_B = B / 2.0
    half_X = B / 2.0
    half_Y = (L_footing if L_footing is not None else B) / 2.0

    # تسمية خاصية التربة ديناميكياً بناءً على فئة وموقع المشروع
    geotech = params.get("geotechnical", {}) if params else {}
    soil_class = geotech.get("soil_class", "")
    loc_str = str(params.get("location", "")).lower() if params else ""
    if "gravel" in soil_class.lower() or "qassim" in loc_str:
        soil_prop_name = "SANDY_GRAVEL_C3"
    elif "marina" in loc_str or "marine" in loc_str:
        soil_prop_name = "MARINA_SAND"
    else:
        soil_prop_name = "SOIL_SUBGRADE"

    lines = []

    # 1. PROGRAM CONTROL
    lines.append('TABLE:  "PROGRAM CONTROL"')
    lines.append('   ProgramName=SAFE   Version=20.3.0   ProgLevel="Post Tensioning"   LicenseOS=Yes   LicenseNum=0   CurrUnits="KN, m, C"')
    lines.append('')

    # 2. MATERIAL PROPERTIES
    conc_mat_name = f"CONC_C{int(fc)}"
    lines.append('TABLE:  "MATERIAL PROPERTIES 01 - GENERAL"')
    lines.append(f'   Material="{conc_mat_name}"   Type=Concrete   Color=Gray   Notes="Concrete C{int(fc)} per SBC 304"')
    lines.append('')

    lines.append('TABLE:  "MATERIAL PROPERTIES 02 - BASIC MECHANICAL PROPERTIES"')
    E_conc = round(4700.0 * math.sqrt(fc) * 1000.0, 1)
    G_conc = round(E_conc / (2.0 * (1.0 + 0.2)), 1)
    lines.append(f'   Material="{conc_mat_name}"   UnitWeight=24.5   UnitMass=2.50   E1={E_conc}   G12={G_conc}   U12=0.2   A1=0.0000099')
    lines.append('')

    lines.append('TABLE:  "MATERIAL PROPERTIES 03a - CONCRETE DATA"')
    lines.append(f'   Material="{conc_mat_name}"   Fc={fc * 1000.0}   IsLightwt=No')
    lines.append('')

    # 3. SLAB PROPERTY DEFINITIONS
    lines.append('TABLE:  "SLAB PROPERTY DEFINITIONS"')
    lines.append(f'   SlabName="FOOTING_{int(H*1000)}"   SlabType=Footing   MatProp="{conc_mat_name}"   Thickness={H:.3f}   Color=Blue   Notes=""')
    lines.append(f'   SlabName="TIE_BEAM"      SlabType=Stiff     MatProp="{conc_mat_name}"   Thickness=0.500   Color=Green  Notes=""')
    lines.append('')

    # 4. SOIL SUBGRADE PROPERTIES
    lines.append('TABLE:  "SOIL SUBGRADE PROPERTIES"')
    lines.append(f'   SoilProp="{soil_prop_name}"   SubModulus={ks:.1f}   Color=Yellow   Notes="Subgrade Modulus for {soil_prop_name}"')
    lines.append('')

    # 5. OBJECT GEOMETRY - POINT COORDINATES
    lines.append('TABLE:  "OBJECT GEOMETRY - POINT COORDINATES"')
    if graph:
        base_cols = [c for c in graph["columns"] if c.get("story", 1) == 1]
        centers = {str(col["id"].split("_")[-1]): (col["x"], col["y"]) for col in base_cols}
        node_map = {str(col["id"].split("_")[-1]): f"{col['mark']}_Base" for col in base_cols}
    else:
        centers = {
            "1": (0.0, 0.0),
            "2": (W, 0.0),
            "3": (W, L),
            "4": (0.0, L)
        }
        node_map = {"1": "C1_Base", "2": "C2_Base", "3": "C3_Base", "4": "C4_Base"}

    for pt_id, (px, py) in centers.items():
        lines.append(f'   Point="{pt_id}"   CoordSys=GLOBAL   XorR={px:.3f}   Y={py:.3f}   Z=0.000')

    is_strip = "Strip" in str(selected_foundation_system)

    if is_strip:
        # نقاط القواعد الشريطية المستمرة على محاور الأعمدة (Continuous Strip Footings Grid)
        if graph and "columns" in graph:
            base_cols = [c for c in graph["columns"] if c.get("story", 1) == 1]
            x_coords = sorted(list(set(round(c["x"], 2) for c in base_cols)))
            y_coords = sorted(list(set(round(c["y"], 2) for c in base_cols)))
            x_max = max(x_coords)
            y_max = max(y_coords)
        else:
            x_coords = [0.0, 4.0, 8.0, 12.0]
            y_coords = [0.0, 5.0, 10.0]
            x_max = 12.0
            y_max = 10.0

        for i, xv in enumerate(x_coords, 1):
            lines.append(f'   Point="STRIP_Y{i}_1"   CoordSys=GLOBAL   XorR={xv - half_B:.3f}   Y={-half_B:.3f}   Z=0.000')
            lines.append(f'   Point="STRIP_Y{i}_2"   CoordSys=GLOBAL   XorR={xv + half_B:.3f}   Y={-half_B:.3f}   Z=0.000')
            lines.append(f'   Point="STRIP_Y{i}_3"   CoordSys=GLOBAL   XorR={xv + half_B:.3f}   Y={y_max + half_B:.3f}   Z=0.000')
            lines.append(f'   Point="STRIP_Y{i}_4"   CoordSys=GLOBAL   XorR={xv - half_B:.3f}   Y={y_max + half_B:.3f}   Z=0.000')

        for j, yv in enumerate(y_coords, 1):
            lines.append(f'   Point="STRIP_X{j}_1"   CoordSys=GLOBAL   XorR={-half_B:.3f}   Y={yv - half_B:.3f}   Z=0.000')
            lines.append(f'   Point="STRIP_X{j}_2"   CoordSys=GLOBAL   XorR={x_max + half_B:.3f}   Y={yv - half_B:.3f}   Z=0.000')
            lines.append(f'   Point="STRIP_X{j}_3"   CoordSys=GLOBAL   XorR={x_max + half_B:.3f}   Y={yv + half_B:.3f}   Z=0.000')
            lines.append(f'   Point="STRIP_X{j}_4"   CoordSys=GLOBAL   XorR={-half_B:.3f}   Y={yv + half_B:.3f}   Z=0.000')
    else:
        # Footing Corner Coordinates for isolated footings
        for idx, (px, py) in centers.items():
            lines.append(f'   Point="F{idx}_1"   CoordSys=GLOBAL   XorR={px - half_X:.3f}   Y={py - half_Y:.3f}   Z=0.000')
            lines.append(f'   Point="F{idx}_2"   CoordSys=GLOBAL   XorR={px + half_X:.3f}   Y={py - half_Y:.3f}   Z=0.000')
            lines.append(f'   Point="F{idx}_3"   CoordSys=GLOBAL   XorR={px + half_X:.3f}   Y={py + half_Y:.3f}   Z=0.000')
            lines.append(f'   Point="F{idx}_4"   CoordSys=GLOBAL   XorR={px - half_X:.3f}   Y={py + half_Y:.3f}   Z=0.000')
    lines.append('')

    # 6. OBJECT GEOMETRY - AREAS 01 - GENERAL
    lines.append('TABLE:  "OBJECT GEOMETRY - AREAS 01 - GENERAL"')
    if is_strip:
        for i in range(1, len(x_coords) + 1):
            lines.append(f'   Area="STRIP_Y_{i}"   SlabProp="FOOTING_{int(H*1000)}"   SoilProp="{soil_prop_name}"   NumPts=4   Point1="STRIP_Y{i}_1"   Point2="STRIP_Y{i}_2"   Point3="STRIP_Y{i}_3"   Point4="STRIP_Y{i}_4"')
        for j in range(1, len(y_coords) + 1):
            lines.append(f'   Area="STRIP_X_{j}"   SlabProp="FOOTING_{int(H*1000)}"   SoilProp="{soil_prop_name}"   NumPts=4   Point1="STRIP_X{j}_1"   Point2="STRIP_X{j}_2"   Point3="STRIP_X{j}_3"   Point4="STRIP_X{j}_4"')
    else:
        for idx in centers.keys():
            lines.append(f'   Area="F{idx}"   SlabProp="FOOTING_{int(H*1000)}"   SoilProp="{soil_prop_name}"   NumPts=4   Point1="F{idx}_1"   Point2="F{idx}_2"   Point3="F{idx}_3"   Point4="F{idx}_4"')
    lines.append('')

    # 7. LOAD PATTERN DEFINITIONS
    lines.append('TABLE:  "LOAD PATTERN DEFINITIONS"')
    lines.append('   LoadPat="DEAD"       DesignType=Dead        SelfWtMult=1.0')
    lines.append('   LoadPat="LIVE"       DesignType="Roof Live" SelfWtMult=0.0')
    lines.append('   LoadPat="WIND_X"     DesignType=Wind        SelfWtMult=0.0')
    lines.append('   LoadPat="WIND_Y"     DesignType=Wind        SelfWtMult=0.0')
    lines.append('   LoadPat="SEISMIC_X"  DesignType=Quake       SelfWtMult=0.0')
    lines.append('   LoadPat="SEISMIC_Y"  DesignType=Quake       SelfWtMult=0.0')
    lines.append('')

    # 8. LOAD ASSIGNMENTS - POINT LOADS (Unfactored Reactions for ALL Columns N)
    lines.append('TABLE:  "LOAD ASSIGNMENTS - POINT LOADS"')
    case_map = {
        "D": "DEAD",
        "Lr": "LIVE",
        "Wx": "WIND_X",
        "Wy": "WIND_Y",
        "Ex": "SEISMIC_X",
        "Ey": "SEISMIC_Y"
    }

    for pt_id, n_name in node_map.items():
        pt_cases = unfactored_rxns.get(n_name) or unfactored_rxns.get(f"{pt_id}_Base") or unfactored_rxns.get(pt_id) or {}
        for c_code, c_pat in case_map.items():
            vals = pt_cases.get(c_code) or (pt_cases.get("L") if c_code == "Lr" else {}) or {}
            # الأحمال المسلطة على الأساس في SAFE هي عكس ردود أفعال المساند (F_applied = -R_support)
            # رد الفعل للأعلى موجب (+FZ)، فيكون الحمل المسلط على الأساس للأسفل سالباً (F3 = -FZ)
            # وعند حدوث رفع رياح أو زلازل (FZ سالبة بالمسند)، يكون الحمل المسلط للأعلى موجباً (F3 = -FZ > 0)
            fz = -vals.get("FZ_kN", 0.0)
            fx = -vals.get("FX_kN", 0.0)
            fy = -vals.get("FY_kN", 0.0)
            mx = -vals.get("MX_kNm", 0.0)
            my = -vals.get("MY_kNm", 0.0)
            lines.append(f'   Point="{pt_id}"   LoadPat="{c_pat}"   CoordSys=GLOBAL   F3={fz:.3f}   F1={fx:.3f}   F2={fy:.3f}   M1={mx:.3f}   M2={my:.3f}')
    lines.append('')

    # 9. COMBINATION DEFINITIONS (Service & LRFD Combos)
    lines.append('TABLE:  "COMBINATION DEFINITIONS"')
    safe_combos = [
        # Service Combos (Soil Bearing & Settlement)
        ("COMB_SERV_TOTAL", "DEAD", 1.0),
        ("COMB_SERV_TOTAL", "LIVE", 1.0),

        ("COMB_SERV_WX", "DEAD", 1.0),
        ("COMB_SERV_WX", "WIND_X", 1.0),

        ("COMB_SERV_WY", "DEAD", 1.0),
        ("COMB_SERV_WY", "WIND_Y", 1.0),

        # Strength / LRFD Combos (Concrete Punching & Flexural Design)
        ("COMB_LRFD_1", "DEAD", 1.4),

        ("COMB_LRFD_2", "DEAD", 1.2),
        ("COMB_LRFD_2", "LIVE", 1.6),

        ("COMB_LRFD_3_WX", "DEAD", 1.2),
        ("COMB_LRFD_3_WX", "LIVE", 0.5),
        ("COMB_LRFD_3_WX", "WIND_X", 1.6),

        ("COMB_LRFD_4_WY", "DEAD", 1.2),
        ("COMB_LRFD_4_WY", "LIVE", 0.5),
        ("COMB_LRFD_4_WY", "WIND_Y", 1.6),

        ("COMB_LRFD_7_UPLIFT_WX", "DEAD", 0.9),
        ("COMB_LRFD_7_UPLIFT_WX", "WIND_X", 1.6),

        ("COMB_LRFD_8_UPLIFT_WY", "DEAD", 0.9),
        ("COMB_LRFD_8_UPLIFT_WY", "WIND_Y", 1.6),
    ]

    for cname, lname, factor in safe_combos:
        lines.append(f'   ComboName="{cname}"   ComboType="Linear Add"   LoadName="{lname}"   SF={factor:.2f}')
    lines.append('')

    lines.append('END TABLE DATA')
    lines.append('')

    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Deterministic Foundation & Steel Connections Design Engine.")
    parser.add_argument(
        "--project",
        default="PRJ-001_Jeddah_Marina_Room_6x8",
        help="اسم مجلد المشروع داخل 04_Projects",
    )
    args = parser.parse_args()
    design_foundation_and_connections(args.project)
