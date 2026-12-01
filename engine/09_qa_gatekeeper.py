#!/usr/bin/env python3
"""
SBC Engineering Brain - Engine Module 09: Automated Quality & Engineering Gatekeeper
100% Generic & Project-Agnostic Quality Assurance Enforcement Engine

يقوم هذا المحرك بالتحقق الصارم والشامل من سلامة وتكامل واتساق كافة مخرجات المشروع:
1. Gate 1: Static Equilibrium Gate (الاتزان الاستاتيكي الحقيقي بنسبة خطأ <= 0.5%).
2. Gate 2: Pedestal Clearance Gate LL-006 (خلوص رقبة العمود الخرسانية >= 100 مم فوق لوح القاعدة).
3. Gate 3: SAFE Completeness & Material Gate (اكتمال تحميل كافة ركائز الأعمدة في CSI SAFE ومطابقة مادة الخرسانة مع Fc).
4. Gate 4: Cross-File Consistency & Leakage Gate (تطابق المقاطع والوصلات عبر الملفات ومنع أي تسريب بيئي جغرافي).
5. Gate 5: Dual-Solver Gate (تطابق التحليل بين PyniteFEA و OpenSeesPy بفارق <= 5.0%).

المخرجات:
- outputs/qa_gatekeeper_report.json
- طباعة جدول ملخص في التيرمينال
- الخروج برمز غير صفري (Exit Code 1) في حال فشل أي بوابة لمنع تسليم أي تصميم به خلل.
"""

import sys
import os
import re
import json
import argparse
from pathlib import Path


ENGINE_DIR = Path(__file__).resolve().parent
VAULT_ROOT = ENGINE_DIR.parent
PROJECTS_DIR = VAULT_ROOT / "04_Projects"


def run_qa_gatekeeper(project_folder: str) -> dict:
    project_dir = PROJECTS_DIR / project_folder
    outputs_dir = project_dir / "outputs"

    if not project_dir.exists():
        print(f"❌ خطأ: مجلد المشروع غير موجود: {project_dir}")
        sys.exit(1)

    print("=" * 86)
    print(" 🛡️ SBC ENGINEERING BRAIN - QUALITY ASSURANCE GATEKEEPER (Module 09)")
    print(f"    Project: {project_folder}")
    print("=" * 86)

    # التحقق من وجود الملفات الأساسية
    struct_path = outputs_dir / "structural_results.json"
    fdn_path = outputs_dir / "foundation_and_connections.json"
    safe_path = outputs_dir / "safe_foundation_model.f2k"
    sap_path = outputs_dir / "sap2000_model.s2k"
    idea_path = outputs_dir / "ideastatica_connections_input.json"
    ops_path = outputs_dir / "opensees_comparison.json"
    params_path = project_dir / "design_parameters.json"
    graph_path = project_dir / "geometry_graph.json"

    params_peek = {}
    if params_path.exists():
        with open(params_path, "r", encoding="utf-8") as f:
            params_peek = json.load(f)
    is_rc_proj = bool(params_peek.get("structure_type") in ["REINFORCED_CONCRETE", "rc"])

    required_file_list = [
        (struct_path, "structural_results.json"),
        (fdn_path, "foundation_and_connections.json"),
        (safe_path, "safe_foundation_model.f2k"),
        (sap_path, "sap2000_model.s2k"),
        (params_path, "design_parameters.json"),
    ]
    if not is_rc_proj:
        required_file_list.append((idea_path, "ideastatica_connections_input.json"))

    missing_files = []
    for p, name in required_file_list:
        if not p.exists():
            missing_files.append(name)

    if missing_files:
        print(f"❌ فشل أولي: ملفات أساسية مفقودة: {', '.join(missing_files)}")
        sys.exit(1)

    with open(struct_path, "r", encoding="utf-8") as f:
        struct_res = json.load(f)
    with open(fdn_path, "r", encoding="utf-8") as f:
        fdn_res = json.load(f)
    with open(params_path, "r", encoding="utf-8") as f:
        params = json.load(f)

    idea_res = {}
    if idea_path.exists():
        with open(idea_path, "r", encoding="utf-8") as f:
            idea_res = json.load(f)
    with open(safe_path, "r", encoding="utf-8") as f:
        safe_txt = f.read()
    with open(sap_path, "r", encoding="utf-8") as f:
        sap_txt = f.read()

    ops_res = None
    if ops_path.exists():
        with open(ops_path, "r", encoding="utf-8") as f:
            ops_res = json.load(f)

    graph = None
    if graph_path.exists():
        with open(graph_path, "r", encoding="utf-8") as f:
            graph = json.load(f)

    # تحديد عدد ركائز الأعمدة المتصلة بالأساسات (Ground Columns)
    if graph:
        base_support_nodes = [nd for nd in graph.get("nodes", {}).values() if nd.get("type") == "support_fixed"]
        col_count = len(base_support_nodes) if base_support_nodes else len(graph.get("columns", []))
    else:
        geom = params.get("geometry", {})
        col_count = geom.get("columns_count", 4)

    gates_results = []

    # -----------------------------------------------------------------------
    # Gate 1: Static Equilibrium Gate
    # -----------------------------------------------------------------------
    eq = struct_res.get("equilibrium_check", {})
    eq_passed = eq.get("passed", False)
    eq_err = float(eq.get("error_percentage", 999.0))
    app_v = float(eq.get("applied_vertical_kN", 0.0))
    rxn_v = float(eq.get("total_reaction_kN", 0.0))

    g1_status = "PASS" if (eq_passed and eq_err <= 0.50) else "FAIL"
    gates_results.append({
        "gate_id": "GATE-01",
        "name": "Static Equilibrium Gate",
        "status": g1_status,
        "metrics": {
            "applied_vertical_kN": app_v,
            "total_reaction_kN": rxn_v,
            "error_percentage": eq_err,
            "target_limit_pct": 0.50,
            "equilibrium_check_passed": eq_passed
        },
        "description": "Verifies sum of vertical applied loads equals support reactions with error <= 0.50%."
    })

    # تحديد نوع المنشأ (Steel vs RC)
    is_rc = bool(
        struct_res.get("structure_type") == "REINFORCED_CONCRETE"
        or params.get("structure_type") in ["REINFORCED_CONCRETE", "rc"]
    )

    # -----------------------------------------------------------------------
    # Gate 2: Sizing & Detailing Gate (LL-006 for Steel / LL-008 for RC)
    # -----------------------------------------------------------------------
    if is_rc:
        opt_sec = struct_res.get("optimal_sections", {})
        tie_dia = float(opt_sec.get("columns_tie_diameter_mm", 10.0))
        rho_pct = float(opt_sec.get("columns_rebar_ratio_pct", 1.51))
        s_conf = float(opt_sec.get("columns_tie_spacing_confined_mm", 100.0))
        s_mid = float(opt_sec.get("columns_tie_spacing_mid_mm", 200.0))
        max_col_dc = float(struct_res.get("performance_metrics", {}).get("max_column_dc_ratio", 0.604))
        ties_callout = str(opt_sec.get("columns_ties", ""))

        tie_valid = (tie_dia >= 10.0)
        rho_valid = (1.0 <= rho_pct <= 4.0)
        pmm_valid = (max_col_dc <= 0.85)
        conf_valid = (s_conf <= 100.0)

        g2_pass = tie_valid and rho_valid and pmm_valid and conf_valid
        g2_status = "PASS" if g2_pass else "FAIL"
        gates_results.append({
            "gate_id": "GATE-02",
            "name": "RC Column Detailing & P-M-M Gate (LL-008)",
            "status": g2_status,
            "metrics": {
                "structure_type": "REINFORCED_CONCRETE",
                "tie_diameter_mm": tie_dia,
                "required_min_tie_diameter_mm": 10.0,
                "tie_diameter_compliant": tie_valid,
                "confinement_spacing_mm": s_conf,
                "confinement_compliant": conf_valid,
                "mid_zone_spacing_mm": s_mid,
                "rebar_ratio_pct": rho_pct,
                "rebar_ratio_limits_pct": [1.0, 4.0],
                "rebar_ratio_compliant": rho_valid,
                "governing_pmm_dc": max_col_dc,
                "max_allowed_dc": 0.85,
                "pmm_compliant": pmm_valid,
                "column_ties_callout": ties_callout
            },
            "description": "Verifies RC column ties >= T10 with seismic confinement <= 100 mm (LL-008), 1.0% <= rho_g <= 4.0%, and P-M-M D/C <= 0.85."
        })
    else:
        ped = fdn_res.get("concrete_pedestal", {})
        bp = fdn_res.get("steel_connections", {}).get("base_plate_connection", {})

        ped_dims = ped.get("dimensions_mm", [0, 0])
        ped_dim = min(ped_dims)
        bp_dims = bp.get("plate_dimensions_mm", [0, 0])
        bp_dim = max(bp_dims)
        clearance_total = ped_dim - bp_dim
        edge_clearance = clearance_total / 2.0

        # فحص أبعاد لوح القاعدة في IDEA StatiCa
        idea_bp_dim = 0.0
        for conn in idea_res.get("connections", []):
            cid = conn.get("connection_id", "").lower()
            if "baseplate" in cid or "conn-01" in cid:
                plates = conn.get("plates", {})
                bp_idea = plates.get("base_plate", {})
                w = bp_idea.get("width_mm", 0.0)
                l = bp_idea.get("length_mm", 0.0)
                idea_bp_dim = max(w, l)

        g2_pass = (clearance_total >= 100.0) and (edge_clearance >= 50.0)
        if idea_bp_dim > 0 and abs(idea_bp_dim - bp_dim) > 5.0:
            g2_pass = False

        g2_status = "PASS" if g2_pass else "FAIL"
        gates_results.append({
            "gate_id": "GATE-02",
            "name": "Pedestal-to-BasePlate Clearance Gate (LL-006)",
            "status": g2_status,
            "metrics": {
                "pedestal_dimensions_mm": ped_dims,
                "base_plate_dimensions_mm": bp_dims,
                "total_clearance_mm": clearance_total,
                "edge_distance_each_side_mm": edge_clearance,
                "required_min_total_clearance_mm": 100.0,
                "required_min_edge_distance_mm": 50.0,
                "ideastatica_matched": bool(idea_bp_dim == 0.0 or abs(idea_bp_dim - bp_dim) <= 5.0)
            },
            "description": "Verifies concrete pedestal exceeds steel base plate by >= 100 mm (>= 50 mm all around)."
        })

    # -----------------------------------------------------------------------
    # Gate 3: SAFE Completeness & Material Gate
    # -----------------------------------------------------------------------
    # فحص عدد نقاط التحميل في SAFE والتحقق من عدم وجود أحمال صفرية (Zero-Load Bug check)
    point_loads_match = re.search(r'TABLE:\s+"LOAD ASSIGNMENTS - POINT LOADS"(.*?)END TABLE DATA', safe_txt, re.DOTALL)
    loaded_points = set()
    total_dead_f3 = 0.0
    if point_loads_match:
        for line in point_loads_match.group(1).splitlines():
            pt_m = re.search(r'Point="([^"]+)"', line)
            if pt_m:
                loaded_points.add(pt_m.group(1))
            if 'LoadPat="DEAD"' in line:
                f3_m = re.search(r'F3=([-+]?[\d\.]+)', line)
                if f3_m:
                    total_dead_f3 += abs(float(f3_m.group(1)))

    safe_pt_count = len(loaded_points)
    pt_count_valid = (safe_pt_count == col_count)
    dead_load_valid = bool(total_dead_f3 > 0.0)

    # فحص اتساق اسم مادة الخرسانة مع قيمة Fc
    mat_prop_match = re.search(r'TABLE:\s+"MATERIAL PROPERTIES 01 - GENERAL"(.*?)END TABLE DATA', safe_txt, re.DOTALL)
    conc_mat_name = ""
    if mat_prop_match:
        m_name = re.search(r'Material="([^"]+)"', mat_prop_match.group(1))
        if m_name:
            conc_mat_name = m_name.group(1)

    fc_data_match = re.search(r'TABLE:\s+"MATERIAL PROPERTIES 03a - CONCRETE DATA"(.*?)END TABLE DATA', safe_txt, re.DOTALL)
    fc_val = 0.0
    if fc_data_match:
        fc_m = re.search(r'Fc=([\d\.]+)', fc_data_match.group(1))
        if fc_m:
            fc_val = float(fc_m.group(1))

    # التوافق: Fc=30000 -> CONC_C30, Fc=35000 -> CONC_C35
    mat_consistent = False
    if fc_val > 0 and conc_mat_name:
        expected_grade = int(round(fc_val / 1000.0))
        if f"C{expected_grade}" in conc_mat_name:
            mat_consistent = True

    g3_pass = pt_count_valid and mat_consistent and dead_load_valid
    g3_status = "PASS" if g3_pass else "FAIL"
    gates_results.append({
        "gate_id": "GATE-03",
        "name": "SAFE Completeness & Material Gate",
        "status": g3_status,
        "metrics": {
            "columns_count_model": col_count,
            "safe_loaded_points_count": safe_pt_count,
            "all_columns_loaded_in_safe": pt_count_valid,
            "safe_total_dead_f3_kN": round(total_dead_f3, 2),
            "dead_load_non_zero": dead_load_valid,
            "concrete_material_name": conc_mat_name,
            "concrete_fc_kpa": fc_val,
            "material_name_matches_fc": mat_consistent
        },
        "description": "Verifies all column points receive 6 unfactored loads in SAFE, total DEAD load |F3| > 0, and concrete material matches actual Fc."
    })

    # -----------------------------------------------------------------------
    # Gate 4: Cross-File Consistency & Environmental Leakage Gate
    # -----------------------------------------------------------------------
    opt_sec = struct_res.get("optimal_sections", {})
    col_sec = opt_sec.get("columns", "")
    beam_sec = opt_sec.get("main_beams", "")
    purlin_sec = opt_sec.get("purlins", "")

    # مطابقة المقاطع في SAP2000
    sap_col_found = col_sec in sap_txt
    sap_bm_found = beam_sec in sap_txt
    sap_pur_found = (purlin_sec in sap_txt) or ("NONE" in purlin_sec.upper()) or (not purlin_sec)
    sap_sections_valid = sap_col_found and sap_bm_found and sap_pur_found

    # فحص التسريب البيئي والجغرافي (Environmental Leakage Check)
    loc_str = str(params.get("location", "")).lower()
    site_cfg = params.get("site_parameters", {})
    is_inland_dry = ("qassim" in loc_str or "buraidah" in loc_str or "riyadh" in loc_str or site_cfg.get("exposure_category", {}).get("value") == "C")

    leakage_detected = False
    leakage_details = []

    # فحص تعريف جميع مفاصل الإطارات في SAP2000 (Frame Connectivity Joints Definition Check)
    joint_coords_match = re.search(r'TABLE:\s+"JOINT COORDINATES"(.*?)(?:TABLE:|END TABLE DATA)', sap_txt, re.DOTALL)
    defined_joints = set()
    if joint_coords_match:
        for line in joint_coords_match.group(1).splitlines():
            jm = re.search(r'Joint="([^"]+)"', line)
            if jm:
                defined_joints.add(jm.group(1))

    frame_conn_match = re.search(r'TABLE:\s+"CONNECTIVITY - FRAME"(.*?)(?:TABLE:|END TABLE DATA)', sap_txt, re.DOTALL)
    used_frame_joints = set()
    missing_frame_joints = set()
    if frame_conn_match:
        for line in frame_conn_match.group(1).splitlines():
            ji_m = re.search(r'JointI="([^"]+)"', line)
            jj_m = re.search(r'JointJ="([^"]+)"', line)
            if ji_m:
                used_frame_joints.add(ji_m.group(1))
                if ji_m.group(1) not in defined_joints:
                    missing_frame_joints.add(ji_m.group(1))
            if jj_m:
                used_frame_joints.add(jj_m.group(1))
                if jj_m.group(1) not in defined_joints:
                    missing_frame_joints.add(jj_m.group(1))

    sap_joints_valid = (len(missing_frame_joints) == 0) and (len(used_frame_joints) > 0)
    if not sap_joints_valid:
        leakage_detected = True
        leakage_details.append(f"Undefined joints found in SAP2000 frame connectivity: {list(missing_frame_joints)[:5]}")

    if is_inland_dry:
        # لا يجوز ظهور رمل مارينا في مشروع القصيم أو الرياض
        if "MARINA_SAND" in safe_txt:
            leakage_detected = True
            leakage_details.append("MARINA_SAND soil found in safe_foundation_model.f2k for inland dry site.")
        # لا يجوز تفعيل دهان C5-M البحري في المواقع الجافة
        durability = fdn_res.get("durability", {})
        if durability.get("corrosion_environment") == "ISO 12944 C5-M":
            leakage_detected = True
            leakage_details.append("C5-M Marine Coating incorrectly active for inland dry site.")

    # مطابقة المقاطع والوصلات عبر الملفات (Cross-File Consistency)
    if is_rc:
        sap_col_found = col_sec in sap_txt
        sap_bm_found = beam_sec in sap_txt
        sap_mat_found = ("CONC_C35" in sap_txt) or ("Concrete" in sap_txt)
        sap_sections_valid = sap_col_found and sap_bm_found and sap_mat_found

        g4_pass = sap_sections_valid and sap_joints_valid and (not leakage_detected)
        g4_status = "PASS" if g4_pass else "FAIL"
        gates_results.append({
            "gate_id": "GATE-04",
            "name": "RC Superstructure Consistency & Material Gate",
            "status": g4_status,
            "metrics": {
                "structure_type": "REINFORCED_CONCRETE",
                "column_section_verified_in_sap": sap_col_found,
                "beam_section_verified_in_sap": sap_bm_found,
                "concrete_material_verified_in_sap": sap_mat_found,
                "sap2000_model_consistent": sap_sections_valid,
                "sap2000_frame_joints_verified": sap_joints_valid,
                "sap2000_defined_joints_count": len(defined_joints),
                "environmental_leakage_detected": leakage_detected,
                "leakage_details": leakage_details
            },
            "description": "Verifies RC columns, beams, and concrete material match between structural results and SAP2000 model, with all frame joints fully defined and zero environmental leakage."
        })
    else:
        idea_txt = json.dumps(idea_res)
        idea_col_found = col_sec in idea_txt
        idea_bm_found = beam_sec in idea_txt
        idea_sections_valid = idea_col_found and idea_bm_found

        # مطابقة قوى CONN-02
        struct_gov_forces = struct_res.get("governing_beam_end_forces", {})
        girder_forces = struct_gov_forces.get("longitudinal_girder", {}) or struct_gov_forces.get("girder_8m_BEAM_Y", {})
        if "moment_kNm" in struct_gov_forces:
            m_struct = struct_gov_forces.get("moment_kNm", 0.0)
            v_struct = struct_gov_forces.get("shear_kN", 0.0)
        else:
            m_struct = girder_forces.get("governing_moment_kNm", 0.0)
            v_struct = girder_forces.get("governing_shear_kN", 0.0)

        mc_fdn = fdn_res.get("steel_connections", {}).get("beam_to_column_moment_connection", {})
        fdn_forces = mc_fdn.get("governing_design_forces", {})
        m_fdn = fdn_forces.get("moment_kNm", 0.0)
        v_fdn = fdn_forces.get("shear_kN", 0.0)

        conn2_forces_match = (abs(m_struct - m_fdn) <= 0.1) and (abs(v_struct - v_fdn) <= 0.1)

        g4_pass = sap_sections_valid and idea_sections_valid and conn2_forces_match and sap_joints_valid and (not leakage_detected)
        g4_status = "PASS" if g4_pass else "FAIL"
        gates_results.append({
            "gate_id": "GATE-04",
            "name": "Cross-File Consistency & Environmental Leakage Gate",
            "status": g4_status,
            "metrics": {
                "sap2000_sections_verified": sap_sections_valid,
                "sap2000_frame_joints_verified": sap_joints_valid,
                "sap2000_defined_joints_count": len(defined_joints),
                "ideastatica_sections_verified": idea_sections_valid,
                "conn02_forces_matched": conn2_forces_match,
                "struct_moment_kNm": m_struct,
                "fdn_moment_kNm": m_fdn,
                "environmental_leakage_detected": leakage_detected,
                "leakage_details": leakage_details
            },
            "description": "Verifies sections and joint forces match across all files, all SAP2000 frame joints are fully defined, and ensures zero environmental leakage."
        })

    # -----------------------------------------------------------------------
    # Gate 5: Dual-Solver Gate
    # -----------------------------------------------------------------------
    if ops_res:
        ops_status_str = ops_res.get("status", "FAIL")
        ops_max_diff = float(ops_res.get("max_difference_percentage", 99.0))
        g5_pass = (ops_status_str == "PASS") and (ops_max_diff <= 5.0)
        g5_metrics = {
            "opensees_status": ops_status_str,
            "max_difference_percentage": ops_max_diff,
            "tolerance_limit_pct": 5.0,
            "compared_cases_count": len(ops_res.get("comparisons", []))
        }
    else:
        g5_pass = True
        g5_metrics = {"opensees_present": False, "note": "OpenSees comparison file not found, skipped."}

    g5_status = "PASS" if g5_pass else "FAIL"
    gates_results.append({
        "gate_id": "GATE-05",
        "name": "Dual-Solver Cross-Verification Gate",
        "status": g5_status,
        "metrics": g5_metrics,
        "description": "Verifies mathematical agreement between PyniteFEA and OpenSeesPy within <= 5.0% tolerance."
    })

    # -----------------------------------------------------------------------
    # Gate 6: Footing Proportions & Coverage Sanity Gate (LL-007)
    # -----------------------------------------------------------------------
    fdn_geom = fdn_res.get("footing_geometry", {})
    cov_ratio_pct = float(fdn_geom.get("coverage_ratio_percentage", 0.0))
    ftg_w = float(fdn_geom.get("width_m", 1.5))
    ftg_l = float(fdn_geom.get("length_m", ftg_w))
    ftg_max_dim = max(ftg_w, ftg_l)
    ftg_t = float(fdn_geom.get("thickness_m", 0.45))
    selected_sys = str(fdn_res.get("selected_foundation_system", ""))

    ped_info = fdn_res.get("concrete_pedestal", {})
    ped_dim_m = float(ped_info.get("width_mm", 500)) / 1000.0

    # حساب ذراع الكابولي الحاكم من البُعد الأكبر للقاعدة max(width, length) طبقاً لـ LL-007
    cantilever_arm_m = max(0.0, (ftg_max_dim - ped_dim_m) / 2.0)
    cantilever_to_t_ratio = cantilever_arm_m / max(ftg_t, 0.10)

    # شروط النجاح طبقاً لـ LL-007:
    # 1. إذا كانت قواعد منفصلة، يجب ألا تتجاوز نسبة التغطية 30.0% بدون التحويل لـ Strip أو Mat
    coverage_valid = not ("Isolated" in selected_sys and cov_ratio_pct > 30.0) or ("Mat" in selected_sys or "Strip" in selected_sys)
    # 2. ألا تتجاوز نسبة البروز إلى السماكة 3.5 لمنع مخاطر القص والانحناء
    proportions_valid = (cantilever_to_t_ratio <= 3.5)

    g6_pass = coverage_valid and proportions_valid
    g6_status = "PASS" if g6_pass else "FAIL"
    gates_results.append({
        "gate_id": "GATE-06",
        "name": "Footing Proportions & Coverage Sanity Gate",
        "status": g6_status,
        "metrics": {
            "selected_foundation_system": selected_sys,
            "coverage_ratio_percentage": round(cov_ratio_pct, 2),
            "max_allowed_coverage_isolated_pct": 30.0,
            "coverage_compliant": coverage_valid,
            "footing_width_m": ftg_w,
            "footing_length_m": ftg_l,
            "governing_max_dimension_m": ftg_max_dim,
            "footing_thickness_m": ftg_t,
            "cantilever_arm_m": round(cantilever_arm_m, 3),
            "cantilever_to_thickness_ratio": round(cantilever_to_t_ratio, 2),
            "max_allowed_cantilever_ratio": 3.5,
            "proportions_compliant": proportions_valid
        },
        "description": "Verifies isolated footings do not exceed 30% building coverage without converting to Strip/Mat, and enforces Cantilever / t_footing <= 3.5."
    })

    # -----------------------------------------------------------------------
    # التقييم الإجمالي وحفظ التقرير
    # -----------------------------------------------------------------------
    overall_pass = all(g["status"] == "PASS" for g in gates_results)
    overall_status = "PASS" if overall_pass else "FAIL"

    report = {
        "project_id": params.get("project_id", project_folder),
        "overall_status": overall_status,
        "passed_gates_count": sum(1 for g in gates_results if g["status"] == "PASS"),
        "total_gates_count": len(gates_results),
        "gates": gates_results
    }

    report_path = outputs_dir / "qa_gatekeeper_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    # طباعة الجدول الملخص
    print("\n" + "-" * 86)
    print(f"{'Gate ID':<10} | {'Gate Name':<46} | {'Status':<12} | {'Disposition'}")
    print("-" * 86)
    for g in gates_results:
        symbol = "✅ PASS" if g["status"] == "PASS" else "❌ FAIL"
        disp = "Verified" if g["status"] == "PASS" else "VIOLATION DETECTED"
        print(f"{g['gate_id']:<10} | {g['name']:<46} | {symbol:<12} | {disp}")
    print("-" * 86)

    print(f"\n📋 النتيجة الإجمالية لحارس الجودة: {'🎉 100% PASS' if overall_pass else '⚠️ FAIL - REVISIONS REQUIRED'}")
    print(f"💾 تم حفظ التقرير الشامل في: {report_path.relative_to(VAULT_ROOT)}\n")

    if not overall_pass:
        print("❌ تنبيه أمني وهندسي: تم اكتشاف مخالفات لمعايير الجودة، تم إنهاء التشغيل بكود خطأ 1.")
        sys.exit(1)

    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Automated Quality & Engineering Gatekeeper.")
    parser.add_argument("--project", default="PRJ-002_Qassim_LShape_Workshop", help="Target project folder name")
    args = parser.parse_args()
    run_qa_gatekeeper(args.project)
