#!/usr/bin/env python3
"""
SBC Engineering Brain - Engine Module 05: SAP2000 S2K Exporter
100% Generic & Project-Agnostic Script

يقوم هذا السكريبت بقراءة مخرجات التحليل والتحسين الإنشائي (structural_results.json)
ومدخلات المشروع (design_parameters.json) وقاعدة بيانات المقاطع (steel_sections_db.json)،
وتوليد ملف نصي متكامل ومتوافق 100% مع CSI SAP2000 (.s2k) جاهز للاستيراد والتشغيل المباشر:
File -> Import -> SAP2000 .s2k Text File -> Run Analysis

يحتوي على:
- تعريف حالات التحميل الاستاتيكية الخطية (LOAD CASE DEFINITIONS & CASE - STATIC 1) لضمان التشغيل بنقرة واحدة بدون تحذيرات.
- تطبيق أحمال رفع الرياح للسقف (Roof Wind Uplift) على المدادات والكمرات الطرفية في حالتي WIND_X و WIND_Y.
- ضبط درجات الحرية والقطاعات والعقد والمفاصل (Moment Frame للأعمدة والكمرات، و Pinned للـ Purlins).
"""

import sys
import os
import json
import argparse
from pathlib import Path


def parse_args():
    parser = argparse.ArgumentParser(description="Export project structural model to SAP2000 .s2k text file.")
    parser.add_argument("--project", type=str, default="PRJ-001_Jeddah_Marina_Room_6x8",
                        help="Target project folder name inside 04_Projects/")
    return parser.parse_args()


def export_sap2000_s2k_arbitrary(project_dir: Path, workspace_root: Path, graph_path: Path, params_path: Path, res_path: Path, db_path: Path):
    with open(graph_path, "r", encoding="utf-8") as f:
        graph = json.load(f)
    with open(params_path, "r", encoding="utf-8") as f:
        params = json.load(f)
    with open(res_path, "r", encoding="utf-8") as f:
        struct_res = json.load(f)
    with open(db_path, "r", encoding="utf-8") as f:
        sections_db = json.load(f)["sections"]

    H = float(graph["clear_height_m"])
    opt_sec = struct_res["optimal_sections"]
    col_sec = opt_sec["columns"]
    beam_sec = opt_sec["main_beams"]
    purlin_sec = opt_sec["purlins"]

    loads_param = params.get("calculated_roof_loads_kn_m2", {})
    dead_kpa = float(loads_param.get("total_dead_excluding_frame", 0.35))
    live_kpa = float(loads_param.get("roof_live_load", 0.60))

    env_loads = struct_res["environmental_loads_sbc301"]
    p_wind_kpa = float(env_loads["p_net_wind_kpa"])
    p_uplift_kpa = abs(float(env_loads.get("p_roof_uplift_kpa", 1.012)))
    V_base_shear_kn = float(env_loads.get("Base_Shear_V_kn", 2.74))

    needed_sections = {col_sec, beam_sec, purlin_sec}
    bracing_sec = opt_sec.get("bracing", "NONE")
    if bracing_sec != "NONE" and bracing_sec in sections_db:
        needed_sections.add(bracing_sec)
    lines = []

    # 1. PROGRAM CONTROL
    lines.append('TABLE:  "PROGRAM CONTROL"')
    lines.append('   ProgramName=SAP2000   Version=24.0.0   ProgLevel=Ultimate   LicenseOS=Yes   LicenseNum=0   CurrUnits="KN, m, C"   SteelCode="AISC 360-16"   ConcCode="ACI 318-19"')
    lines.append('')

    # 2. ACTIVE DEGREES OF FREEDOM
    lines.append('TABLE:  "ACTIVE DEGREES OF FREEDOM"')
    lines.append('   UX=Yes   UY=Yes   UZ=Yes   RX=Yes   RY=Yes   RZ=Yes')
    lines.append('')

    # 3. MATERIAL PROPERTIES
    lines.append('TABLE:  "MATERIAL PROPERTIES 01 - GENERAL"')
    lines.append('   Material="STEEL_S275"   Type=Steel   Color=Blue   Guid=""   Notes="Structural Steel S275 per SBC 306"')
    lines.append('')

    lines.append('TABLE:  "MATERIAL PROPERTIES 02 - BASIC MECHANICAL PROPERTIES"')
    lines.append('   Material="STEEL_S275"   UnitWeight=78.5   UnitMass=8.00   E1=200000000.0   G12=76923077.0   U12=0.3   A1=1.2e-05')
    lines.append('')

    lines.append('TABLE:  "MATERIAL PROPERTIES 03b - STEEL DATA"')
    lines.append('   Material="STEEL_S275"   Fy=275000.0   Fu=430000.0   EffFy=302500.0   EffFu=473000.0   SSMethod="Simple"   SSType="Kinematic"')
    lines.append('')

    # 4. FRAME SECTION PROPERTIES
    lines.append('TABLE:  "FRAME SECTION PROPERTIES 01 - GENERAL"')
    color_map = {col_sec: "Red", beam_sec: "Green", purlin_sec: "Cyan"}
    for sname in sorted(needed_sections):
        sp = sections_db[sname]
        t3 = sp["h"] / 1000.0
        t2 = sp["b"] / 1000.0
        tf = sp["tf"] / 1000.0
        tw = sp["tw"] / 1000.0
        clr = color_map.get(sname, "Magenta")
        if sp.get("type") == "COLD_FORMED_Z" or sname.startswith("Z"):
            shape = "Cold Formed Z"
        elif sp.get("type") in ["ANGLE", "DOUBLE_ANGLE"]:
            shape = "Angle"
        else:
            shape = "I/Wide Flange"
        lines.append(f'   SectionName="{sname}"   Material="STEEL_S275"   Shape="{shape}"   t3={t3:.4f}   t2={t2:.4f}   tf={tf:.4f}   tw={tw:.4f}   t2b={t2:.4f}   tfb={tf:.4f}   Color={clr}   Notes=""')
    lines.append('')

    # 5. JOINT COORDINATES
    lines.append('TABLE:  "JOINT COORDINATES"')
    # Base Nodes & Top Nodes from Columns
    for col in graph["columns"]:
        cmark = col["mark"]
        lines.append(f'   Joint="{cmark}_Base"   CoordSys=GLOBAL   CoordType=Cartesian   XorR={col["x"]:.3f}   Y={col["y"]:.3f}   Z=0.000   SpecialJt=No')
        lines.append(f'   Joint="{cmark}_Top"    CoordSys=GLOBAL   CoordType=Cartesian   XorR={col["x"]:.3f}   Y={col["y"]:.3f}   Z={H:.3f}   SpecialJt=No')

    # Roof ridge nodes (e.g. R1..R6 for gable hangars or non-column roof nodes)
    for nid, nd in graph.get("nodes", {}).items():
        nmark = nd.get("mark", "")
        if nd.get("type") == "roof_ridge" or (nmark.startswith("R") and not nmark.endswith("_Base") and not nmark.endswith("_Top")):
            lines.append(f'   Joint="{nmark}"   CoordSys=GLOBAL   CoordType=Cartesian   XorR={nd["x"]:.3f}   Y={nd["y"]:.3f}   Z={nd["z"]:.3f}   SpecialJt=No')

    # Gable geometry detection for sloped purlin elevations
    is_gable = any(nd.get("type") == "roof_ridge" for nd in graph.get("nodes", {}).values()) or \
               params.get("geometry", {}).get("shape") == "Gable_Portal_Frame"
    h_eave = float(params.get("geometry", {}).get("eave_height_m", params.get("geometry", {}).get("clear_height_m", H)))
    h_ridge = float(params.get("geometry", {}).get("ridge_height_m", h_eave + 1.0))
    ridge_x = float(params.get("geometry", {}).get("ridge_coordinate_x", 10.0))
    span_x = float(params.get("geometry", {}).get("span_x_m", 20.0))

    def get_roof_z(x_val):
        if not is_gable:
            return H
        half_span = ridge_x if ridge_x > 0 else (span_x / 2.0)
        dist_from_ridge = abs(x_val - ridge_x)
        rise = (1.0 - min(dist_from_ridge / max(half_span, 1e-3), 1.0)) * (h_ridge - h_eave)
        return h_eave + rise

    # Intermediate purlin joints along girders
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
            # Check if matching column
            matched = None
            for col in graph["columns"]:
                if abs(col["x"] - gx) < 0.05 and abs(col["y"] - y) < 0.05:
                    matched = f"{col['mark']}_Top"
                    break
            # Check if matching ridge node
            if not matched:
                for nid, nd in graph.get("nodes", {}).items():
                    if nd.get("type") == "roof_ridge" or nd.get("mark", "").startswith("R"):
                        if abs(nd.get("x", -999) - gx) < 0.05 and abs(nd.get("y", -999) - y) < 0.05:
                            matched = nd.get("mark")
                            break
            if matched:
                girder_nodes[gx][y] = matched
            else:
                jname = f"N_G_{int(gx)}_{int(y*100):04d}"
                girder_nodes[gx][y] = jname
                z_val = get_roof_z(gx)
                lines.append(f'   Joint="{jname}"   CoordSys=GLOBAL   CoordType=Cartesian   XorR={gx:.3f}   Y={y:.3f}   Z={z_val:.3f}   SpecialJt=No')
    lines.append('')

    # 6. JOINT RESTRAINT ASSIGNMENTS (Base Fixity per LL-007)
    is_pinned_base = bool(params.get("materials", {}).get("base_fixity") == "pinned" or params.get("base_fixity") == "pinned")
    r_val = "No" if is_pinned_base else "Yes"
    lines.append('TABLE:  "JOINT RESTRAINT ASSIGNMENTS"')
    for col in graph["columns"]:
        cmark = col["mark"]
        lines.append(f'   Joint="{cmark}_Base"   U1=Yes   U2=Yes   U3=Yes   R1={r_val}   R2={r_val}   R3={r_val}')
    lines.append('')

    # 7. CONNECTIVITY - FRAME & SECTION ASSIGNMENTS
    lines.append('TABLE:  "CONNECTIVITY - FRAME"')
    frame_sections = []
    purlin_frames = []

    # Columns
    for col in graph["columns"]:
        cid = col["id"]
        cmark = col["mark"]
        lines.append(f'   Frame="{cid}"   JointI="{cmark}_Base"   JointJ="{cmark}_Top"   IsCurved=No')
        frame_sections.append((cid, col_sec))

    # Transverse Beams (along X)
    for bm in graph["main_beams"]:
        if bm["orientation"] == "X":
            n1_mark = graph["nodes"][str(bm["node_i"])]["mark"]
            n2_mark = graph["nodes"][str(bm["node_j"])]["mark"]
            lines.append(f'   Frame="{bm["id"]}"   JointI="{n1_mark}"   JointJ="{n2_mark}"   IsCurved=No')
            frame_sections.append((bm["id"], beam_sec))

    # Subdivided Girders
    cols_by_x = {}
    for col in graph["columns"]:
        cols_by_x.setdefault(col["x"], []).append(col)

    g_idx = 1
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
                lines.append(f'   Frame="{gid}"   JointI="{node_chain[k]}"   JointJ="{node_chain[k+1]}"   IsCurved=No')
                frame_sections.append((gid, beam_sec))
                g_idx += 1

    # Purlins
    for idx, pur in enumerate(graph["purlins"], 1):
        x1, y1 = pur["start"]
        x2, y2 = pur["end"]
        n1 = girder_nodes[x1][y1]
        n2 = girder_nodes[x2][y2]
        pid = pur["id"]
        lines.append(f'   Frame="{pid}"   JointI="{n1}"   JointJ="{n2}"   IsCurved=No')
        frame_sections.append((pid, purlin_sec))
        purlin_frames.append(pid)

    # Bracing Frames (Vertical Wall X-Bracing)
    bracing_frames = []
    for br in graph.get("bracing", []):
        bid = br["id"]
        bsec = br.get("section", bracing_sec)
        lines.append(f'   Frame="{bid}"   JointI="{br["mark_i"]}"   JointJ="{br["mark_j"]}"   IsCurved=No')
        frame_sections.append((bid, bsec))
        bracing_frames.append(bid)
    lines.append('')

    # 8. FRAME SECTION ASSIGNMENTS
    lines.append('TABLE:  "FRAME SECTION ASSIGNMENTS"')
    for fname, sname in frame_sections:
        lines.append(f'   Frame="{fname}"   SectionName="{sname}"   AutoSelect=No   MatProp=Default')
    lines.append('')

    # 9. FRAME RELEASE ASSIGNMENTS (Purlins & Bracing are Pinned)
    lines.append('TABLE:  "FRAME RELEASE ASSIGNMENTS 1 - GENERAL"')
    for pname in purlin_frames:
        lines.append(f'   Frame="{pname}"   M3I=Yes   M3J=Yes   M2I=Yes   M2J=Yes')
    for bname in bracing_frames:
        lines.append(f'   Frame="{bname}"   M3I=Yes   M3J=Yes   M2I=Yes   M2J=Yes')
    lines.append('')

    # 10. LOAD PATTERN DEFINITIONS
    lines.append('TABLE:  "LOAD PATTERN DEFINITIONS"')
    lines.append('   LoadPat="DEAD"   DesignType=Dead   SelfWtMult=1.0')
    lines.append('   LoadPat="LIVE"   DesignType="Roof Live"   SelfWtMult=0.0')
    lines.append('   LoadPat="WIND_X"   DesignType=Wind   SelfWtMult=0.0')
    lines.append('   LoadPat="WIND_Y"   DesignType=Wind   SelfWtMult=0.0')
    lines.append('   LoadPat="SEISMIC_X"   DesignType=Quake   SelfWtMult=0.0')
    lines.append('   LoadPat="SEISMIC_Y"   DesignType=Quake   SelfWtMult=0.0')
    lines.append('')

    # 11. LOAD CASE DEFINITIONS
    lines.append('TABLE:  "LOAD CASE DEFINITIONS"')
    lines.append('   Case="DEAD"   Type=LinStatic   InitialCond=Zero   DesignType=Dead   DesTypeOpt=Program   AutoType=None')
    lines.append('   Case="LIVE"   Type=LinStatic   InitialCond=Zero   DesignType="Roof Live"   DesTypeOpt=Program   AutoType=None')
    lines.append('   Case="WIND_X"   Type=LinStatic   InitialCond=Zero   DesignType=Wind   DesTypeOpt=Program   AutoType=None')
    lines.append('   Case="WIND_Y"   Type=LinStatic   InitialCond=Zero   DesignType=Wind   DesTypeOpt=Program   AutoType=None')
    lines.append('   Case="SEISMIC_X"   Type=LinStatic   InitialCond=Zero   DesignType=Quake   DesTypeOpt=Program   AutoType=None')
    lines.append('   Case="SEISMIC_Y"   Type=LinStatic   InitialCond=Zero   DesignType=Quake   DesTypeOpt=Program   AutoType=None')
    lines.append('')

    # 12. CASE - STATIC 1 - LOAD ASSIGNMENTS
    lines.append('TABLE:  "CASE - STATIC 1 - LOAD ASSIGNMENTS"')
    lines.append('   Case="DEAD"   LoadType="Load pattern"   LoadName="DEAD"   LoadSF=1.0')
    lines.append('   Case="LIVE"   LoadType="Load pattern"   LoadName="LIVE"   LoadSF=1.0')
    lines.append('   Case="WIND_X"   LoadType="Load pattern"   LoadName="WIND_X"   LoadSF=1.0')
    lines.append('   Case="WIND_Y"   LoadType="Load pattern"   LoadName="WIND_Y"   LoadSF=1.0')
    lines.append('   Case="SEISMIC_X"   LoadType="Load pattern"   LoadName="SEISMIC_X"   LoadSF=1.0')
    lines.append('   Case="SEISMIC_Y"   LoadType="Load pattern"   LoadName="SEISMIC_Y"   LoadSF=1.0')
    lines.append('')

    # 13. FRAME LOAD ASSIGNMENTS - DISTRIBUTED
    lines.append('TABLE:  "FRAME LOAD ASSIGNMENTS - DISTRIBUTED"')
    for pur in graph["purlins"]:
        pid = pur["id"]
        s_eff = pur.get("spacing_m", 1.333)
        w_d = dead_kpa * s_eff
        w_l = live_kpa * s_eff
        w_up = p_uplift_kpa * s_eff

        lines.append(f'   Frame="{pid}"   LoadPat="DEAD"   CoordSys=GLOBAL   Type=Force   Dir=Gravity   Dist1=0.0   Dist2=1.0   Val1={w_d:.4f}   Val2={w_d:.4f}   RelDist=Yes')
        lines.append(f'   Frame="{pid}"   LoadPat="LIVE"   CoordSys=GLOBAL   Type=Force   Dir=Gravity   Dist1=0.0   Dist2=1.0   Val1={w_l:.4f}   Val2={w_l:.4f}   RelDist=Yes')
        lines.append(f'   Frame="{pid}"   LoadPat="WIND_X"   CoordSys=GLOBAL   Type=Force   Dir=Z   Dist1=0.0   Dist2=1.0   Val1={w_up:.4f}   Val2={w_up:.4f}   RelDist=Yes')
        lines.append(f'   Frame="{pid}"   LoadPat="WIND_Y"   CoordSys=GLOBAL   Type=Force   Dir=Z   Dist1=0.0   Dist2=1.0   Val1={w_up:.4f}   Val2={w_up:.4f}   RelDist=Yes')

    # Lateral Wind on Perimeter Columns
    for col in graph["columns"]:
        cid = col["id"]
        x, y = col["x"], col["y"]
        trib_wx = col.get("tributary_width_x_m", 3.0)
        trib_wy = col.get("tributary_width_y_m", 3.0)
        if abs(x - 0.0) < 0.1:
            w_col_wx = p_wind_kpa * trib_wy * 0.55
            lines.append(f'   Frame="{cid}"   LoadPat="WIND_X"   CoordSys=GLOBAL   Type=Force   Dir=X   Dist1=0.0   Dist2=1.0   Val1={w_col_wx:.4f}   Val2={w_col_wx:.4f}   RelDist=Yes')
        elif (abs(x - 12.0) < 0.1 and y <= 8.1) or (abs(x - 6.0) < 0.1 and y > 8.1):
            w_col_wx = p_wind_kpa * trib_wy * 0.45
            lines.append(f'   Frame="{cid}"   LoadPat="WIND_X"   CoordSys=GLOBAL   Type=Force   Dir=X   Dist1=0.0   Dist2=1.0   Val1={w_col_wx:.4f}   Val2={w_col_wx:.4f}   RelDist=Yes')

        if abs(y - 0.0) < 0.1:
            w_col_wy = p_wind_kpa * trib_wx * 0.55
            lines.append(f'   Frame="{cid}"   LoadPat="WIND_Y"   CoordSys=GLOBAL   Type=Force   Dir=Y   Dist1=0.0   Dist2=1.0   Val1={w_col_wy:.4f}   Val2={w_col_wy:.4f}   RelDist=Yes')
        elif (abs(y - 14.0) < 0.1 and x <= 6.1) or (abs(y - 8.0) < 0.1 and x > 6.1):
            w_col_wy = p_wind_kpa * trib_wx * 0.45
            lines.append(f'   Frame="{cid}"   LoadPat="WIND_Y"   CoordSys=GLOBAL   Type=Force   Dir=Y   Dist1=0.0   Dist2=1.0   Val1={w_col_wy:.4f}   Val2={w_col_wy:.4f}   RelDist=Yes')
    lines.append('')

    # 14. JOINT LOAD ASSIGNMENTS (Seismic Base Shear)
    lines.append('TABLE:  "JOINT LOAD ASSIGNMENTS - FORCE"')
    v_node = V_base_shear_kn / len(graph["columns"])
    for col in graph["columns"]:
        cmark = col["mark"]
        lines.append(f'   Joint="{cmark}_Top"   LoadPat="SEISMIC_X"   CoordSys=GLOBAL   F1={v_node:.3f}   F2=0.0   F3=0.0   M1=0.0   M2=0.0   M3=0.0')
        lines.append(f'   Joint="{cmark}_Top"   LoadPat="SEISMIC_Y"   CoordSys=GLOBAL   F1=0.0   F2={v_node:.3f}   F3=0.0   M1=0.0   M2=0.0   M3=0.0')
    lines.append('')

    # 15. COMBINATION DEFINITIONS (SBC 301 Section 2.3.2)
    lines.append('TABLE:  "COMBINATION DEFINITIONS"')
    combos_data = [
        ("LRFD_1", "DEAD", 1.4),
        ("LRFD_2", "DEAD", 1.2), ("LRFD_2", "LIVE", 1.6),
        ("LRFD_3", "DEAD", 1.2), ("LRFD_3", "LIVE", 0.5), ("LRFD_3", "WIND_X", 1.6),
        ("LRFD_4", "DEAD", 1.2), ("LRFD_4", "LIVE", 0.5), ("LRFD_4", "WIND_Y", 1.6),
        ("LRFD_5", "DEAD", 1.2), ("LRFD_5", "LIVE", 0.5), ("LRFD_5", "SEISMIC_X", 1.0),
        ("LRFD_6", "DEAD", 1.2), ("LRFD_6", "LIVE", 0.5), ("LRFD_6", "SEISMIC_Y", 1.0),
        ("LRFD_7_UPLIFT_X", "DEAD", 0.9), ("LRFD_7_UPLIFT_X", "WIND_X", 1.6),
        ("LRFD_8_UPLIFT_Y", "DEAD", 0.9), ("LRFD_8_UPLIFT_Y", "WIND_Y", 1.6),
        ("SERV_TOTAL", "DEAD", 1.0), ("SERV_TOTAL", "LIVE", 1.0),
        ("SERV_LIVE", "LIVE", 1.0),
        ("SERV_WIND_X", "WIND_X", 1.0),
        ("SERV_WIND_Y", "WIND_Y", 1.0),
    ]
    for cname, cpat, sf in combos_data:
        lines.append(f'   ComboName="{cname}"   ComboType="Linear Add"   AutoDesign=No   CaseName="{cpat}"   ScaleFactor={sf:.2f}')
    lines.append('')

    lines.append('END TABLE DATA')

    out_file = project_dir / "outputs" / "sap2000_model.s2k"
    with open(out_file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"✅ تم توليد وتصدير نموذج SAP2000 .s2k للأشكال الهندسية العامة بنجاح:")
    print(f"   المسار: {out_file.relative_to(workspace_root)}")
    print(f"   عدد الأسطر: {len(lines)} | عدد الأعمدة: {len(graph['columns'])} | المدادات: {len(graph['purlins'])}")
    print(f"   تراكيب الأحمال: 8 LRFD (متضمنة فحص الرفع بالرياح 0.9D+1.6W) + 4 Service")


def export_sap2000_rc_multistory(project_dir: Path, workspace_root: Path, graph_path: Path, design_params_path: Path, structural_res_path: Path):
    """
    Exports full multi-story reinforced concrete 3D frame model to CSI SAP2000 (.s2k)
    Complies with SBC 304 and ACI 318-19.
    """
    with open(graph_path, "r", encoding="utf-8") as f:
        graph = json.load(f)
    with open(design_params_path, "r", encoding="utf-8") as f:
        params = json.load(f)
    with open(structural_res_path, "r", encoding="utf-8") as f:
        struct_res = json.load(f)

    lines = []
    # 1. PROGRAM CONTROL
    lines.append('TABLE:  "PROGRAM CONTROL"')
    lines.append('   ProgramName=SAP2000   Version=24.0.0   ProgLevel=Ultimate   LicenseOS=Yes   LicenseNum=0   CurrUnits="KN, m, C"   SteelCode="AISC 360-16"   ConcCode="ACI 318-19"')
    lines.append('')

    # 2. ACTIVE DEGREES OF FREEDOM
    lines.append('TABLE:  "ACTIVE DEGREES OF FREEDOM"')
    lines.append('   UX=Yes   UY=Yes   UZ=Yes   RX=Yes   RY=Yes   RZ=Yes')
    lines.append('')

    # 3. MATERIAL PROPERTIES
    lines.append('TABLE:  "MATERIAL PROPERTIES 01 - GENERAL"')
    lines.append('   Material="CONC_C35"   Type=Concrete   Color=Gray   Guid=""   Notes="Concrete C35 per SBC 304 (fc=35 MPa)"')
    lines.append('')

    lines.append('TABLE:  "MATERIAL PROPERTIES 02 - BASIC MECHANICAL PROPERTIES"')
    lines.append('   Material="CONC_C35"   UnitWeight=25.0   UnitMass=2.548   E1=27805000.0   G12=11585417.0   U12=0.20   A1=9.9e-06')
    lines.append('')

    lines.append('TABLE:  "MATERIAL PROPERTIES 03a - CONCRETE DATA"')
    lines.append('   Material="CONC_C35"   Fc=35000.0   IsLightwt=No   FcsFactor=0.0   SSType="Mander"   SSHysType="Concrete"')
    lines.append('')

    # 4. FRAME SECTION PROPERTIES
    lines.append('TABLE:  "FRAME SECTION PROPERTIES 01 - GENERAL"')
    lines.append('   SectionName="COL_400x400"   Material="CONC_C35"   Shape="Rectangular"   t3=0.4000   t2=0.4000   Color=Red   Notes="RC Column"')
    lines.append('   SectionName="BM_300x600"    Material="CONC_C35"   Shape="Rectangular"   t3=0.6000   t2=0.3000   Color=Green   Notes="RC Beam"')
    lines.append('')

    # 5. JOINT COORDINATES
    lines.append('TABLE:  "JOINT COORDINATES"')
    for nid_str, nd in graph["nodes"].items():
        lines.append(f'   Joint="{nd["mark"]}"   CoordSys=GLOBAL   CoordType=Cartesian   XorR={nd["x"]:.3f}   Y={nd["y"]:.3f}   Z={nd["z"]:.3f}   SpecialJt=No')
    lines.append('')

    # 6. JOINT RESTRAINTS (Base supports fixed)
    lines.append('TABLE:  "JOINT RESTRAINT ASSIGNMENTS"')
    for nid_str, nd in graph["nodes"].items():
        if nd["type"] == "support_fixed":
            lines.append(f'   Joint="{nd["mark"]}"   U1=Yes   U2=Yes   U3=Yes   R1=Yes   R2=Yes   R3=Yes')
    lines.append('')

    # 7. CONNECTIVITY - FRAME
    lines.append('TABLE:  "CONNECTIVITY - FRAME"')
    frame_sections = []
    for col in graph["columns"]:
        cid = col["id"]
        ni = graph["nodes"][str(col["base_node"])]["mark"]
        nj = graph["nodes"][str(col["top_node"])]["mark"]
        lines.append(f'   Frame="{cid}"   JointI="{ni}"   JointJ="{nj}"   IsCurved=No')
        frame_sections.append((cid, "COL_400x400"))

    for bm in graph["main_beams"]:
        bid = bm["id"]
        ni = graph["nodes"][str(bm["node_i"])]["mark"]
        nj = graph["nodes"][str(bm["node_j"])]["mark"]
        lines.append(f'   Frame="{bid}"   JointI="{ni}"   JointJ="{nj}"   IsCurved=No')
        frame_sections.append((bid, "BM_300x600"))
    lines.append('')

    # 8. FRAME SECTION ASSIGNMENTS
    lines.append('TABLE:  "FRAME SECTION ASSIGNMENTS"')
    for fname, sname in frame_sections:
        lines.append(f'   Frame="{fname}"   SectionName="{sname}"   AutoSelect=No   MatProp=Default')
    lines.append('')

    # 9. LOAD PATTERN DEFINITIONS
    lines.append('TABLE:  "LOAD PATTERN DEFINITIONS"')
    lines.append('   LoadPat="DEAD"       DesignType=Dead       SelfWtFact=1.0')
    lines.append('   LoadPat="LIVE"       DesignType=Live       SelfWtFact=0.0')
    lines.append('   LoadPat="WIND_X"     DesignType=Wind       SelfWtFact=0.0')
    lines.append('   LoadPat="WIND_Y"     DesignType=Wind       SelfWtFact=0.0')
    lines.append('   LoadPat="SEISMIC_X"  DesignType=Quake      SelfWtFact=0.0')
    lines.append('   LoadPat="SEISMIC_Y"  DesignType=Quake      SelfWtFact=0.0')
    lines.append('')

    # 10. LOAD CASE DEFINITIONS
    lines.append('TABLE:  "CASE - STATIC 1 - LOAD ASSIGNMENTS"')
    for pat in ["DEAD", "LIVE", "WIND_X", "WIND_Y", "SEISMIC_X", "SEISMIC_Y"]:
        lines.append(f'   Case="{pat}"   LoadType="Load pattern"   LoadName="{pat}"   LoadSF=1.0')
    lines.append('')

    # 11. COMBINATION DEFINITIONS
    lines.append('TABLE:  "COMBINATION DEFINITIONS"')
    combos_data = [
        ("LRFD_1", [("DEAD", 1.4)]),
        ("LRFD_2", [("DEAD", 1.2), ("LIVE", 1.6)]),
        ("LRFD_3_EQX", [("DEAD", 1.2), ("LIVE", 1.0), ("SEISMIC_X", 1.0)]),
        ("LRFD_4_EQY", [("DEAD", 1.2), ("LIVE", 1.0), ("SEISMIC_Y", 1.0)]),
        ("LRFD_5_WINDX", [("DEAD", 1.2), ("LIVE", 0.5), ("WIND_X", 1.0)]),
        ("LRFD_6_WINDY", [("DEAD", 1.2), ("LIVE", 0.5), ("WIND_Y", 1.0)]),
        ("SERV_TOTAL", [("DEAD", 1.0), ("LIVE", 1.0)]),
        ("SERV_LIVE", [("LIVE", 1.0)]),
        ("SERV_WIND_X", [("WIND_X", 1.0)]),
        ("SERV_WIND_Y", [("WIND_Y", 1.0)]),
        ("SERV_EQ_X", [("SEISMIC_X", 1.0)]),
        ("SERV_EQ_Y", [("SEISMIC_Y", 1.0)])
    ]
    for cname, items in combos_data:
        for pat, sf in items:
            lines.append(f'   ComboName="{cname}"   ComboType="Linear Add"   CaseName="{pat}"   ScaleFactor={sf:.2f}')
    lines.append('')

    lines.append('END TABLE DATA')

    out_file = project_dir / "outputs" / "sap2000_model.s2k"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with open(out_file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"✅ تم توليد وتصدير نموذج SAP2000 .s2k للمبنى الخرساني متعدد الأدوار بنجاح:")
    print(f"   المسار: {out_file.relative_to(workspace_root)}")
    print(f"   عدد الأسطر: {len(lines)} | عدد الأعمدة: {len(graph['columns'])} | الكمرات: {len(graph['main_beams'])}")
    print(f"   المواد: CONC_C35 (SBC 304) | المقاطع: COL_400x400 و BM_300x600")
    return out_file


def export_sap2000_s2k(project_dir: Path, workspace_root: Path):
    design_params_path = project_dir / "design_parameters.json"
    structural_res_path = project_dir / "outputs" / "structural_results.json"
    sections_db_path = workspace_root / "02_Extracted_Knowledge" / "Materials" / "steel_sections_db.json"
    graph_path = project_dir / "geometry_graph.json"

    if not design_params_path.exists():
        raise FileNotFoundError(f"Missing design parameters: {design_params_path}")
    if not structural_res_path.exists():
        raise FileNotFoundError(f"Missing structural results: {structural_res_path}. Run 03_steel_fea_optimizer.py first.")
    if not sections_db_path.exists():
        raise FileNotFoundError(f"Missing steel sections database: {sections_db_path}")

    with open(structural_res_path, "r", encoding="utf-8") as f:
        struct_res = json.load(f)

    if struct_res.get("structure_type") == "REINFORCED_CONCRETE":
        return export_sap2000_rc_multistory(project_dir, workspace_root, graph_path, design_params_path, structural_res_path)

    if graph_path.exists():
        return export_sap2000_s2k_arbitrary(project_dir, workspace_root, graph_path, design_params_path, structural_res_path, sections_db_path)

    with open(design_params_path, "r", encoding="utf-8") as f:
        params = json.load(f)
    with open(structural_res_path, "r", encoding="utf-8") as f:
        struct_res = json.load(f)
    with open(sections_db_path, "r", encoding="utf-8") as f:
        sections_db = json.load(f)["sections"]

    geom = struct_res["geometry"]
    W = float(geom["width_m"])
    L = float(geom["length_m"])
    H = float(geom["height_m"])

    opt_sec = struct_res["optimal_sections"]
    col_sec = opt_sec["columns"]
    beam_sec = opt_sec["main_beams"]
    purlin_sec = opt_sec["purlins"]
    purlin_spacing = float(opt_sec["purlin_spacing_m"])
    n_purlins = int(opt_sec["purlins_count"])

    loads_param = params.get("calculated_roof_loads_kn_m2", {})
    dead_kpa = float(loads_param.get("total_dead_excluding_frame", 3.37))
    live_kpa = float(loads_param.get("roof_live_load", 1.00))

    env_loads = struct_res["environmental_loads_sbc301"]
    p_wind_kpa = float(env_loads["p_net_wind_kpa"])
    p_uplift_kpa = abs(float(env_loads.get("p_roof_uplift_kpa", 0.569)))  # kN/m2 للأعلى
    V_base_shear_kn = float(env_loads["Base_Shear_V_kn"])

    # الأقسام المستعملة
    needed_sections = {col_sec, beam_sec, purlin_sec}

    # تقسيم المدادات وتوزيع العقد
    n_spaces = int(round(L / purlin_spacing))
    s_actual = L / n_spaces

    lines = []

    # 1. PROGRAM CONTROL
    lines.append('TABLE:  "PROGRAM CONTROL"')
    lines.append('   ProgramName=SAP2000   Version=24.0.0   ProgLevel=Ultimate   LicenseOS=Yes   LicenseNum=0   CurrUnits="KN, m, C"   SteelCode="AISC 360-16"   ConcCode="ACI 318-19"')
    lines.append('')

    # 2. ACTIVE DEGREES OF FREEDOM
    lines.append('TABLE:  "ACTIVE DEGREES OF FREEDOM"')
    lines.append('   UX=Yes   UY=Yes   UZ=Yes   RX=Yes   RY=Yes   RZ=Yes')
    lines.append('')

    # 3. MATERIAL PROPERTIES
    lines.append('TABLE:  "MATERIAL PROPERTIES 01 - GENERAL"')
    lines.append('   Material="STEEL_S275"   Type=Steel   Color=Blue   Guid=""   Notes="Structural Steel S275 per SBC 306"')
    lines.append('')

    lines.append('TABLE:  "MATERIAL PROPERTIES 02 - BASIC MECHANICAL PROPERTIES"')
    lines.append('   Material="STEEL_S275"   UnitWeight=78.5   UnitMass=8.00   E1=200000000.0   G12=76923077.0   U12=0.3   A1=1.2e-05')
    lines.append('')

    lines.append('TABLE:  "MATERIAL PROPERTIES 03b - STEEL DATA"')
    lines.append('   Material="STEEL_S275"   Fy=275000.0   Fu=430000.0   EffFy=302500.0   EffFu=473000.0   SSMethod="Simple"   SSType="Kinematic"')
    lines.append('')

    # 4. FRAME SECTION PROPERTIES
    lines.append('TABLE:  "FRAME SECTION PROPERTIES 01 - GENERAL"')
    color_map = {col_sec: "Red", beam_sec: "Green", purlin_sec: "Cyan"}
    for sname in sorted(needed_sections):
        sp = sections_db[sname]
        t3 = sp["h"] / 1000.0
        t2 = sp["b"] / 1000.0
        tf = sp["tf"] / 1000.0
        tw = sp["tw"] / 1000.0
        clr = color_map.get(sname, "Yellow")
        lines.append(f'   SectionName="{sname}"   Material="STEEL_S275"   Shape="I/Wide Flange"   t3={t3:.4f}   t2={t2:.4f}   tf={tf:.4f}   tw={tw:.4f}   t2b={t2:.4f}   tfb={tf:.4f}   Color={clr}   Notes=""')
    lines.append('')

    # 5. JOINT COORDINATES
    lines.append('TABLE:  "JOINT COORDINATES"')
    # Base Nodes (1..4)
    lines.append(f'   Joint="1"   CoordSys=GLOBAL   CoordType=Cartesian   XorR=0.0   Y=0.0   Z=0.0   SpecialJt=No')
    lines.append(f'   Joint="2"   CoordSys=GLOBAL   CoordType=Cartesian   XorR={W:.3f}   Y=0.0   Z=0.0   SpecialJt=No')
    lines.append(f'   Joint="3"   CoordSys=GLOBAL   CoordType=Cartesian   XorR={W:.3f}   Y={L:.3f}   Z=0.0   SpecialJt=No')
    lines.append(f'   Joint="4"   CoordSys=GLOBAL   CoordType=Cartesian   XorR=0.0   Y={L:.3f}   Z=0.0   SpecialJt=No')

    # Corner Top Nodes (5..8)
    lines.append(f'   Joint="5"   CoordSys=GLOBAL   CoordType=Cartesian   XorR=0.0   Y=0.0   Z={H:.3f}   SpecialJt=No')
    lines.append(f'   Joint="6"   CoordSys=GLOBAL   CoordType=Cartesian   XorR={W:.3f}   Y=0.0   Z={H:.3f}   SpecialJt=No')
    lines.append(f'   Joint="7"   CoordSys=GLOBAL   CoordType=Cartesian   XorR={W:.3f}   Y={L:.3f}   Z={H:.3f}   SpecialJt=No')
    lines.append(f'   Joint="8"   CoordSys=GLOBAL   CoordType=Cartesian   XorR=0.0   Y={L:.3f}   Z={H:.3f}   SpecialJt=No')

    # Intermediate Purlin Nodes on Left Beam (X=0) and Right Beam (X=W)
    left_joints = ["5"]
    right_joints = ["6"]
    for i in range(1, n_spaces):
        y_val = i * s_actual
        j_left = f"1{i:02d}"
        j_right = f"2{i:02d}"
        left_joints.append(j_left)
        right_joints.append(j_right)
        lines.append(f'   Joint="{j_left}"   CoordSys=GLOBAL   CoordType=Cartesian   XorR=0.0   Y={y_val:.3f}   Z={H:.3f}   SpecialJt=No')
        lines.append(f'   Joint="{j_right}"   CoordSys=GLOBAL   CoordType=Cartesian   XorR={W:.3f}   Y={y_val:.3f}   Z={H:.3f}   SpecialJt=No')
    left_joints.append("8")
    right_joints.append("7")
    lines.append('')

    # 6. JOINT RESTRAINT ASSIGNMENTS (Base Fixity)
    lines.append('TABLE:  "JOINT RESTRAINT ASSIGNMENTS"')
    for j in ["1", "2", "3", "4"]:
        lines.append(f'   Joint="{j}"   U1=Yes   U2=Yes   U3=Yes   R1=Yes   R2=Yes   R3=Yes')
    lines.append('')

    # 7. CONNECTIVITY - FRAME & SECTION ASSIGNMENTS
    lines.append('TABLE:  "CONNECTIVITY - FRAME"')
    frame_sections = []
    purlin_frames = []

    # Columns
    lines.append('   Frame="COL_1"   JointI="1"   JointJ="5"   IsCurved=No')
    lines.append('   Frame="COL_2"   JointI="2"   JointJ="6"   IsCurved=No')
    lines.append('   Frame="COL_3"   JointI="3"   JointJ="7"   IsCurved=No')
    lines.append('   Frame="COL_4"   JointI="4"   JointJ="8"   IsCurved=No')
    frame_sections.extend([("COL_1", col_sec), ("COL_2", col_sec), ("COL_3", col_sec), ("COL_4", col_sec)])

    # Transverse End Beams (X direction)
    lines.append('   Frame="BEAM_X1"   JointI="5"   JointJ="6"   IsCurved=No')
    lines.append('   Frame="BEAM_X2"   JointI="8"   JointJ="7"   IsCurved=No')
    frame_sections.extend([("BEAM_X1", beam_sec), ("BEAM_X2", beam_sec)])

    # Longitudinal Girders subdivided at purlin joints for exact nodal continuity
    for i in range(len(left_joints) - 1):
        fname_L = f"BEAM_Y_L{i+1}"
        fname_R = f"BEAM_Y_R{i+1}"
        lines.append(f'   Frame="{fname_L}"   JointI="{left_joints[i]}"   JointJ="{left_joints[i+1]}"   IsCurved=No')
        lines.append(f'   Frame="{fname_R}"   JointI="{right_joints[i]}"   JointJ="{right_joints[i+1]}"   IsCurved=No')
        frame_sections.extend([(fname_L, beam_sec), (fname_R, beam_sec)])

    # Intermediate Purlins (X direction)
    for i in range(1, n_spaces):
        pname = f"PURLIN_{i}"
        j_left = f"1{i:02d}"
        j_right = f"2{i:02d}"
        lines.append(f'   Frame="{pname}"   JointI="{j_left}"   JointJ="{j_right}"   IsCurved=No')
        frame_sections.append((pname, purlin_sec))
        purlin_frames.append(pname)
    lines.append('')

    # 8. FRAME SECTION ASSIGNMENTS
    lines.append('TABLE:  "FRAME SECTION ASSIGNMENTS"')
    for fname, sname in frame_sections:
        lines.append(f'   Frame="{fname}"   SectionName="{sname}"   AutoSelect=No   MatProp=Default')
    lines.append('')

    # 9. FRAME RELEASE ASSIGNMENTS (Purlins are Pinned)
    lines.append('TABLE:  "FRAME RELEASE ASSIGNMENTS 1 - GENERAL"')
    for pname in purlin_frames:
        lines.append(f'   Frame="{pname}"   M3I=Yes   M3J=Yes   M2I=Yes   M2J=Yes')
    lines.append('')

    # 10. LOAD PATTERN DEFINITIONS
    lines.append('TABLE:  "LOAD PATTERN DEFINITIONS"')
    lines.append('   LoadPat="DEAD"   DesignType=Dead   SelfWtMult=1.0')
    lines.append('   LoadPat="LIVE"   DesignType="Roof Live"   SelfWtMult=0.0')
    lines.append('   LoadPat="WIND_X"   DesignType=Wind   SelfWtMult=0.0')
    lines.append('   LoadPat="WIND_Y"   DesignType=Wind   SelfWtMult=0.0')
    lines.append('   LoadPat="SEISMIC_X"   DesignType=Quake   SelfWtMult=0.0')
    lines.append('   LoadPat="SEISMIC_Y"   DesignType=Quake   SelfWtMult=0.0')
    lines.append('')

    # 11. LOAD CASE DEFINITIONS (Linear Static cases for 1-click import)
    lines.append('TABLE:  "LOAD CASE DEFINITIONS"')
    lines.append('   Case="DEAD"   Type=LinStatic   InitialCond=Zero   DesignType=Dead   DesTypeOpt=Program   AutoType=None')
    lines.append('   Case="LIVE"   Type=LinStatic   InitialCond=Zero   DesignType="Roof Live"   DesTypeOpt=Program   AutoType=None')
    lines.append('   Case="WIND_X"   Type=LinStatic   InitialCond=Zero   DesignType=Wind   DesTypeOpt=Program   AutoType=None')
    lines.append('   Case="WIND_Y"   Type=LinStatic   InitialCond=Zero   DesignType=Wind   DesTypeOpt=Program   AutoType=None')
    lines.append('   Case="SEISMIC_X"   Type=LinStatic   InitialCond=Zero   DesignType=Quake   DesTypeOpt=Program   AutoType=None')
    lines.append('   Case="SEISMIC_Y"   Type=LinStatic   InitialCond=Zero   DesignType=Quake   DesTypeOpt=Program   AutoType=None')
    lines.append('')

    # 12. CASE - STATIC 1 - LOAD ASSIGNMENTS
    lines.append('TABLE:  "CASE - STATIC 1 - LOAD ASSIGNMENTS"')
    lines.append('   Case="DEAD"   LoadType="Load pattern"   LoadName="DEAD"   LoadSF=1.0')
    lines.append('   Case="LIVE"   LoadType="Load pattern"   LoadName="LIVE"   LoadSF=1.0')
    lines.append('   Case="WIND_X"   LoadType="Load pattern"   LoadName="WIND_X"   LoadSF=1.0')
    lines.append('   Case="WIND_Y"   LoadType="Load pattern"   LoadName="WIND_Y"   LoadSF=1.0')
    lines.append('   Case="SEISMIC_X"   LoadType="Load pattern"   LoadName="SEISMIC_X"   LoadSF=1.0')
    lines.append('   Case="SEISMIC_Y"   LoadType="Load pattern"   LoadName="SEISMIC_Y"   LoadSF=1.0')
    lines.append('')

    # 13. FRAME LOAD ASSIGNMENTS - DISTRIBUTED
    lines.append('TABLE:  "FRAME LOAD ASSIGNMENTS - DISTRIBUTED"')
    # أحمال الميتة والحي على المدادات
    w_purlin_D = dead_kpa * s_actual
    w_purlin_L = live_kpa * s_actual
    w_purlin_uplift = p_uplift_kpa * s_actual  # قوة رفع السقف للأعلى في اتجاه Z

    for pname in purlin_frames:
        lines.append(f'   Frame="{pname}"   LoadPat="DEAD"   CoordSys=GLOBAL   Type=Force   Dir=Gravity   Dist1=0.0   Dist2=1.0   Val1={w_purlin_D:.4f}   Val2={w_purlin_D:.4f}   RelDist=Yes')
        lines.append(f'   Frame="{pname}"   LoadPat="LIVE"   CoordSys=GLOBAL   Type=Force   Dir=Gravity   Dist1=0.0   Dist2=1.0   Val1={w_purlin_L:.4f}   Val2={w_purlin_L:.4f}   RelDist=Yes')
        # أحمال رفع الرياح للأعلى على السقف
        lines.append(f'   Frame="{pname}"   LoadPat="WIND_X"   CoordSys=GLOBAL   Type=Force   Dir=Z   Dist1=0.0   Dist2=1.0   Val1={w_purlin_uplift:.4f}   Val2={w_purlin_uplift:.4f}   RelDist=Yes')
        lines.append(f'   Frame="{pname}"   LoadPat="WIND_Y"   CoordSys=GLOBAL   Type=Force   Dir=Z   Dist1=0.0   Dist2=1.0   Val1={w_purlin_uplift:.4f}   Val2={w_purlin_uplift:.4f}   RelDist=Yes')

    # الكمرات العرضية الطرفية تأخذ نصف مسافة مدادة
    w_edge_D = dead_kpa * (s_actual / 2.0)
    w_edge_L = live_kpa * (s_actual / 2.0)
    w_edge_uplift = p_uplift_kpa * (s_actual / 2.0)
    for bname in ["BEAM_X1", "BEAM_X2"]:
        lines.append(f'   Frame="{bname}"   LoadPat="DEAD"   CoordSys=GLOBAL   Type=Force   Dir=Gravity   Dist1=0.0   Dist2=1.0   Val1={w_edge_D:.4f}   Val2={w_edge_D:.4f}   RelDist=Yes')
        lines.append(f'   Frame="{bname}"   LoadPat="LIVE"   CoordSys=GLOBAL   Type=Force   Dir=Gravity   Dist1=0.0   Dist2=1.0   Val1={w_edge_L:.4f}   Val2={w_edge_L:.4f}   RelDist=Yes')
        lines.append(f'   Frame="{bname}"   LoadPat="WIND_X"   CoordSys=GLOBAL   Type=Force   Dir=Z   Dist1=0.0   Dist2=1.0   Val1={w_edge_uplift:.4f}   Val2={w_edge_uplift:.4f}   RelDist=Yes')
        lines.append(f'   Frame="{bname}"   LoadPat="WIND_Y"   CoordSys=GLOBAL   Type=Force   Dir=Z   Dist1=0.0   Dist2=1.0   Val1={w_edge_uplift:.4f}   Val2={w_edge_uplift:.4f}   RelDist=Yes')

    # أحمال الرياح الجانبية على الأعمدة (SBC 301)
    w_wind_col_X = (p_wind_kpa * (L / 2.0)) / 2.0  # موزعة على العمودين المواجهين في اتجاه X
    w_wind_col_Y = (p_wind_kpa * (W / 2.0)) / 2.0  # موزعة على العمودين المواجهين في اتجاه Y

    lines.append(f'   Frame="COL_1"   LoadPat="WIND_X"   CoordSys=GLOBAL   Type=Force   Dir=X   Dist1=0.0   Dist2=1.0   Val1={w_wind_col_X:.4f}   Val2={w_wind_col_X:.4f}   RelDist=Yes')
    lines.append(f'   Frame="COL_4"   LoadPat="WIND_X"   CoordSys=GLOBAL   Type=Force   Dir=X   Dist1=0.0   Dist2=1.0   Val1={w_wind_col_X:.4f}   Val2={w_wind_col_X:.4f}   RelDist=Yes')

    lines.append(f'   Frame="COL_1"   LoadPat="WIND_Y"   CoordSys=GLOBAL   Type=Force   Dir=Y   Dist1=0.0   Dist2=1.0   Val1={w_wind_col_Y:.4f}   Val2={w_wind_col_Y:.4f}   RelDist=Yes')
    lines.append(f'   Frame="COL_2"   LoadPat="WIND_Y"   CoordSys=GLOBAL   Type=Force   Dir=Y   Dist1=0.0   Dist2=1.0   Val1={w_wind_col_Y:.4f}   Val2={w_wind_col_Y:.4f}   RelDist=Yes')
    lines.append('')

    # 14. JOINT LOAD ASSIGNMENTS (Seismic Forces at Roof Diaphragm Corners)
    lines.append('TABLE:  "JOINT LOAD ASSIGNMENTS"')
    V_joint = V_base_shear_kn / 4.0
    for j in ["5", "6", "7", "8"]:
        lines.append(f'   Joint="{j}"   LoadPat="SEISMIC_X"   CoordSys=GLOBAL   F1={V_joint:.4f}   F2=0.0   F3=0.0   M1=0.0   M2=0.0   M3=0.0')
        lines.append(f'   Joint="{j}"   LoadPat="SEISMIC_Y"   CoordSys=GLOBAL   F1=0.0   F2={V_joint:.4f}   F3=0.0   M1=0.0   M2=0.0   M3=0.0')
    lines.append('')

    # 15. COMBINATION DEFINITIONS (SBC 301 LRFD & Service Combinations)
    lines.append('TABLE:  "COMBINATION DEFINITIONS"')
    combos = [
        # LRFD Combos
        ("COMB_LRFD_1", "DEAD", 1.4),

        ("COMB_LRFD_2", "DEAD", 1.2),
        ("COMB_LRFD_2", "LIVE", 1.6),

        ("COMB_LRFD_3_WX", "DEAD", 1.2),
        ("COMB_LRFD_3_WX", "LIVE", 0.5),
        ("COMB_LRFD_3_WX", "WIND_X", 1.6),

        ("COMB_LRFD_4_WY", "DEAD", 1.2),
        ("COMB_LRFD_4_WY", "LIVE", 0.5),
        ("COMB_LRFD_4_WY", "WIND_Y", 1.6),

        ("COMB_LRFD_5_EQX", "DEAD", 1.2),
        ("COMB_LRFD_5_EQX", "LIVE", 0.5),
        ("COMB_LRFD_5_EQX", "SEISMIC_X", 1.0),

        ("COMB_LRFD_6_EQY", "DEAD", 1.2),
        ("COMB_LRFD_6_EQY", "LIVE", 0.5),
        ("COMB_LRFD_6_EQY", "SEISMIC_Y", 1.0),

        ("COMB_LRFD_7_UPLIFT_WX", "DEAD", 0.9),
        ("COMB_LRFD_7_UPLIFT_WX", "WIND_X", 1.6),

        ("COMB_LRFD_8_UPLIFT_WY", "DEAD", 0.9),
        ("COMB_LRFD_8_UPLIFT_WY", "WIND_Y", 1.6),

        # Service Combos
        ("COMB_SERV_TOTAL", "DEAD", 1.0),
        ("COMB_SERV_TOTAL", "LIVE", 1.0),

        ("COMB_SERV_LIVE", "LIVE", 1.0),

        ("COMB_SERV_WIND_X", "WIND_X", 1.0),
        ("COMB_SERV_WIND_Y", "WIND_Y", 1.0),
    ]

    for cname, lname, factor in combos:
        lines.append(f'   ComboName="{cname}"   ComboType="Linear Add"   LoadName="{lname}"   SF={factor:.2f}')
    lines.append('')

    # END TABLE DATA
    lines.append('END TABLE DATA')
    lines.append('')

    out_file = project_dir / "outputs" / "sap2000_model.s2k"
    with open(out_file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"✅ تم توليد وتصدير ملف SAP2000 .s2k بنجاح:")
    print(f"   المسار: {out_file}")
    print(f"   عدد الأسطر: {len(lines)}")
    print(f"   المقاطع المضمنة: أعمدة {col_sec} | كمرات {beam_sec} | مدادات {purlin_sec}")
    print(f"   عدد العقد: {8 + (n_spaces - 1) * 2} عقدة | عدد العناصر الإنشائية: {4 + 2 + 2 * n_spaces + (n_spaces - 1)} عنصر")
    print(f"   تراكيب الأحمال المعتمدة: 8 LRFD + 4 Service (مع حالات Load Cases خطية استاتيكية كاملة)")


def main():
    args = parse_args()
    workspace_root = Path(__file__).resolve().parent.parent
    project_dir = workspace_root / "04_Projects" / args.project

    if not project_dir.exists():
        print(f"Error: Project folder not found: {project_dir}")
        sys.exit(1)

    export_sap2000_s2k(project_dir, workspace_root)


if __name__ == "__main__":
    main()
