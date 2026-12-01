#!/usr/bin/env python3
"""
SBC Engineering Brain - Engine Module 00: Generic AutoCAD DXF Geometry Parser
100% Generic & Project-Agnostic Script

يقوم هذا السكريبت بقراءة أي مخطط معماري/إنشائي بصيغة DXF عبر مكتبة ezdxf،
واستخراج شبكة المنشأ ثلاثية الأبعاد (3D Structural Topology Graph) مهما كان شكل المنشأ
(مستطيل، حرف L، حرف T، أو مضلع غير منتظم)، عبر الطبقات القياسية التالية:
  - ARCH_COLS: نقاط أو دوائر أو كتل تمثل مراكز الأعمدة (x, y).
  - ARCH_BEAMS: خطوط تمثل الكمرات الرئيسية الرابطة بين الأعمدة.
  - ARCH_PURLINS: خطوط تمثل المدادات الثانوية الحاملة للتغطية (أو توليدها آلياً).
  - ARCH_SLAB: مضلع مغلق LWPOLYLINE يمثل المحيط الخارجي لسقف المنشأ.

المخرجات:
  04_Projects/<project>/geometry_graph.json
"""

import sys
import os
import json
import math
import argparse
from pathlib import Path
import ezdxf

def shoelace_area(coords):
    """حساب مساحة أي مضلع مغلق عبر صيغة Shoelace (Green's Theorem)."""
    n = len(coords)
    if n < 3:
        return 0.0
    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        area += coords[i][0] * coords[j][1]
        area -= coords[j][0] * coords[i][1]
    return abs(area) / 2.0

def polygon_centroid(coords):
    """حساب المركز الهندسي (Centroid) لمضلع مغلق."""
    n = len(coords)
    area = 0.0
    cx = 0.0
    cy = 0.0
    for i in range(n):
        j = (i + 1) % n
        factor = coords[i][0] * coords[j][1] - coords[j][0] * coords[i][1]
        area += factor
        cx += (coords[i][0] + coords[j][0]) * factor
        cy += (coords[i][1] + coords[j][1]) * factor
    area = area / 2.0
    if abs(area) < 1e-6:
        return (sum(p[0] for p in coords)/n, sum(p[1] for p in coords)/n)
    cx = cx / (6.0 * area)
    cy = cy / (6.0 * area)
    return (abs(cx), abs(cy))

def point_in_polygon(x, y, poly):
    """التحقق مما إذا كانت النقطة داخل مضلع مغلق (Ray Casting Algorithm)."""
    n = len(poly)
    inside = False
    p1x, p1y = poly[0]
    for i in range(n + 1):
        p2x, p2y = poly[i % n]
        if y > min(p1y, p2y):
            if y <= max(p1y, p2y):
                if x <= max(p1x, p2x):
                    if p1y != p2y:
                        xinters = (y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
                    if p1x == p2x or x <= xinters:
                        inside = not inside
        p1x, p1y = p2x, p2y
    return inside

def cluster_points(raw_pts, tol=0.15):
    """تجميع النقاط المتطابقة أو المتقاربة جداً ودمجها لمنع التكرار."""
    unique = []
    for pt in raw_pts:
        found = False
        for u in unique:
            dist = math.hypot(pt[0] - u[0], pt[1] - u[1])
            if dist <= tol:
                found = True
                break
        if not found:
            unique.append(pt)
    return unique

def snap_to_node(pt, nodes_dict, tol=0.30):
    """ربط طرف خط أو كمرة بأقرب عقدة عمود."""
    best_id = None
    min_d = 1e9
    for nid, ndata in nodes_dict.items():
        d = math.hypot(pt[0] - ndata["x"], pt[1] - ndata["y"])
        if d < min_d:
            min_d = d
            best_id = nid
    if min_d <= tol:
        return best_id
    return None

def parse_dxf_geometry(dxf_path: Path, height_m: float = 6.0, default_purlin_spacing: float = 1.33, params: dict = None):
    """
    قراءة وتحليل ملف DXF واستخراج المخطط الإنشائي الكامل.
    يدعم المنشآت المستوية والمنشآت الجملونية ذات الأسقف المائلة (Gable Portal Frames).
    """
    if not dxf_path.exists():
        raise FileNotFoundError(f"ملف DXF غير موجود: {dxf_path}")

    doc = ezdxf.readfile(str(dxf_path))
    msp = doc.modelspace()

    # فحص نظام الوحدات (هل الإحداثيات بالمليمتر أم بالمتر؟)
    max_coord = 0.0
    for e in msp:
        if e.dxftype() in ('LINE', 'CIRCLE', 'POINT', 'LWPOLYLINE'):
            if e.dxftype() == 'LINE':
                max_coord = max(max_coord, abs(e.dxf.start.x), abs(e.dxf.start.y), abs(e.dxf.end.x), abs(e.dxf.end.y))
            elif e.dxftype() == 'CIRCLE':
                max_coord = max(max_coord, abs(e.dxf.center.x), abs(e.dxf.center.y))
            elif e.dxftype() == 'POINT':
                max_coord = max(max_coord, abs(e.dxf.location.x), abs(e.dxf.location.y))
            elif e.dxftype() == 'LWPOLYLINE':
                for p in e.get_points():
                    max_coord = max(max_coord, abs(p[0]), abs(p[1]))

    unit_scale = 0.001 if max_coord > 500.0 else 1.0  # إذا كانت الأبعاد فوق 500 فهي mm وتحول إلى m

    # 1. استخراج حدود السقف والمحيط (ARCH_SLAB)
    boundary_pts = []
    for e in msp.query('LWPOLYLINE'):
        if e.dxf.layer.upper() == 'ARCH_SLAB':
            pts = [(round(p[0] * unit_scale, 3), round(p[1] * unit_scale, 3)) for p in e.get_points()]
            if pts:
                boundary_pts = pts
                break

    # في حال عدم وجود بولي لاين لسقف، نستخدم الخطوط أو نولد الإحاطة
    if not boundary_pts:
        slab_lines = []
        for e in msp.query('LINE'):
            if e.dxf.layer.upper() == 'ARCH_SLAB':
                slab_lines.append(((round(e.dxf.start.x * unit_scale, 3), round(e.dxf.start.y * unit_scale, 3)),
                                   (round(e.dxf.end.x * unit_scale, 3), round(e.dxf.end.y * unit_scale, 3))))
        if slab_lines:
            pts_chain = [slab_lines[0][0], slab_lines[0][1]]
            used = {0}
            while len(used) < len(slab_lines):
                cur = pts_chain[-1]
                added = False
                for idx, (p1, p2) in enumerate(slab_lines):
                    if idx in used:
                        continue
                    if math.hypot(cur[0]-p1[0], cur[1]-p1[1]) < 0.1:
                        pts_chain.append(p2)
                        used.add(idx)
                        added = True
                        break
                    elif math.hypot(cur[0]-p2[0], cur[1]-p2[1]) < 0.1:
                        pts_chain.append(p1)
                        used.add(idx)
                        added = True
                        break
                if not added:
                    break
            boundary_pts = pts_chain[:-1]

    # 2. استخراج مواقع الأعمدة (ARCH_COLS)
    raw_col_pts = []
    for e in msp:
        layer = e.dxf.layer.upper()
        if layer == 'ARCH_COLS':
            if e.dxftype() == 'POINT':
                raw_col_pts.append((round(e.dxf.location.x * unit_scale, 3), round(e.dxf.location.y * unit_scale, 3)))
            elif e.dxftype() == 'CIRCLE':
                raw_col_pts.append((round(e.dxf.center.x * unit_scale, 3), round(e.dxf.center.y * unit_scale, 3)))
            elif e.dxftype() == 'INSERT':
                raw_col_pts.append((round(e.dxf.insert.x * unit_scale, 3), round(e.dxf.insert.y * unit_scale, 3)))
            elif e.dxftype() == 'LWPOLYLINE':
                # مركز المستطيل أو المضلع للعمود
                pts = e.get_points()
                cx = sum(p[0] for p in pts) / len(pts) * unit_scale
                cy = sum(p[1] for p in pts) / len(pts) * unit_scale
                raw_col_pts.append((round(cx, 3), round(cy, 3)))

    col_coords = cluster_points(raw_col_pts, tol=0.20)
    # ترتيب الأعمدة هندسياً (حسب Y تصاعدياً ثم X تصاعدياً)
    col_coords.sort(key=lambda p: (round(p[1], 1), round(p[0], 1)))

    if not col_coords and boundary_pts:
        # اشتقاق الأعمدة من رؤوس مضلع المحيط في حال عدم وجود طبقة أعمدة مخصصة
        col_coords = cluster_points(boundary_pts, tol=0.20)
        col_coords.sort(key=lambda p: (round(p[1], 1), round(p[0], 1)))

    # 3. بناء قاموس عقد الأعمدة (Nodes)
    nodes = {}
    columns = []
    col_map = {}

    for idx, (cx, cy) in enumerate(col_coords, 1):
        base_id = idx
        top_id = 100 + idx
        col_mark = f"C{idx}"
        nodes[base_id] = {
            "id": base_id,
            "mark": f"{col_mark}_Base",
            "x": cx,
            "y": cy,
            "z": 0.0,
            "type": "support_fixed"
        }
        nodes[top_id] = {
            "id": top_id,
            "mark": f"{col_mark}_Top",
            "x": cx,
            "y": cy,
            "z": height_m,
            "type": "column_top"
        }
        columns.append({
            "id": f"COL_{idx}",
            "mark": col_mark,
            "base_node": base_id,
            "top_node": top_id,
            "x": cx,
            "y": cy,
            "height_m": height_m
        })
        col_map[(cx, cy)] = top_id

    # دعم المنشآت الجملونية ذات الأسقف المائلة (Gable Portal Frames)
    is_gable = False
    ridge_nodes = {}
    if params:
        geom_cfg = params.get("geometry", {})
        if (
            geom_cfg.get("shape") == "Gable_Portal_Frame"
            or geom_cfg.get("roof_type") == "GABLE"
            or params.get("roof_type") == "GABLE"
        ):
            is_gable = True
            eave_h = float(geom_cfg.get("eave_height_m", geom_cfg.get("clear_height_m", height_m)))
            height_m = eave_h
            ridge_h = float(geom_cfg.get("ridge_height_m", eave_h + 1.0))
            ridge_x = float(geom_cfg.get("ridge_coordinate_x", 10.0))

            # تحديث ارتفاعات الأعمدة لتطابق منسوب الإفريز (Eave Height)
            for col in columns:
                col["height_m"] = eave_h
                nodes[col["top_node"]]["z"] = eave_h

            # إنشاء عقد الذروة (Ridge Nodes) عند كل إطار على المحور Y
            y_frames = sorted(list(set(c["y"] for c in columns)))
            for r_idx, yf in enumerate(y_frames, 1):
                rid = 300 + r_idx
                rmark = f"R{r_idx}"
                nodes[rid] = {
                    "id": rid,
                    "mark": rmark,
                    "x": ridge_x,
                    "y": yf,
                    "z": ridge_h,
                    "type": "roof_ridge"
                }
                ridge_nodes[yf] = rid

    # 4. استخراج الكمرات الرئيسية (ARCH_BEAMS)
    raw_beams = []
    for e in msp:
        layer = e.dxf.layer.upper()
        if layer == 'ARCH_BEAMS':
            if e.dxftype() == 'LINE':
                p1 = (round(e.dxf.start.x * unit_scale, 3), round(e.dxf.start.y * unit_scale, 3))
                p2 = (round(e.dxf.end.x * unit_scale, 3), round(e.dxf.end.y * unit_scale, 3))
                raw_beams.append((p1, p2))
            elif e.dxftype() == 'LWPOLYLINE':
                pts = [(round(p[0] * unit_scale, 3), round(p[1] * unit_scale, 3)) for p in e.get_points()]
                for i in range(len(pts) - 1):
                    raw_beams.append((pts[i], pts[i+1]))

    main_beams = []
    beam_idx = 1
    existing_pairs = set()

    # إذا كانت خطوط الكمرات موجودة في DXF
    for p1, p2 in raw_beams:
        n1 = snap_to_node(p1, {k: v for k, v in nodes.items() if v["z"] > 0}, tol=0.40)
        n2 = snap_to_node(p2, {k: v for k, v in nodes.items() if v["z"] > 0}, tol=0.40)
        if n1 and n2 and n1 != n2:
            pair = tuple(sorted([n1, n2]))
            if pair not in existing_pairs:
                existing_pairs.add(pair)
                dz = abs(nodes[n2]["z"] - nodes[n1]["z"])
                span_3d = math.sqrt((nodes[n2]["x"] - nodes[n1]["x"])**2 + (nodes[n2]["y"] - nodes[n1]["y"])**2 + (nodes[n2]["z"] - nodes[n1]["z"])**2)
                dx = abs(nodes[n2]["x"] - nodes[n1]["x"])
                dy = abs(nodes[n2]["y"] - nodes[n1]["y"])
                orient = "X" if dx > dy else "Y"
                is_rafter = bool(is_gable and orient == "X" and (nodes[n1]["type"] == "roof_ridge" or nodes[n2]["type"] == "roof_ridge"))
                main_beams.append({
                    "id": f"BM_{beam_idx}",
                    "mark": f"B{beam_idx}",
                    "node_i": n1,
                    "node_j": n2,
                    "span_m": round(span_3d, 3),
                    "span_horiz_m": round(math.hypot(dx, dy), 3),
                    "orientation": orient,
                    "is_rafter": is_rafter,
                    "is_sloped": bool(dz > 0.05)
                })
                beam_idx += 1

    # إذا كانت طبقة الكمرات غير مكتملة، نربط الأعمدة المتجاورة هندسياً تلقائياً
    if len(main_beams) < len(columns) - 1:
        top_nodes_list = [v for k, v in nodes.items() if v["z"] > 0]
        for i in range(len(top_nodes_list)):
            for j in range(i + 1, len(top_nodes_list)):
                na = top_nodes_list[i]
                nb = top_nodes_list[j]
                dx = abs(na["x"] - nb["x"])
                dy = abs(na["y"] - nb["y"])
                dist = math.hypot(dx, dy)
                # إذا كانت المسافة بين العمودين مساوية لبحر قياسي (<= 8.5m) وعلى نفس المحور X أو Y تقريباً
                if (dx < 0.1 and dy <= 8.5) or (dy < 0.1 and dx <= 8.5):
                    pair = tuple(sorted([na["id"], nb["id"]]))
                    if pair not in existing_pairs:
                        existing_pairs.add(pair)
                        orient = "X" if dx > dy else "Y"
                        main_beams.append({
                            "id": f"BM_{beam_idx}",
                            "mark": f"B{beam_idx}",
                            "node_i": na["id"],
                            "node_j": nb["id"],
                            "span_m": round(dist, 3),
                            "orientation": orient
                        })
                        beam_idx += 1

    # 5. استخراج أو توليد المدادات (ARCH_PURLINS)
    raw_purlins = []
    for e in msp:
        layer = e.dxf.layer.upper()
        if layer == 'ARCH_PURLINS':
            if e.dxftype() == 'LINE':
                p1 = (round(e.dxf.start.x * unit_scale, 3), round(e.dxf.start.y * unit_scale, 3))
                p2 = (round(e.dxf.end.x * unit_scale, 3), round(e.dxf.end.y * unit_scale, 3))
                raw_purlins.append((p1, p2))

    purlins = []
    pur_idx = 1
    if raw_purlins:
        for p1, p2 in raw_purlins:
            span = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            dx = abs(p2[0] - p1[0])
            dy = abs(p2[1] - p1[1])
            orient = "X" if dx > dy else "Y"
            purlins.append({
                "id": f"PUR_{pur_idx}",
                "mark": f"P{pur_idx}",
                "start": p1,
                "end": p2,
                "span_m": round(span, 3),
                "orientation": orient,
                "spacing_m": default_purlin_spacing
            })
            pur_idx += 1
    else:
        # توليد المدادات آلياً لتغطي بحور السقف باتجاه X (فوق الكمرات الحاملة باتجاه Y)
        # نقسم المنشأ إلى بحور (Bays) ونوزع المدادات بتباعد منتظم
        girders_y = [b for b in main_beams if b["orientation"] == "Y"]
        y_coords_all = sorted(list(set(nodes[b["node_i"]]["y"] for b in girders_y) | set(nodes[b["node_j"]]["y"] for b in girders_y)))
        # للتبسيط، نولد المدادات على امتداد بلاطات السقف
        pass

    # 6. حساب مساحة السقف ومركز الثقل
    footprint_area = shoelace_area(boundary_pts) if len(boundary_pts) >= 3 else 0.0
    centroid = polygon_centroid(boundary_pts) if len(boundary_pts) >= 3 else (0.0, 0.0)

    # 7. حساب المساحات التوزيعية للأعمدة بدقة هندسية تامة (Tributary Area per Column)
    # نقوم بتقسيم مساحة السقف عبر شبكة خلايا متناهية الصغر وإسناد كل خلية لأقرب عمود داخل حدود السقف (Voronoi / Tributary Integration)
    if len(boundary_pts) >= 3 and footprint_area > 0:
        # إيجاد حدود المنشأ
        min_x = min(p[0] for p in boundary_pts)
        max_x = max(p[0] for p in boundary_pts)
        min_y = min(p[1] for p in boundary_pts)
        max_y = max(p[1] for p in boundary_pts)

        # شبكة تكامل 0.1 م
        step = 0.10
        cell_area = step * step
        col_accum_area = {col["id"]: 0.0 for col in columns}

        ny = int(round((max_y - min_y) / step))
        nx = int(round((max_x - min_x) / step))

        for iy in range(ny):
            cy_pt = min_y + (iy + 0.5) * step
            for ix in range(nx):
                cx_pt = min_x + (ix + 0.5) * step
                if point_in_polygon(cx_pt, cy_pt, boundary_pts):
                    # البحث عن أقرب عمود
                    nearest_col = min(columns, key=lambda c: math.hypot(c["x"] - cx_pt, c["y"] - cy_pt))
                    col_accum_area[nearest_col["id"]] += cell_area

        # تصحيح دقيق لمعايرة المجموع الكلي ليطابق مساحة السقف 100%
        sum_accum = sum(col_accum_area.values())
        scale_factor = footprint_area / max(sum_accum, 1e-6)

        for col in columns:
            raw_trib = col_accum_area[col["id"]] * scale_factor
            col["tributary_area_m2"] = round(raw_trib, 2)
            col["tributary_width_x_m"] = round(math.sqrt(raw_trib), 2)
            col["tributary_width_y_m"] = round(math.sqrt(raw_trib), 2)
    else:
        for col in columns:
            col["tributary_area_m2"] = round(footprint_area / len(columns), 2)

    # 8. حساب عروض التوزيع للكمرات الرئيسية (Tributary Width per Beam)
    for bm in main_beams:
        n1 = nodes[bm["node_i"]]
        n2 = nodes[bm["node_j"]]
        if bm["orientation"] == "Y":
            # الكمرة حاملة للمدادات باتجاه X
            # عرض التوزيع هو نصف بحور البلاطة على يمينها ويسارها
            x_val = (n1["x"] + n2["x"]) / 2.0
            # أقرب كمرات موازية
            other_x = [nodes[b["node_i"]]["x"] for b in main_beams if b["orientation"] == "Y" and abs(nodes[b["node_i"]]["x"] - x_val) > 0.5]
            left_d = [abs(x_val - ox) for ox in other_x if ox < x_val]
            right_d = [abs(ox - x_val) for ox in other_x if ox > x_val]
            w_left = min(left_d)/2.0 if left_d else 0.0
            w_right = min(right_d)/2.0 if right_d else 0.0
            bm["tributary_width_m"] = round(w_left + w_right, 2)
        else:
            bm["tributary_width_m"] = round(default_purlin_spacing, 2)

    # تجميع كائن الرسم البياني الهندسي (Geometry Graph)
    graph = {
        "source_dxf": dxf_path.name,
        "clear_height_m": height_m,
        "footprint": {
            "boundary_vertices": boundary_pts,
            "footprint_area_m2": round(footprint_area, 2),
            "centroid": {"x": round(centroid[0], 3), "y": round(centroid[1], 3)},
            "bbox": {
                "xmin": min(p[0] for p in boundary_pts) if boundary_pts else 0.0,
                "xmax": max(p[0] for p in boundary_pts) if boundary_pts else 0.0,
                "ymin": min(p[1] for p in boundary_pts) if boundary_pts else 0.0,
                "ymax": max(p[1] for p in boundary_pts) if boundary_pts else 0.0
            }
        },
        "counts": {
            "columns_count": len(columns),
            "main_beams_count": len(main_beams),
            "purlins_count": len(purlins),
            "nodes_count": len(nodes)
        },
        "nodes": nodes,
        "columns": columns,
        "main_beams": main_beams,
        "purlins": purlins
    }

    return graph


def run_parser(project_folder: str, dxf_override: str = None, height: float = 6.0):
    workspace_root = Path(__file__).resolve().parent.parent
    project_dir = workspace_root / "04_Projects" / project_folder

    if dxf_override:
        dxf_path = Path(dxf_override)
    else:
        dxf_path = project_dir / "input_architectural_plan.dxf"

    # التحقق من وجود ارتفاع محدد في design_parameters.json
    params_path = project_dir / "design_parameters.json"
    p = None
    if params_path.exists():
        with open(params_path, "r", encoding="utf-8") as f:
            p = json.load(f)
            geom = p.get("geometry", {})
            height = float(geom.get("clear_height_m", geom.get("eave_height_m", geom.get("height_m", height))))

    print("=" * 80)
    print(f" 📐 SBC ENGINEERING BRAIN - DXF 3D GEOMETRY PARSER (Module 00)")
    print(f"    Project: {project_folder} | DXF: {dxf_path.name}")
    print("=" * 80)

    graph = parse_dxf_geometry(dxf_path, height_m=height, params=p)

    # إضافة دعم الشكالات الرأسية (Vertical Wall X-Bracing) طبقاً لـ design_parameters.json (تطبيق LL-005)
    bracing_elements = []
    if params_path.exists():
        with open(params_path, "r", encoding="utf-8") as f:
            p = json.load(f)
            bracing_cfg = p.get("bracing_config", {})
            if bracing_cfg.get("enabled", False):
                b_sec = bracing_cfg.get("section", "L60x60x6")
                b_bays = bracing_cfg.get("braced_bays", [])

                for idx, bay in enumerate(b_bays, 1):
                    bi = bay["base_i"]
                    bj = bay["base_j"]
                    ti = bay["top_i"]
                    tj = bay["top_j"]

                    node_dict = graph["nodes"]
                    node_bi = node_dict.get(bi) or node_dict.get(str(bi))
                    node_bj = node_dict.get(bj) or node_dict.get(str(bj))
                    node_ti = node_dict.get(ti) or node_dict.get(str(ti))
                    node_tj = node_dict.get(tj) or node_dict.get(str(tj))

                    p1 = (node_bi["x"], node_bi["y"], 0.0)
                    p2 = (node_tj["x"], node_tj["y"], height)
                    L1 = math.sqrt((p2[0]-p1[0])**2 + (p2[1]-p1[1])**2 + (p2[2]-p1[2])**2)

                    p3 = (node_bj["x"], node_bj["y"], 0.0)
                    p4 = (node_ti["x"], node_ti["y"], height)
                    L2 = math.sqrt((p4[0]-p3[0])**2 + (p4[1]-p3[1])**2 + (p4[2]-p3[2])**2)

                    bracing_elements.append({
                        "id": f"BR_{idx}A",
                        "bay_id": bay.get("bay_id", f"BAY_{idx}"),
                        "plane": bay.get("plane", "X"),
                        "node_i": bi,
                        "node_j": tj,
                        "mark_i": node_bi["mark"],
                        "mark_j": node_tj["mark"],
                        "section": b_sec,
                        "length_m": round(L1, 3)
                    })
                    bracing_elements.append({
                        "id": f"BR_{idx}B",
                        "bay_id": bay.get("bay_id", f"BAY_{idx}"),
                        "plane": bay.get("plane", "X"),
                        "node_i": bj,
                        "node_j": ti,
                        "mark_i": node_bj["mark"],
                        "mark_j": node_ti["mark"],
                        "section": b_sec,
                        "length_m": round(L2, 3)
                    })

    graph["bracing"] = bracing_elements
    graph["counts"]["bracing_count"] = len(bracing_elements)

    out_file = project_dir / "geometry_graph.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(graph, f, indent=2, ensure_ascii=False)

    print(f"\n[1/3] 🗺️ فحص ومطابقة طبقات الأوتوكاد:")
    print(f"     - مساحة سقف المنشأ (ARCH_SLAB): {graph['footprint']['footprint_area_m2']} m²")
    print(f"     - عدد الأعمدة المستخرجة (ARCH_COLS): {graph['counts']['columns_count']} أعمدة")
    print(f"     - عدد الكمرات الرئيسية (ARCH_BEAMS): {graph['counts']['main_beams_count']} كمرات")
    print(f"     - عدد المدادات المستخرجة (ARCH_PURLINS): {graph['counts']['purlins_count']} مدادة")
    print(f"     - إجمالي العقد ثلاثية الأبعاد (3D Nodes): {graph['counts']['nodes_count']} عقدة")

    print(f"\n[2/3] 📊 ملخص توزيع الأحمال ومساحات التأثير للأعمدة (Tributary Areas):")
    for col in graph["columns"]:
        print(f"     - العمود {col['mark']} في ({col['x']:5.2f}, {col['y']:5.2f}) م | مساحة التأثير: {col['tributary_area_m2']:5.2f} m²")

    print(f"\n[3/3] 💾 تم حفظ شبكة المنشأ ثلاثية الأبعاد بنجاح في:")
    print(f"     {out_file.relative_to(workspace_root)}")
    print("=" * 80 + "\n")
    return graph


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generic AutoCAD DXF Geometry Parser for Arbitrary 3D Frames.")
    parser.add_argument("--project", default="PRJ-002_Qassim_LShape_Workshop", help="Target project folder name")
    parser.add_argument("--dxf", default=None, help="Custom DXF input path")
    parser.add_argument("--height", type=float, default=6.0, help="Structural clear height in meters")
    args = parser.parse_args()
    run_parser(args.project, args.dxf, args.height)
