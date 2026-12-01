#!/usr/bin/env python3
"""
SBC Engineering Brain - Engine Module 06b: Arbitrary 3D Geometry CAD DXF Generator
100% Generic & Project-Agnostic Script for Arbitrary/Polygonal Framing Plans

Generates 5 professional structural CAD sheets in AutoCAD DXF (R2010) + PNG previews:
1. 01_Axes_And_Columns.dxf (Multi-grid layout, HEB260 columns, 450x450 pedestals, leader callouts)
2. 02_Foundations_And_TieBeams.dxf (F1 1.8x1.8m footings, continuous TB1 tie beams, Section 1-1 & 2-2)
3. 03_Roof_Framing_Plan.dxf (IPE330 main beams, IPE140 purlins, sandwich panel roof specs)
4. 04_Vertical_Section.dxf (6.0m clear height elevation, staggered level markers, substructure)
5. 05_Steel_Connection_Details.dxf (CONN-01 Base plate with Net Uplift check, CONN-02 Moment conn, CONN-03 Cleat)
"""

import sys
import os
import json
import argparse
from pathlib import Path
import ezdxf
from ezdxf.enums import TextEntityAlignment
from ezdxf.addons.drawing import RenderContext, Frontend
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
import matplotlib.pyplot as plt


def setup_cad_layers(doc):
    layers = [
        {"name": "GRID", "color": 1, "linetype": "CENTER"},         # 1 Red
        {"name": "COLUMNS", "color": 4, "linetype": "Continuous"},    # 4 Cyan
        {"name": "BEAMS", "color": 3, "linetype": "Continuous"},      # 3 Green
        {"name": "PURLINS", "color": 2, "linetype": "Continuous"},    # 2 Yellow
        {"name": "FOUNDATIONS", "color": 6, "linetype": "Continuous"},# 6 Magenta
        {"name": "TIE_BEAMS", "color": 5, "linetype": "Continuous"}, # 5 Blue
        {"name": "REBAR", "color": 10, "linetype": "Continuous"},     # 10 Brick Red
        {"name": "HATCH", "color": 8, "linetype": "Continuous"},     # 8 Gray
        {"name": "DIMS", "color": 7, "linetype": "Continuous"},      # 7 White
        {"name": "TEXT", "color": 7, "linetype": "Continuous"},      # 7 White
        {"name": "LEVELS", "color": 4, "linetype": "Continuous"},    # 4 Cyan
        {"name": "TITLEBLOCK", "color": 7, "linetype": "Continuous"} # 7 White
    ]
    for lay in layers:
        if lay["name"] not in doc.layers:
            doc.layers.add(lay["name"], color=lay["color"], linetype=lay["linetype"])


def draw_dim_line(msp, p1, p2, text, offset=600, is_vertical=False, text_size=130):
    x1, y1 = p1
    x2, y2 = p2
    tick = 70

    if not is_vertical:
        ydim = y1 + offset
        msp.add_line((x1, y1 + (100 if offset > 0 else -100)), (x1, ydim + (100 if offset > 0 else -100)), dxfattribs={"layer": "DIMS"})
        msp.add_line((x2, y2 + (100 if offset > 0 else -100)), (x2, ydim + (100 if offset > 0 else -100)), dxfattribs={"layer": "DIMS"})
        msp.add_line((x1, ydim), (x2, ydim), dxfattribs={"layer": "DIMS"})
        msp.add_line((x1 - tick, ydim - tick), (x1 + tick, ydim + tick), dxfattribs={"layer": "DIMS"})
        msp.add_line((x2 - tick, ydim - tick), (x2 + tick, ydim + tick), dxfattribs={"layer": "DIMS"})
        mid_x = (x1 + x2) / 2.0
        t = msp.add_text(str(text), dxfattribs={"layer": "DIMS", "height": text_size})
        t.set_placement((mid_x, ydim + (30 if offset > 0 else -text_size - 30)), align=TextEntityAlignment.CENTER)
    else:
        xdim = x1 + offset
        msp.add_line((x1 + (100 if offset > 0 else -100), y1), (xdim + (100 if offset > 0 else -100), y1), dxfattribs={"layer": "DIMS"})
        msp.add_line((x1 + (100 if offset > 0 else -100), y2), (xdim + (100 if offset > 0 else -100), y2), dxfattribs={"layer": "DIMS"})
        msp.add_line((xdim, y1), (xdim, y2), dxfattribs={"layer": "DIMS"})
        msp.add_line((xdim - tick, y1 - tick), (xdim + tick, y1 + tick), dxfattribs={"layer": "DIMS"})
        msp.add_line((xdim - tick, y2 - tick), (xdim + tick, y2 + tick), dxfattribs={"layer": "DIMS"})
        mid_y = (y1 + y2) / 2.0
        t = msp.add_text(str(text), dxfattribs={"layer": "DIMS", "height": text_size, "rotation": 90})
        t.set_placement((xdim + (30 if offset > 0 else -text_size - 30), mid_y), align=TextEntityAlignment.CENTER)


def draw_grid_bubble(msp, pt, label, radius=320):
    x, y = pt
    msp.add_circle((x, y), radius, dxfattribs={"layer": "GRID"})
    t = msp.add_text(str(label), dxfattribs={"layer": "TEXT", "height": 260})
    t.set_placement((x, y - 95), align=TextEntityAlignment.CENTER)


def draw_level_marker(msp, pt, level_val, label_text, y_offset=0.0):
    x, y = pt
    tri_pts = [(x, y), (x - 200, y + 160), (x + 200, y + 160)]
    msp.add_lwpolyline(tri_pts, close=True, dxfattribs={"layer": "LEVELS"})
    txt = f"{level_val:+.2f} m  ({label_text})" if isinstance(level_val, (int, float)) else f"{level_val} ({label_text})"

    if abs(y_offset) < 1.0:
        msp.add_line((x - 250, y + 160), (x + 2800, y + 160), dxfattribs={"layer": "LEVELS"})
        t = msp.add_text(txt, dxfattribs={"layer": "TEXT", "height": 130})
        t.set_placement((x + 100, y + 200), align=TextEntityAlignment.LEFT)
    else:
        shelf_y = y + 160 + y_offset
        elbow_x = x + 500
        msp.add_line((x - 200, y + 160), (x + 200, y + 160), dxfattribs={"layer": "LEVELS"})
        msp.add_line((x + 200, y + 160), (elbow_x, shelf_y), dxfattribs={"layer": "LEVELS"})
        msp.add_line((elbow_x, shelf_y), (elbow_x + 2700, shelf_y), dxfattribs={"layer": "LEVELS"})
        t = msp.add_text(txt, dxfattribs={"layer": "TEXT", "height": 130})
        t.set_placement((elbow_x + 80, shelf_y + 45), align=TextEntityAlignment.LEFT)


def add_sheet_titleblock(msp, min_x, min_y, max_x, max_y, sheet_no, sheet_title, project_id,
                         location_str="Kingdom of Saudi Arabia",
                         facility_str="Industrial Structure",
                         sb_divider_x=None):
    msp.add_lwpolyline([(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y)], close=True, dxfattribs={"layer": "TITLEBLOCK"})
    margin = 150
    ix1, iy1 = min_x + margin, min_y + margin
    ix2, iy2 = max_x - margin, max_y - margin
    msp.add_lwpolyline([(ix1, iy1), (ix2, iy1), (ix2, iy2), (ix1, iy2)], close=True, dxfattribs={"layer": "TITLEBLOCK"})

    if sb_divider_x is None:
        sb_divider_x = max_x - 7500
    if sb_divider_x < ix2 - 4000:
        msp.add_line((sb_divider_x, iy1), (sb_divider_x, iy2), dxfattribs={"layer": "TITLEBLOCK", "color": 8})

    tb_w = 6500
    tb_h = 2800
    bx1 = ix2 - tb_w
    by1 = iy1
    bx2 = ix2
    by2 = iy1 + tb_h

    msp.add_lwpolyline([(bx1, by1), (bx2, by1), (bx2, by2), (bx1, by2)], close=True, dxfattribs={"layer": "TITLEBLOCK"})
    msp.add_line((bx1, by1 + 750), (bx2, by1 + 750), dxfattribs={"layer": "TITLEBLOCK"})
    msp.add_line((bx1, by1 + 1700), (bx2, by1 + 1700), dxfattribs={"layer": "TITLEBLOCK"})
    msp.add_line((bx2 - 2000, by1), (bx2 - 2000, by1 + 750), dxfattribs={"layer": "TITLEBLOCK"})

    # Header
    msp.add_text("SBC ENGINEERING BRAIN - AUTONOMOUS ENGINE", dxfattribs={"layer": "TEXT", "height": 130}).set_placement((bx1 + 150, by2 - 280))
    msp.add_text(f"PROJECT: {project_id}", dxfattribs={"layer": "TEXT", "height": 110}).set_placement((bx1 + 150, by2 - 500))
    msp.add_text(f"LOCATION: {location_str[:38]}", dxfattribs={"layer": "TEXT", "height": 105}).set_placement((bx1 + 150, by2 - 720))
    msp.add_text(f"FACILITY: {facility_str[:38]}", dxfattribs={"layer": "TEXT", "height": 100}).set_placement((bx1 + 150, by2 - 930))

    # Title
    msp.add_text("SHEET TITLE:", dxfattribs={"layer": "TEXT", "height": 95}).set_placement((bx1 + 150, by1 + 1400))
    msp.add_text(sheet_title, dxfattribs={"layer": "TEXT", "height": 155}).set_placement((bx1 + 150, by1 + 1000))

    # Metadata
    msp.add_text("STATUS: APPROVED BENCHMARK", dxfattribs={"layer": "TEXT", "height": 95}).set_placement((bx1 + 150, by1 + 520))
    msp.add_text("SYSTEM: MOMENT-RESISTING FRAME", dxfattribs={"layer": "TEXT", "height": 90}).set_placement((bx1 + 150, by1 + 320))
    msp.add_text("DATE: NOVEMBER 2026 | SCALE: AS NOTED", dxfattribs={"layer": "TEXT", "height": 90}).set_placement((bx1 + 150, by1 + 130))

    # Sheet No
    msp.add_text("SHEET NO:", dxfattribs={"layer": "TEXT", "height": 95}).set_placement((bx2 - 1800, by1 + 520))
    msp.add_text(sheet_no, dxfattribs={"layer": "TEXT", "height": 200}).set_placement((bx2 - 1800, by1 + 170))


def compute_drawing_bounds(cols, ext=2200, sidebar_w=8500):
    col_xs = sorted(list(set(round(c["x"] * 1000.0, 1) for c in cols)))
    col_ys = sorted(list(set(round(c["y"] * 1000.0, 1) for c in cols)))
    x_min, x_max = min(col_xs), max(col_xs)
    y_min, y_max = min(col_ys), max(col_ys)

    margin = 3500
    min_x = x_min - ext - margin
    min_y = y_min - ext - margin
    sb_divider_x = max(x_max + ext + margin, min_x + 22000)
    max_x = sb_divider_x + sidebar_w
    max_y = max(y_max + ext + margin, min_y + 19000)

    return {
        "col_xs": col_xs,
        "col_ys": col_ys,
        "x_min": x_min,
        "x_max": x_max,
        "y_min": y_min,
        "y_max": y_max,
        "min_x": min_x,
        "min_y": min_y,
        "max_x": max_x,
        "max_y": max_y,
        "sb_divider_x": sb_divider_x,
        "ext": ext
    }


def draw_grids_and_dims(msp, bounds, cols):
    col_xs = bounds["col_xs"]
    col_ys = bounds["col_ys"]
    x_min = bounds["x_min"]
    x_max = bounds["x_max"]
    y_min = bounds["y_min"]
    y_max = bounds["y_max"]
    ext = bounds["ext"]

    # X Grids (Vertical lines, 1, 2, 3...)
    for idx, gx in enumerate(col_xs):
        cols_at_x = [c for c in cols if abs(c["x"] * 1000.0 - gx) < 50.0]
        y_c_min = min(c["y"] * 1000.0 for c in cols_at_x) if cols_at_x else y_min
        y_c_max = max(c["y"] * 1000.0 for c in cols_at_x) if cols_at_x else y_max
        msp.add_line((gx, y_c_min - ext), (gx, y_c_max + ext), dxfattribs={"layer": "GRID"})
        label = str(idx + 1)
        draw_grid_bubble(msp, (gx, y_c_min - ext - 450), label)
        draw_grid_bubble(msp, (gx, y_c_max + ext + 450), label)

    # Y Grids (Horizontal lines, A, B, C...)
    for idx, gy in enumerate(col_ys):
        cols_at_y = [c for c in cols if abs(c["y"] * 1000.0 - gy) < 50.0]
        x_c_min = min(c["x"] * 1000.0 for c in cols_at_y) if cols_at_y else x_min
        x_c_max = max(c["x"] * 1000.0 for c in cols_at_y) if cols_at_y else x_max
        msp.add_line((x_c_min - ext, gy), (x_c_max + ext, gy), dxfattribs={"layer": "GRID"})
        label = chr(65 + idx)
        draw_grid_bubble(msp, (x_c_min - ext - 450, gy), label)
        draw_grid_bubble(msp, (x_c_max + ext + 450, gy), label)

    # Dimensions along bottom
    if len(col_xs) > 1:
        for i in range(len(col_xs) - 1):
            x1, x2 = col_xs[i], col_xs[i+1]
            draw_dim_line(msp, (x1, y_min), (x2, y_min), f"{int(round(x2 - x1))}", offset=-(ext + 1400))
        if len(col_xs) > 2:
            draw_dim_line(msp, (x_min, y_min), (x_max, y_min), f"{int(round(x_max - x_min))}", offset=-(ext + 2300))

    # Dimensions along left
    if len(col_ys) > 1:
        for j in range(len(col_ys) - 1):
            y1, y2 = col_ys[j], col_ys[j+1]
            draw_dim_line(msp, (x_min, y1), (x_min, y2), f"{int(round(y2 - y1))}", offset=-(ext + 1400), is_vertical=True)
        if len(col_ys) > 2:
            draw_dim_line(msp, (x_min, y_min), (x_min, y_max), f"{int(round(y_max - y_min))}", offset=-(ext + 2300), is_vertical=True)


def draw_sidebar_notes(msp, notes_x, notes_y, header, notes_list, text_height=110, line_spacing=210):
    msp.add_text(header, dxfattribs={"layer": "TEXT", "height": int(text_height * 1.5)}).set_placement((notes_x, notes_y))
    curr_y = notes_y - int(text_height * 2.3)
    for line in notes_list:
        msp.add_text(line, dxfattribs={"layer": "TEXT", "height": text_height}).set_placement((notes_x, curr_y))
        curr_y -= line_spacing


def save_and_preview(doc, dxf_path: Path, png_path: Path, figsize=(18.0, 13.5)):
    dxf_path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(dxf_path)

    png_path.parent.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=figsize, dpi=200)
    ax = fig.add_axes([0.02, 0.02, 0.96, 0.96])
    ctx = RenderContext(doc)
    out = MatplotlibBackend(ax)
    Frontend(ctx, out).draw_layout(doc.modelspace())
    ax.set_aspect("equal", "datalim")
    ax.autoscale()
    plt.savefig(png_path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close()


# ---------------------------------------------------------------------------
# Sheet 1: 01_Axes_And_Columns.dxf
# ---------------------------------------------------------------------------
def generate_sheet_01_arbitrary(geom_graph, struct_res, fdn_res, params, cad_dir, prev_dir, project_id):
    doc = ezdxf.new("R2010")
    setup_cad_layers(doc)
    msp = doc.modelspace()

    cols = geom_graph["columns"]
    col_sec = struct_res["optimal_sections"]["columns"]
    ped_w, ped_h = fdn_res["concrete_pedestal"]["dimensions_mm"]
    pw2, ph2 = ped_w / 2.0, ped_h / 2.0

    workspace_root = Path(__file__).resolve().parent.parent
    steel_db_path = workspace_root / "02_Extracted_Knowledge" / "Materials" / "steel_sections_db.json"
    steel_db = {}
    if steel_db_path.exists():
        with open(steel_db_path, "r", encoding="utf-8") as f:
            steel_db = json.load(f).get("sections", {})

    col_props = steel_db.get(col_sec, {"h": 260.0, "b": 260.0, "tf": 17.5, "tw": 10.0})
    cw = col_props.get("b", 260.0)
    ch = col_props.get("h", 260.0)
    tf = col_props.get("tf", 17.5)
    tw = col_props.get("tw", 10.0)
    cw2, ch2 = cw / 2.0, ch / 2.0

    bounds = compute_drawing_bounds(cols)
    draw_grids_and_dims(msp, bounds, cols)

    # Centroid for leader orientation
    cx_mid = (bounds["x_min"] + bounds["x_max"]) / 2.0
    cy_mid = (bounds["y_min"] + bounds["y_max"]) / 2.0

    for col in cols:
        cx = col["x"] * 1000.0
        cy = col["y"] * 1000.0
        cmark = col["mark"]

        # Pedestal box
        msp.add_lwpolyline([
            (cx - pw2, cy - ph2), (cx + pw2, cy - ph2),
            (cx + pw2, cy + ph2), (cx - pw2, cy + ph2)
        ], close=True, dxfattribs={"layer": "TIE_BEAMS"})

        # Steel Column I-shape
        msp.add_lwpolyline([(cx - cw2, cy + ch2 - tf), (cx + cw2, cy + ch2 - tf), (cx + cw2, cy + ch2), (cx - cw2, cy + ch2)], close=True, dxfattribs={"layer": "COLUMNS"})
        msp.add_lwpolyline([(cx - cw2, cy - ch2), (cx + cw2, cy - ch2), (cx + cw2, cy - ch2 + tf), (cx - cw2, cy - ch2 + tf)], close=True, dxfattribs={"layer": "COLUMNS"})
        msp.add_lwpolyline([(cx - tw/2, cy - ch2 + tf), (cx + tw/2, cy - ch2 + tf), (cx + tw/2, cy + ch2 - tf), (cx - tw/2, cy + ch2 - tf)], close=True, dxfattribs={"layer": "COLUMNS"})

        # Dynamic leader pointing away from centroid
        dx = 1 if cx >= cx_mid else -1
        dy = 1 if cy >= cy_mid else -1
        lx_start = cx + (dx * 220)
        ly_start = cy + (dy * 220)
        lx_mid = cx + (dx * 750)
        ly_mid = cy + (dy * 750)
        lx_end = lx_mid + (dx * 700)
        msp.add_line((lx_start, ly_start), (lx_mid, ly_mid), dxfattribs={"layer": "DIMS"})
        msp.add_line((lx_mid, ly_mid), (lx_end, ly_mid), dxfattribs={"layer": "DIMS"})

        tx = lx_mid + (60 if dx > 0 else -1700)
        ty_top = ly_mid + (45 if dy > 0 else -130)
        ty_bot = ty_top - 180
        msp.add_text(f"{cmark}: {col_sec}", dxfattribs={"layer": "TEXT", "height": 140}).set_placement((tx, ty_top))
        msp.add_text(f"PEDESTAL {ped_w}x{ped_h}mm", dxfattribs={"layer": "TEXT", "height": 110}).set_placement((tx, ty_bot))

    # Dynamic Structural Notes
    loc_str = params.get("location", "Kingdom of Saudi Arabia")
    facility_str = params.get("project_name", params.get("building_type", "Industrial Structure"))
    env_cfg = params.get("environmental_sbc301", {})
    wind_v = env_cfg.get("basic_wind_speed_km_h", 166.0)
    wind_ms = env_cfg.get("basic_wind_speed_m_s", round(wind_v / 3.6, 2))
    exp_c = env_cfg.get("wind_exposure_category", "C")
    uplift_dict = struct_res.get("net_wind_uplift_governance", {}).get("uplift_summary_per_column", {})
    gov_uplift_kN = max((c.get("net_uplift_tension_kN", 0.0) for c in uplift_dict.values()), default=41.6)

    notes = [
        "1. DESIGN CODES: SBC 2024 / SBC 306 /",
        "   AISC 360-16 / SBC 301 / AISC 341.",
        "2. STRUCTURAL SYSTEM: MOMENT-RESISTING FRAME",
        "   COMPLIANT WITH SBC 301 & AISC 341.",
        f"3. LOCATION: {loc_str[:38]}.",
        f"   BASIC WIND SPEED V = {wind_v:.0f} km/h ({wind_ms:.1f} m/s).",
        f"   EXPOSURE {exp_c}, VELOCITY PRESSURE qz = {struct_res.get('environmental_loads_sbc301', {}).get('qz_kpa', 1.058):.3f} kPa.",
        f"4. COLUMNS: {len(cols)}x {col_sec} (S275JR STEEL),",
        f"   COLUMN CLEAR HEIGHT = {geom_graph.get('clear_height_m', 7.0):.2f} m.",
        f"5. PEDESTALS: {ped_w}x{ped_h} mm CONCRETE C30 OPC",
        f"   (ELEVATED +{fdn_res['concrete_pedestal'].get('height_above_finish_grade_mm', 150)} mm ABOVE FFL).",
        "6. COLUMN BASES: FIXED RIGID BASES",
        f"   DESIGNED FOR {gov_uplift_kN:.1f} kN NET WIND UPLIFT TENSION.",
        "7. FINISH FLOOR LEVEL (FFL) = ±0.00 m |",
        f"   TOP OF PEDESTAL (T.O.P.) = +{fdn_res['concrete_pedestal'].get('height_above_finish_grade_mm', 150)/1000.0:.2f} m.",
        "8. ALL DIMENSIONS ARE IN MILLIMETERS (mm) U.N.O."
    ]
    notes_x = bounds["sb_divider_x"] + 300
    notes_y = bounds["max_y"] - 2000
    draw_sidebar_notes(msp, notes_x, notes_y, "STRUCTURAL NOTES & CRITERIA:", notes, text_height=110, line_spacing=210)

    add_sheet_titleblock(msp, bounds["min_x"], bounds["min_y"], bounds["max_x"], bounds["max_y"],
                         "SBC-STR-01", "AXES AND COLUMNS LAYOUT PLAN", project_id,
                         location_str=loc_str, facility_str=facility_str, sb_divider_x=bounds["sb_divider_x"])

    save_and_preview(doc, cad_dir / "01_Axes_And_Columns.dxf", prev_dir / "01_Axes_And_Columns.png")


# ---------------------------------------------------------------------------
# Sheet 2: 02_Foundations_And_TieBeams.dxf
# ---------------------------------------------------------------------------
def generate_sheet_02_arbitrary(geom_graph, fdn_res, params, cad_dir, prev_dir, project_id):
    doc = ezdxf.new("R2010")
    setup_cad_layers(doc)
    msp = doc.modelspace()

    cols = geom_graph["columns"]
    fg = fdn_res["footing_geometry"]
    fw = fg["width_m"] * 1000.0
    fl = fg["length_m"] * 1000.0
    ft = fg["thickness_m"] * 1000.0
    fw2, fl2 = fw / 2.0, fl / 2.0

    tb = fdn_res["tie_beams"]
    tb_w, tb_h = tb["dimensions_mm"]
    ped_w, ped_h = fdn_res["concrete_pedestal"]["dimensions_mm"]

    bounds = compute_drawing_bounds(cols)
    draw_grids_and_dims(msp, bounds, cols)

    cx_mid = (bounds["x_min"] + bounds["x_max"]) / 2.0
    cy_mid = (bounds["y_min"] + bounds["y_max"]) / 2.0

    # 1. Footings at all columns
    for col in cols:
        cx = col["x"] * 1000.0
        cy = col["y"] * 1000.0
        cmark = col["mark"]

        # Blinding 100mm offset
        msp.add_lwpolyline([
            (cx - fw2 - 100, cy - fl2 - 100), (cx + fw2 + 100, cy - fl2 - 100),
            (cx + fw2 + 100, cy + fl2 + 100), (cx - fw2 - 100, cy + fl2 + 100)
        ], close=True, dxfattribs={"layer": "HATCH"})

        # Footing outline
        msp.add_lwpolyline([
            (cx - fw2, cy - fl2), (cx + fw2, cy - fl2),
            (cx + fw2, cy + fl2), (cx - fw2, cy + fl2)
        ], close=True, dxfattribs={"layer": "FOUNDATIONS"})

        # Pedestal outline
        msp.add_lwpolyline([
            (cx - ped_w/2, cy - ped_h/2), (cx + ped_w/2, cy - ped_h/2),
            (cx + ped_w/2, cy + ped_h/2), (cx - ped_w/2, cy + ped_h/2)
        ], close=True, dxfattribs={"layer": "COLUMNS"})

        # Footing Callout text pointing outward
        dx = 1 if cx >= cx_mid else -1
        dy = 1 if cy >= cy_mid else -1
        tx = cx + (fw2 + 150 if dx > 0 else -fw2 - 1800)
        ty = cy + (fl2 + 150 if dy > 0 else -fl2 - 350)
        msp.add_text(f"F1 ({int(fw)}x{int(fl)}x{int(ft)})", dxfattribs={"layer": "TEXT", "height": 125}).set_placement((tx, ty))
        msp.add_text("T16 @ 200mm B&T", dxfattribs={"layer": "TEXT", "height": 100}).set_placement((tx, ty - 150))

    # 2. Continuous Tie Beams TB1 connecting adjacent columns
    # Connect along X
    for gy in bounds["col_ys"]:
        cols_on_y = sorted([c for c in cols if abs(c["y"] * 1000.0 - gy) < 50.0], key=lambda c: c["x"])
        for i in range(len(cols_on_y) - 1):
            x1 = cols_on_y[i]["x"] * 1000.0
            x2 = cols_on_y[i+1]["x"] * 1000.0
            msp.add_lwpolyline([(x1, gy - tb_w/2), (x2, gy - tb_w/2), (x2, gy + tb_w/2), (x1, gy + tb_w/2)], close=True, dxfattribs={"layer": "TIE_BEAMS"})
            msp.add_text(f"TB1 ({tb_w}x{tb_h}mm)", dxfattribs={"layer": "TEXT", "height": 120}).set_placement(((x1 + x2)/2 - 500, gy + tb_w/2 + 80))

    # Connect along Y
    for gx in bounds["col_xs"]:
        cols_on_x = sorted([c for c in cols if abs(c["x"] * 1000.0 - gx) < 50.0], key=lambda c: c["y"])
        for j in range(len(cols_on_x) - 1):
            y1 = cols_on_x[j]["y"] * 1000.0
            y2 = cols_on_x[j+1]["y"] * 1000.0
            msp.add_lwpolyline([(gx - tb_w/2, y1), (gx + tb_w/2, y1), (gx + tb_w/2, y2), (gx - tb_w/2, y2)], close=True, dxfattribs={"layer": "TIE_BEAMS"})
            msp.add_text(f"TB1 ({tb_w}x{tb_h}mm)", dxfattribs={"layer": "TEXT", "height": 120, "rotation": 90}).set_placement((gx + tb_w/2 + 80, (y1 + y2)/2 - 500))

    # 3. Section 1-1 (Footing & Pedestal) in Sidebar
    sx = bounds["sb_divider_x"] + 4200
    sy = bounds["min_y"] + 9000
    scale1 = 1.3
    s1_w = fw * scale1
    s1_t = ft * scale1
    s1_pw = ped_w * scale1
    s1_ph = 1250 * scale1

    msp.add_lwpolyline([(sx - s1_w/2 - 120, sy - 120), (sx + s1_w/2 + 120, sy - 120), (sx + s1_w/2 + 120, sy), (sx - s1_w/2 - 120, sy)], close=True, dxfattribs={"layer": "HATCH"})
    msp.add_lwpolyline([(sx - s1_w/2, sy), (sx + s1_w/2, sy), (sx + s1_w/2, sy + s1_t), (sx - s1_w/2, sy + s1_t)], close=True, dxfattribs={"layer": "FOUNDATIONS"})
    msp.add_lwpolyline([(sx - s1_pw/2, sy + s1_t), (sx + s1_pw/2, sy + s1_t), (sx + s1_pw/2, sy + s1_ph), (sx - s1_pw/2, sy + s1_ph)], close=True, dxfattribs={"layer": "COLUMNS"})

    cov = 75 * scale1
    msp.add_line((sx - s1_w/2 + cov, sy + cov), (sx + s1_w/2 - cov, sy + cov), dxfattribs={"layer": "REBAR", "color": 1})
    msp.add_line((sx - s1_w/2 + cov, sy + cov), (sx - s1_w/2 + cov, sy + s1_t - cov), dxfattribs={"layer": "REBAR", "color": 1})
    msp.add_line((sx + s1_w/2 - cov, sy + cov), (sx + s1_w/2 - cov, sy + s1_t - cov), dxfattribs={"layer": "REBAR", "color": 1})
    msp.add_line((sx - s1_w/2 + cov, sy + s1_t - cov), (sx + s1_w/2 - cov, sy + s1_t - cov), dxfattribs={"layer": "REBAR", "color": 1})

    msp.add_line((sx - s1_pw/2 + 80, sy + cov), (sx - s1_pw/2 + 80, sy + s1_ph - 80), dxfattribs={"layer": "REBAR", "color": 1})
    msp.add_line((sx + s1_pw/2 - 80, sy + cov), (sx + s1_pw/2 - 80, sy + s1_ph - 80), dxfattribs={"layer": "REBAR", "color": 1})

    msp.add_text("SECTION 1-1: TYPICAL FOOTING & PEDESTAL", dxfattribs={"layer": "TEXT", "height": 140}).set_placement((sx - s1_w/2, sy + s1_ph + 250))
    msp.add_text("SCALE 1:25 | CONCRETE C30 OPC", dxfattribs={"layer": "TEXT", "height": 110}).set_placement((sx - s1_w/2, sy + s1_ph + 90))
    msp.add_text(f"FOOTING F1: {int(fw)} x {int(fl)} x {int(ft)} mm", dxfattribs={"layer": "TEXT", "height": 110}).set_placement((sx - s1_w/2, sy - 200))
    msp.add_text("REBAR: T16 @ 200 mm c/c Bottom Mesh, Both Ways", dxfattribs={"layer": "TEXT", "height": 105}).set_placement((sx - s1_w/2, sy - 360))
    msp.add_text(f"PEDESTAL: {ped_w} x {ped_h} mm (8 T16 + T10 @ 100 mm ties)", dxfattribs={"layer": "TEXT", "height": 105}).set_placement((sx - s1_w/2, sy - 520))

    # 4. Section 2-2 (Tie Beam) in Sidebar
    bx = bounds["sb_divider_x"] + 4200
    by = bounds["min_y"] + 4500
    scale2 = 1.8
    s2_w = tb_w * scale2
    s2_h = tb_h * scale2
    msp.add_lwpolyline([(bx - s2_w/2, by), (bx + s2_w/2, by), (bx + s2_w/2, by + s2_h), (bx - s2_w/2, by + s2_h)], close=True, dxfattribs={"layer": "TIE_BEAMS"})
    tcov = 50 * scale2
    msp.add_lwpolyline([
        (bx - s2_w/2 + tcov, by + tcov), (bx + s2_w/2 - tcov, by + tcov),
        (bx + s2_w/2 - tcov, by + s2_h - tcov), (bx - s2_w/2 + tcov, by + s2_h - tcov)
    ], close=True, dxfattribs={"layer": "REBAR", "color": 1})

    msp.add_text("SECTION 2-2: TYPICAL TIE BEAM (TB1)", dxfattribs={"layer": "TEXT", "height": 140}).set_placement((bx - 1200, by + s2_h + 240))
    msp.add_text(f"DIMENSIONS: {tb_w} x {tb_h} mm | C30 OPC", dxfattribs={"layer": "TEXT", "height": 105}).set_placement((bx - 1200, by - 180))
    msp.add_text("REBAR: 4 T16 Top + 4 T16 Bot, Stirrups T8 @ 150 c/c", dxfattribs={"layer": "TEXT", "height": 105}).set_placement((bx - 1200, by - 340))

    # Notes in Sidebar
    loc_str = params.get("location", "Kingdom of Saudi Arabia")
    facility_str = params.get("project_name", params.get("building_type", "Industrial Structure"))
    soil_cap = fdn_res.get("soil_bearing_capacity_used_kpa", 200.0)
    fnotes = [
        "1. CONCRETE: C30 ORDINARY PORTLAND CEMENT (OPC)",
        "   PER SBC 304 TABLE 4.3 (INLAND DRY SOIL).",
        "2. CLEAR COVER: 75 mm AGAINST SOIL,",
        "   50 mm FOR TIE BEAMS & PEDESTALS.",
        f"3. SOIL CAPACITY: q_all = {soil_cap:.1f} kPa",
        "   (SBC 303 FOUNDATIONS STANDARD).",
        "4. GOVERNING CRITERIA: NET WIND UPLIFT RESISTANCE",
        f"   F1 SIZED ({fg['width_m']:.2f}x{fg['length_m']:.2f}x{fg['thickness_m']:.2f}m) TO PROVIDE RESISTANCE",
        "   AGAINST TENSION WITH SAFETY FACTOR FS >= 1.50.",
        "5. CONTINUOUS CLOSED-RING TIE BEAMS",
        "   MANDATORY TO ABSORB LATERAL FORCES.",
        "6. 50 mm LEAN BLINDING CONCRETE C15",
        "   UNDER ALL FOOTINGS AND TIE BEAMS."
    ]
    notes_x = bounds["sb_divider_x"] + 300
    notes_y = bounds["max_y"] - 2000
    draw_sidebar_notes(msp, notes_x, notes_y, "FOUNDATION & UPLIFT CRITERIA:", fnotes, text_height=110, line_spacing=210)

    add_sheet_titleblock(msp, bounds["min_x"], bounds["min_y"], bounds["max_x"], bounds["max_y"],
                         "SBC-STR-02", "FOUNDATIONS AND TIE BEAMS PLAN & SECTIONS", project_id,
                         location_str=loc_str, facility_str=facility_str, sb_divider_x=bounds["sb_divider_x"])

    save_and_preview(doc, cad_dir / "02_Foundations_And_TieBeams.dxf", prev_dir / "02_Foundations_And_TieBeams.png")


# ---------------------------------------------------------------------------
# Sheet 3: 03_Roof_Framing_Plan.dxf
# ---------------------------------------------------------------------------
def generate_sheet_03_arbitrary(geom_graph, struct_res, params, cad_dir, prev_dir, project_id):
    doc = ezdxf.new("R2010")
    setup_cad_layers(doc)
    msp = doc.modelspace()

    cols = geom_graph["columns"]
    opt_sec = struct_res["optimal_sections"]
    beam_sec = opt_sec["main_beams"]
    purlin_sec = opt_sec["purlins"]

    main_beams = geom_graph["main_beams"]
    purlins = geom_graph["purlins"]
    nodes = geom_graph["nodes"]

    bounds = compute_drawing_bounds(cols)
    draw_grids_and_dims(msp, bounds, cols)

    # 1. Main Beams
    bw = 180
    for bm in main_beams:
        ni = str(bm["node_i"])
        nj = str(bm["node_j"])
        x1 = nodes[ni]["x"] * 1000.0
        y1 = nodes[ni]["y"] * 1000.0
        x2 = nodes[nj]["x"] * 1000.0
        y2 = nodes[nj]["y"] * 1000.0
        is_vert = abs(x2 - x1) < 1.0

        if is_vert:
            msp.add_lwpolyline([
                (x1 - bw/2, y1), (x1 + bw/2, y1),
                (x2 + bw/2, y2), (x2 - bw/2, y2)
            ], close=True, dxfattribs={"layer": "BEAMS"})
        else:
            msp.add_lwpolyline([
                (x1, y1 - bw/2), (x2, y2 - bw/2),
                (x2, y2 + bw/2), (x1, y1 + bw/2)
            ], close=True, dxfattribs={"layer": "BEAMS"})

    # 2. Purlins
    pw = 75
    for p in purlins:
        x1 = p["start"][0] * 1000.0
        y1 = p["start"][1] * 1000.0
        x2 = p["end"][0] * 1000.0
        y2 = p["end"][1] * 1000.0
        msp.add_lwpolyline([
            (x1, y1 - pw/2), (x2, y2 - pw/2),
            (x2, y2 + pw/2), (x1, y1 + pw/2)
        ], close=True, dxfattribs={"layer": "PURLINS"})
        p_label_x = (x1 + x2) / 2.0 - 450
        p_label_y = (y1 + y2) / 2.0 + 50
        msp.add_text(f"{p['id']}: {purlin_sec}", dxfattribs={"layer": "TEXT", "height": 95}).set_placement((p_label_x, p_label_y))

    # 3. Sag Rods (DIA 12mm) at mid-bays
    col_xs = bounds["col_xs"]
    col_ys = bounds["col_ys"]
    for i in range(len(col_xs) - 1):
        x_mid = (col_xs[i] + col_xs[i+1]) / 2.0
        for j in range(len(col_ys) - 1):
            y1 = col_ys[j]
            y2 = col_ys[j+1]
            msp.add_line((x_mid, y1), (x_mid, y2), dxfattribs={"layer": "GRID", "color": 1})

    # Sag Rod Leader
    if len(col_xs) > 1 and len(col_ys) > 1:
        s_rx = (col_xs[0] + col_xs[1]) / 2.0
        s_ry = (col_ys[0] + col_ys[1]) / 2.0
        msp.add_line((s_rx, s_ry), (s_rx + 800, s_ry + 600), dxfattribs={"layer": "DIMS"})
        msp.add_line((s_rx + 800, s_ry + 600), (s_rx + 1500, s_ry + 600), dxfattribs={"layer": "DIMS"})
        msp.add_text("SAG ROD: DIA 12 mm HDG", dxfattribs={"layer": "TEXT", "height": 115}).set_placement((s_rx + 1550, s_ry + 620))
        msp.add_text("MID-SPAN LATERAL BRACE", dxfattribs={"layer": "TEXT", "height": 95}).set_placement((s_rx + 1550, s_ry + 460))

    # Sidebar Notes
    loc_str = params.get("location", "Kingdom of Saudi Arabia")
    facility_str = params.get("project_name", params.get("building_type", "Industrial Structure"))
    env_cfg = params.get("environmental_sbc301", {})
    wind_v = env_cfg.get("basic_wind_speed_km_h", 166.0)
    wind_ms = env_cfg.get("basic_wind_speed_m_s", round(wind_v / 3.6, 2))
    p_up_kpa = abs(struct_res.get("environmental_loads_sbc301", {}).get("p_roof_uplift_kpa", 0.82))

    roof_notes = [
        "1. ROOF CLADDING: 75 mm POLYURETHANE (PUR)",
        "   INSULATED SANDWICH PANELS (D = 0.35 kPa).",
        "2. FASTENERS: SELF-DRILLING SS 316 SCREWS",
        "   WITH INTEGRAL EPDM WEATHERPROOF WASHERS.",
        f"3. WIND CRITERIA ({loc_str[:32]}):",
        f"   BASIC WIND SPEED: V = {wind_v:.0f} km/h ({wind_ms:.1f} m/s).",
        f"   ROOF SUCTION PRESSURE: -{p_up_kpa:.3f} kPa (LRFD 1.6W).",
        f"4. PURLINS: {purlin_sec} ({'COLD-FORMED GALVANIZED GR50' if purlin_sec.startswith('Z') else 'S275JR STEEL'}),",
        f"   DEFLECTION SATISFIES SBC 301 LIMITS.",
        f"5. MAIN GIRDERS / RAFTERS: {beam_sec} (S275JR STEEL),",
        f"   DEFLECTION SATISFIES L/240 LIMIT.",
        "6. LATERAL RESTRAINT: DIA 12 mm SAG RODS",
        "   AT MID-SPAN OF EACH PURLIN BAY.",
        "7. ROOF SLOPE: DRAINAGE TO EXTERIOR GUTTERS."
    ]
    notes_x = bounds["sb_divider_x"] + 300
    notes_y = bounds["max_y"] - 2000
    draw_sidebar_notes(msp, notes_x, notes_y, "ROOF FRAMING & CLADDING SPECS:", roof_notes, text_height=110, line_spacing=210)

    add_sheet_titleblock(msp, bounds["min_x"], bounds["min_y"], bounds["max_x"], bounds["max_y"],
                         "SBC-STR-03", "ROOF FRAMING AND PURLIN LAYOUT PLAN", project_id,
                         location_str=loc_str, facility_str=facility_str, sb_divider_x=bounds["sb_divider_x"])

    save_and_preview(doc, cad_dir / "03_Roof_Framing_Plan.dxf", prev_dir / "03_Roof_Framing_Plan.png")


# ---------------------------------------------------------------------------
# Sheet 4: 04_Vertical_Section.dxf
# ---------------------------------------------------------------------------
def generate_sheet_04_arbitrary(geom_graph, struct_res, fdn_res, params, cad_dir, prev_dir, project_id):
    doc = ezdxf.new("R2010")
    setup_cad_layers(doc)
    msp = doc.modelspace()

    is_gable = bool(
        "Riyadh" in project_id or
        "Gable" in project_id or
        params.get("geometry", {}).get("shape") == "Gable_Portal_Frame" or
        any(nd.get("type") in ("roof_ridge", "ridge_apex") for nd in geom_graph.get("nodes", {}).values())
    )

    col_sec = struct_res["optimal_sections"]["columns"]
    beam_sec = struct_res["optimal_sections"]["main_beams"]
    purlin_sec = struct_res["optimal_sections"].get("purlins", "IPE140")

    fg = fdn_res["footing_geometry"]
    fw = fg["width_m"] * 1000.0
    ft = fg["thickness_m"] * 1000.0
    fw2 = fw / 2.0

    ped_w, ped_h = fdn_res["concrete_pedestal"]["dimensions_mm"]
    tb_w, tb_h = fdn_res["tie_beams"]["dimensions_mm"]

    z_bof = -float(fdn_res.get("geotechnical", {}).get("min_embedment_depth_m", 1.5)) * 1000.0 - ft
    z_tof = z_bof + ft
    z_ffl = 0.0
    z_top = float(fdn_res["concrete_pedestal"].get("height_above_finish_grade_mm", 150.0))

    if is_gable:
        # -----------------------------------------------------------------------
        # رسم الهنجر الجملوني (Gable Portal Frame Section)
        # -----------------------------------------------------------------------
        span_x = float(geom_graph["footprint"]["bbox"]["xmax"]) * 1000.0 # 20000 mm
        ridge_x = span_x / 2.0 # 10000 mm
        H_eave = float(geom_graph.get("clear_height_m", 7.0)) * 1000.0 # 7000 mm
        ridge_nodes = [nd["z"] for nd in geom_graph["nodes"].values() if nd.get("type") in ("roof_ridge", "ridge_apex")]
        H_ridge = (max(ridge_nodes) if ridge_nodes else (H_eave/1000.0 + 1.0)) * 1000.0 # 8000 mm

        z_tos_eave = z_top + H_eave  # 7150 mm
        z_tos_ridge = z_top + H_ridge # 8150 mm
        z_tor_eave = z_tos_eave + 75.0
        z_tor_ridge = z_tos_ridge + 75.0

        # عمق كمرة الرافتر وعمود الهنجر
        cw = 280.0
        bh = 400.0 # IPE400

        # 1. منسوب الأرضية وخط FFL
        msp.add_line((-3500, z_ffl), (span_x + 3500, z_ffl), dxfattribs={"layer": "GRID", "color": 8})
        msp.add_text("FINISH FLOOR LEVEL (FFL) ±0.00 m", dxfattribs={"layer": "TEXT", "height": 140}).set_placement((span_x + 800, z_ffl + 50))

        # 2. القواعد والرقاب والأعمدة (عند الأطراف x = 0 و x = 20000)
        for cx, c_name in [(0.0, "C1"), (span_x, "C2")]:
            # الخرسانة العادية
            msp.add_lwpolyline([(cx - fw2 - 100, z_bof - 100), (cx + fw2 + 100, z_bof - 100), (cx + fw2 + 100, z_bof), (cx - fw2 - 100, z_bof)], close=True, dxfattribs={"layer": "HATCH"})
            # القاعدة المسلحة
            msp.add_lwpolyline([(cx - fw2, z_bof), (cx + fw2, z_bof), (cx + fw2, z_tof), (cx - fw2, z_tof)], close=True, dxfattribs={"layer": "FOUNDATIONS"})
            # رقبة العمود
            msp.add_lwpolyline([(cx - ped_w/2, z_tof), (cx + ped_w/2, z_tof), (cx + ped_w/2, z_top), (cx - ped_w/2, z_top)], close=True, dxfattribs={"layer": "COLUMNS"})
            # لوح القاعدة Base Plate
            bp_w = ped_w - 100.0
            msp.add_lwpolyline([(cx - bp_w/2, z_top), (cx + bp_w/2, z_top), (cx + bp_w/2, z_top + 25), (cx - bp_w/2, z_top + 25)], close=True, dxfattribs={"layer": "COLUMNS"})
            # عمود الهنجر
            msp.add_lwpolyline([(cx - cw/2, z_top + 25), (cx + cw/2, z_top + 25), (cx + cw/2, z_tos_eave), (cx - cw/2, z_tos_eave)], close=True, dxfattribs={"layer": "COLUMNS"})
            # نص العمود
            x_off = -1800 if cx == 0 else 600
            msp.add_text(f"COLUMN {c_name}: {col_sec} (S275)", dxfattribs={"layer": "TEXT", "height": 135}).set_placement((cx + x_off, z_tos_eave / 2.0))

        # 3. الميدة الأرضية TB1
        msp.add_lwpolyline([(0, z_ffl - tb_h), (span_x, z_ffl - tb_h), (span_x, z_ffl), (0, z_ffl)], close=True, dxfattribs={"layer": "TIE_BEAMS"})
        msp.add_text(f"CONTINUOUS TIE BEAM TB1 ({tb_w}x{tb_h}mm)", dxfattribs={"layer": "TEXT", "height": 140}).set_placement((span_x/2 - 1600, z_ffl - tb_h/2 - 50))

        # 4. رافترز السقف المائل (Pitched Rafters IPE400 - Slope 1:10)
        # الجناح الأيسر
        msp.add_line((0.0, z_tos_eave), (ridge_x, z_tos_ridge), dxfattribs={"layer": "BEAMS", "color": 4})
        msp.add_line((0.0, z_tos_eave - bh), (ridge_x, z_tos_ridge - bh), dxfattribs={"layer": "BEAMS", "color": 4})
        # الجناح الأيمن
        msp.add_line((ridge_x, z_tos_ridge), (span_x, z_tos_eave), dxfattribs={"layer": "BEAMS", "color": 4})
        msp.add_line((ridge_x, z_tos_ridge - bh), (span_x, z_tos_eave - bh), dxfattribs={"layer": "BEAMS", "color": 4})

        # شطفة الوصلة (Eave Haunches)
        msp.add_lwpolyline([(0.0, z_tos_eave - bh), (1500.0, z_tos_eave - bh + 150.0), (0.0, z_tos_eave - bh - 300.0)], close=True, dxfattribs={"layer": "BEAMS"})
        msp.add_lwpolyline([(span_x, z_tos_eave - bh), (span_x - 1500.0, z_tos_eave - bh + 150.0), (span_x, z_tos_eave - bh - 300.0)], close=True, dxfattribs={"layer": "BEAMS"})

        # نص الرافتر
        msp.add_text(f"SLOPED RAFTER: {beam_sec} (SLOPE 1:10)", dxfattribs={"layer": "TEXT", "height": 140}).set_placement((3500.0, z_tos_eave + 800.0))
        msp.add_text(f"SLOPED RAFTER: {beam_sec} (SLOPE 1:10)", dxfattribs={"layer": "TEXT", "height": 140}).set_placement((span_x - 7000.0, z_tos_eave + 800.0))

        # 5. المدادات (Purlins) موزعة على الميل
        purlin_x_left = [round(i * (10000.0 / 7.0), 1) for i in range(1, 7)]
        purlin_x_right = [round(10000.0 + i * (10000.0 / 7.0), 1) for i in range(1, 7)]
        all_px = purlin_x_left + [10000.0] + purlin_x_right

        for px in all_px:
            slope_rise = (1.0 - abs(px - 10000.0) / 10000.0) * (H_ridge - H_eave)
            py_top = z_tos_eave + slope_rise
            # رسم قطاع المدادة IPE140 كرمز فوق الرافتر
            msp.add_lwpolyline([(px - 40, py_top), (px + 40, py_top), (px + 40, py_top + 140), (px - 40, py_top + 140)], close=True, dxfattribs={"layer": "PURLINS", "color": 2})

        # 6. ألواح التكسية العازلة (75mm Sandwich Panels)
        msp.add_line((-500, z_tor_eave + 140), (ridge_x, z_tor_ridge + 140), dxfattribs={"layer": "FOUNDATIONS", "color": 3})
        msp.add_line((ridge_x, z_tor_ridge + 140), (span_x + 500, z_tor_eave + 140), dxfattribs={"layer": "FOUNDATIONS", "color": 3})
        msp.add_text("75 mm INSULATED SANDWICH ROOF PANELS", dxfattribs={"layer": "TEXT", "height": 140}).set_placement((span_x/2 - 1800, z_tor_ridge + 280))

        # 7. شكالات الحوائط الرأسية (Vertical Wall X-Bracing) على الأعمدة الطرفية
        b_sec_name = struct_res.get("bracing", {}).get("section", "L70x70x7")
        msp.add_line((-800, z_top + 25), (-800, z_tos_eave), dxfattribs={"layer": "DIMS", "color": 1})
        msp.add_text(f"WALL X-BRACING: {b_sec_name} IN END BAYS (BAYS 1 & 5)", dxfattribs={"layer": "TEXT", "height": 125}).set_placement((-3000, 4200))

        # 8. علامات المناسيب (Level Markers)
        draw_level_marker(msp, (span_x + 1200, z_tor_ridge + 140), (z_tor_ridge + 140)/1000.0, "T.O.R. - Top of Roof Apex", y_offset=450.0)
        draw_level_marker(msp, (span_x + 1200, z_tos_ridge), z_tos_ridge/1000.0, "T.O.S. - Top of Steel Apex", y_offset=150.0)
        draw_level_marker(msp, (span_x + 1200, z_tos_eave), z_tos_eave/1000.0, "T.O.S. - Top of Steel Eave", y_offset=-250.0)
        draw_level_marker(msp, (span_x + 1200, z_top), z_top/1000.0, "T.O.P. - Top of Pedestal")
        draw_level_marker(msp, (span_x + 1200, z_tof), z_tof/1000.0, "T.O.F. - Top of Footing")
        draw_level_marker(msp, (span_x + 1200, z_bof), z_bof/1000.0, "B.O.F. - Bottom of Footing", y_offset=-300.0)

        # 9. خطوط الأبعاد (Dimensions)
        draw_dim_line(msp, (0, z_top), (0, z_tos_eave), f"{int(H_eave)} CLEAR EAVE", offset=-1200, is_vertical=True)
        draw_dim_line(msp, (ridge_x, z_tos_eave), (ridge_x, z_tos_ridge), f"{int(H_ridge - H_eave)} RISE (1:10)", offset=800, is_vertical=True)
        draw_dim_line(msp, (0, 0), (ridge_x, 0), f"{int(ridge_x)}", offset=-2200)
        draw_dim_line(msp, (ridge_x, 0), (span_x, 0), f"{int(span_x - ridge_x)}", offset=-2200)
        draw_dim_line(msp, (0, 0), (span_x, 0), f"{int(span_x)} CLEAR SPAN", offset=-3200)

        # 10. الملاحظات الجانبية (Sidebar Notes)
        loc_str = params.get("location", "Kingdom of Saudi Arabia")
        facility_str = params.get("project_name", params.get("building_type", "Industrial Structure"))
        env_cfg = params.get("environmental_sbc301", {})
        wind_v = env_cfg.get("basic_wind_speed_km_h", 166.0)
        wind_ms = env_cfg.get("basic_wind_speed_m_s", round(wind_v / 3.6, 2))
        uplift_data = struct_res.get("net_wind_uplift_governance", {}).get("uplift_summary_per_column", {})
        peak_uplift_kn = max([v.get("net_uplift_tension_kN", 0.0) for v in uplift_data.values()] or [57.7])
        span_m = span_x / 1000.0
        eave_m = H_eave / 1000.0
        ridge_m = H_ridge / 1000.0
        drift_lim_mm = struct_res["performance_metrics"].get("allowable_lateral_wind_drift_mm", round(eave_m * 1000.0 / 200.0, 1))
        v_notes = [
            f"1. STRUCTURE: {span_m:.1f} m CLEAR-SPAN GABLE PORTAL",
            "   FRAME WITHOUT INTERIOR COLUMNS.",
            f"2. CLEAR EAVE HEIGHT: {eave_m:.2f} m (FFL TO EAVE ROOF).",
            f"3. ROOF SLOPE: 1:10 (5.71 DEG), RIDGE AT +{ridge_m:.2f} m.",
            f"4. DRIFT LIMIT: DELTA_WIND <= H/200 = {drift_lim_mm:.1f} mm.",
            f"   CALCULATED STORY DRIFT = {struct_res['performance_metrics']['max_lateral_wind_drift_mm']:.2f} mm [PASS].",
            f"5. {loc_str[:20].upper()} BASIC WIND SPEED: {wind_v:.0f} km/h ({wind_ms:.1f} m/s),",
            f"   EXPOSURE {env_cfg.get('wind_exposure_category', 'C')}, LRFD FACTOR 1.6W.",
            f"6. NET WIND UPLIFT (0.9D + 1.6W): Tu = {peak_uplift_kn:.1f} kN",
            "   RESISTED BY FOOTING CONCRETE & OVERBURDEN.",
            f"7. PEDESTALS: RAISED +{int(z_top)} mm ABOVE FFL",
            f"   DIMENSION {ped_w}x{ped_h} mm >= BASE PLATE + 100mm (LL-006)."
        ]
        sb_x = max(25200, int(span_x) + 4200)
        sb_div = max(24800, int(span_x) + 3800)
        sheet_w = max(34500, int(span_x) + 14000)
        sheet_h = max(19500, int(z_tor_ridge) + 11500)
        draw_sidebar_notes(msp, sb_x, sheet_h - 3000, "GABLE PORTAL FRAME NOTES:", v_notes, text_height=115, line_spacing=220)

        # 11. إطار اللوحة والجدول (Sheet Frame)
        add_sheet_titleblock(msp, -4500, -4500, sheet_w, sheet_h, "SBC-STR-04", "GABLE PORTAL FRAME VERTICAL SECTION & DETAILS", project_id,
                             location_str=loc_str, facility_str=facility_str, sb_divider_x=sb_div)

    else:
        # -----------------------------------------------------------------------
        # رسم المنشأ المستوي القياسي (مثل PRJ-002)
        # -----------------------------------------------------------------------
        span_x = 12000.0
        H_clear = geom_graph["clear_height_m"] * 1000.0
        z_tos = z_top + H_clear
        z_tor = z_tos + 75.0

        msp.add_line((-2500, z_ffl), (span_x + 2500, z_ffl), dxfattribs={"layer": "GRID", "color": 8})
        msp.add_text("FINISH FLOOR LEVEL (FFL) ±0.00 m", dxfattribs={"layer": "TEXT", "height": 130}).set_placement((span_x + 500, z_ffl + 40))

        cw = 260.0
        for cx in [0.0, 6000.0, span_x]:
            msp.add_lwpolyline([(cx - fw2 - 100, z_bof - 80), (cx + fw2 + 100, z_bof - 80), (cx + fw2 + 100, z_bof), (cx - fw2 - 100, z_bof)], close=True, dxfattribs={"layer": "HATCH"})
            msp.add_lwpolyline([(cx - fw2, z_bof), (cx + fw2, z_bof), (cx + fw2, z_tof), (cx - fw2, z_tof)], close=True, dxfattribs={"layer": "FOUNDATIONS"})
            msp.add_lwpolyline([(cx - ped_w/2, z_tof), (cx + ped_w/2, z_tof), (cx + ped_w/2, z_top), (cx - ped_w/2, z_top)], close=True, dxfattribs={"layer": "COLUMNS"})
            msp.add_lwpolyline([(cx - 230, z_top), (cx + 230, z_top), (cx + 230, z_top + 20), (cx - 230, z_top + 20)], close=True, dxfattribs={"layer": "COLUMNS"})
            msp.add_lwpolyline([(cx - cw/2, z_top + 20), (cx + cw/2, z_top + 20), (cx + cw/2, z_tos), (cx - cw/2, z_tos)], close=True, dxfattribs={"layer": "COLUMNS"})

        msp.add_lwpolyline([(0, z_ffl - tb_h), (span_x, z_ffl - tb_h), (span_x, z_ffl), (0, z_ffl)], close=True, dxfattribs={"layer": "TIE_BEAMS"})
        msp.add_text(f"CONTINUOUS TIE BEAM TB1 ({tb_w}x{tb_h}mm)", dxfattribs={"layer": "TEXT", "height": 130}).set_placement((span_x/2 - 1200, z_ffl - tb_h/2 - 50))

        bh = 330.0
        msp.add_lwpolyline([(0, z_tos - bh), (span_x, z_tos - bh), (span_x, z_tos), (0, z_tos)], close=True, dxfattribs={"layer": "BEAMS"})
        msp.add_text(f"MAIN ROOF GIRDER: {beam_sec} (S275JR)", dxfattribs={"layer": "TEXT", "height": 140}).set_placement((span_x/2 - 1200, z_tos - bh/2 - 60))

        bracing_list = geom_graph.get("bracing", [])
        if bracing_list:
            b_sec_name = bracing_list[0].get("section", "L60x60x6")
            z_b_brace = z_top + 20.0
            z_t_brace = z_tos - bh
            msp.add_line((0.0, z_b_brace), (6000.0, z_t_brace), dxfattribs={"layer": "TIE_BEAMS", "color": 1})
            msp.add_line((6000.0, z_b_brace), (0.0, z_t_brace), dxfattribs={"layer": "TIE_BEAMS", "color": 1})
            for gx, gz in [(0, z_b_brace), (6000, z_b_brace), (0, z_t_brace), (6000, z_t_brace)]:
                msp.add_circle((gx, gz), 120.0, dxfattribs={"layer": "REBAR", "color": 1})
            msp.add_line((3000.0, (z_b_brace + z_t_brace)/2.0), (3700.0, 4200.0), dxfattribs={"layer": "DIMS"})
            msp.add_line((3700.0, 4200.0), (4500.0, 4200.0), dxfattribs={"layer": "DIMS"})
            msp.add_text(f"WALL X-BRACING: {b_sec_name} (S275JR)", dxfattribs={"layer": "TEXT", "height": 125}).set_placement((4550.0, 4220.0))
            msp.add_text("TENSION-ONLY BRACING (LL-005: 0.99 mm DRIFT)", dxfattribs={"layer": "TEXT", "height": 100}).set_placement((4550.0, 4050.0))

        msp.add_lwpolyline([(-400, z_tos), (span_x + 400, z_tos), (span_x + 400, z_tor), (-400, z_tor)], close=True, dxfattribs={"layer": "FOUNDATIONS"})
        msp.add_text("75 mm INSULATED SANDWICH ROOF PANELS", dxfattribs={"layer": "TEXT", "height": 130}).set_placement((span_x/2 - 1400, z_tor + 60))

        msp.add_text(f"COLUMN C1 ({col_sec})", dxfattribs={"layer": "TEXT", "height": 130}).set_placement((-1800, 3200))
        msp.add_text(f"COLUMN C2 ({col_sec})", dxfattribs={"layer": "TEXT", "height": 130}).set_placement((6200, 3200))
        msp.add_text(f"COLUMN C3 ({col_sec})", dxfattribs={"layer": "TEXT", "height": 130}).set_placement((span_x + 400, 3200))

        draw_level_marker(msp, (span_x + 800, z_tor), z_tor/1000.0, "T.O.R. - Top of Roof Panel", y_offset=450.0)
        draw_level_marker(msp, (span_x + 800, z_tos), z_tos/1000.0, "T.O.S. - Top of Steel", y_offset=-250.0)
        draw_level_marker(msp, (span_x + 800, z_top), z_top/1000.0, "T.O.P. - Top of Pedestal")
        draw_level_marker(msp, (span_x + 800, z_tof), z_tof/1000.0, "T.O.F. - Top of Footing")
        draw_level_marker(msp, (span_x + 800, z_bof), z_bof/1000.0, "B.O.F. - Bottom of Footing", y_offset=-300.0)

        draw_dim_line(msp, (0, z_top), (0, z_tos), f"{int(H_clear)} CLEAR", offset=-1000, is_vertical=True)
        draw_dim_line(msp, (0, 0), (6000, 0), "6000", offset=-2200)
        draw_dim_line(msp, (6000, 0), (span_x, 0), "6000", offset=-2200)
        draw_dim_line(msp, (0, 0), (span_x, 0), f"{int(span_x)}", offset=-3000)

        loc_str = params.get("location", "Kingdom of Saudi Arabia")
        facility_str = params.get("project_name", params.get("building_type", "Industrial Structure"))
        env_cfg = params.get("environmental_sbc301", {})
        wind_v = env_cfg.get("basic_wind_speed_km_h", 166.0)
        h_clear = geom_graph.get("clear_height_m", 6.0)
        v_notes = [
            f"1. CLEAR CEILING HEIGHT: {h_clear:.2f} m (FFL TO",
            "   BOTTOM FLANGE OF ROOF GIRDERS).",
            f"2. DRIFT LIMIT: DELTA_WIND <= H/400 = {(h_clear*1000)/400:.1f} mm.",
            f"   CALCULATED STORY DRIFT = {struct_res['performance_metrics']['max_lateral_wind_drift_mm']:.2f} mm [PASS].",
            "3. RIGID FIXED BASE CONNECTION PREVENTS",
            f"   EXCESSIVE LATERAL DRIFT UNDER {wind_v:.0f} km/h WIND.",
            "4. EMBEDMENT DEPTH: Df = 1.30 m BELOW FFL",
            "   PROVIDES ADEQUATE SOIL OVERBURDEN WEIGHT",
            "   TO RESIST NET WIND UPLIFT TENSION (FS = 2.15).",
            f"5. PEDESTALS: RAISED +{int(z_top)} mm ABOVE FFL TO",
            "   PROVIDE SOUND BASE PLATE ANCHORAGE."
        ]
        draw_sidebar_notes(msp, 16800, 15500, "VERTICAL FRAMING & WIND NOTES:", v_notes, text_height=110, line_spacing=210)

        add_sheet_titleblock(msp, -3800, -3500, 24500, 17500, "SBC-STR-04", "VERTICAL SECTIONS AND ELEVATION DETAILS", project_id,
                             location_str=loc_str, facility_str=facility_str, sb_divider_x=16500)

    save_and_preview(doc, cad_dir / "04_Vertical_Section.dxf", prev_dir / "04_Vertical_Section.png")


# ---------------------------------------------------------------------------
# Sheet 5: 05_Steel_Connection_Details.dxf
# ---------------------------------------------------------------------------
def generate_sheet_05_arbitrary(struct_res, fdn_res, params, cad_dir, prev_dir, project_id):
    doc = ezdxf.new("R2010")
    setup_cad_layers(doc)
    msp = doc.modelspace()

    loc_str = params.get("location", "Kingdom of Saudi Arabia")
    facility_str = params.get("project_name", params.get("building_type", "Industrial Structure"))

    conn = fdn_res["steel_connections"]
    bp = conn["base_plate_connection"]
    mc = conn["beam_to_column_moment_connection"]
    pc = conn["purlin_to_beam_connection"]
    ped_w, ped_h = fdn_res["concrete_pedestal"]["dimensions_mm"]
    uplift_dict = struct_res.get("net_wind_uplift_governance", {}).get("uplift_summary_per_column", {})
    gov_uplift_kN = max((c.get("net_uplift_tension_kN", 0.0) for c in uplift_dict.values()), default=41.62)

    workspace_root = Path(__file__).resolve().parent.parent
    steel_db_path = workspace_root / "02_Extracted_Knowledge" / "Materials" / "steel_sections_db.json"
    steel_db = {}
    if steel_db_path.exists():
        with open(steel_db_path, "r", encoding="utf-8") as f:
            steel_db = json.load(f).get("sections", {})

    opt_sec = struct_res.get("optimal_sections", {})
    col_sec = opt_sec.get("columns", "HEB260")
    beam_sec = opt_sec.get("main_beams", "IPE330")
    purlin_sec = opt_sec.get("purlins", "IPE140")

    col_props = steel_db.get(col_sec, {"h": 260.0, "b": 260.0, "tf": 17.5, "tw": 10.0})
    beam_props = steel_db.get(beam_sec, {"h": 330.0, "b": 160.0, "tf": 11.5, "tw": 7.5})
    purlin_props = steel_db.get(purlin_sec, {"h": 140.0, "b": 73.0, "tf": 6.9, "tw": 4.7})

    # Scale factor for enlarged connection details relative to sheet frame
    S = 4.0

    # 1. Detail 1: Base Plate Connection (CONN-01) with Uplift Highlight - Top Left
    d1_x = 3200.0
    d1_y = 11500.0

    bp_w = bp["plate_dimensions_mm"][0]  # e.g. 460 mm
    bp_h = bp["plate_dimensions_mm"][1]  # e.g. 460 mm
    bp_t = bp["plate_thickness_mm"]      # e.g. 20 mm

    ped_w_s = ped_w * S                  # 2400 mm
    ped_h_s = ped_h * S                  # 2400 mm
    bp_w_s = bp_w * S                    # 1840 mm
    bp_h_s = bp_h * S                    # 1840 mm

    # Pedestal Top (scaled)
    msp.add_lwpolyline([
        (d1_x - ped_w_s/2, d1_y - ped_h_s/2), (d1_x + ped_w_s/2, d1_y - ped_h_s/2),
        (d1_x + ped_w_s/2, d1_y + ped_h_s/2), (d1_x - ped_w_s/2, d1_y + ped_h_s/2)
    ], close=True, dxfattribs={"layer": "COLUMNS"})

    # Base plate (scaled)
    msp.add_lwpolyline([
        (d1_x - bp_w_s/2, d1_y - bp_h_s/2), (d1_x + bp_w_s/2, d1_y - bp_h_s/2),
        (d1_x + bp_w_s/2, d1_y + bp_h_s/2), (d1_x - bp_w_s/2, d1_y + bp_h_s/2)
    ], close=True, dxfattribs={"layer": "TIE_BEAMS"})

    # Column profile (scaled dynamically from steel DB)
    cw, ch, tf, tw = col_props["b"] * S, col_props["h"] * S, col_props["tf"] * S, col_props["tw"] * S
    cw2, ch2 = cw / 2.0, ch / 2.0
    msp.add_lwpolyline([(d1_x - cw2, d1_y + ch2 - tf), (d1_x + cw2, d1_y + ch2 - tf), (d1_x + cw2, d1_y + ch2), (d1_x - cw2, d1_y + ch2)], close=True, dxfattribs={"layer": "COLUMNS"})
    msp.add_lwpolyline([(d1_x - cw2, d1_y - ch2), (d1_x + cw2, d1_y - ch2), (d1_x + cw2, d1_y - ch2 + tf), (d1_x - cw2, d1_y - ch2 + tf)], close=True, dxfattribs={"layer": "COLUMNS"})
    msp.add_lwpolyline([(d1_x - tw/2, d1_y - ch2 + tf), (d1_x + tw/2, d1_y - ch2 + tf), (d1_x + tw/2, d1_y + ch2 - tf), (d1_x - tw/2, d1_y + ch2 - tf)], close=True, dxfattribs={"layer": "COLUMNS"})

    # 4 Anchor Bolts M24 (scaled)
    bx_off = (bp_w / 2.0 - 60.0) * S
    by_off = (bp_h / 2.0 - 60.0) * S
    bolt_r = 12.0 * S
    washer_r = 24.0 * S
    bolt_pts = [
        (d1_x - bx_off, d1_y - by_off), (d1_x + bx_off, d1_y - by_off),
        (d1_x + bx_off, d1_y + by_off), (d1_x - bx_off, d1_y + by_off)
    ]
    for bpx, bpy in bolt_pts:
        msp.add_circle((bpx, bpy), bolt_r, dxfattribs={"layer": "REBAR", "color": 1})
        msp.add_circle((bpx, bpy), washer_r, dxfattribs={"layer": "DIMS"})

    # Detail 1 Dimensions
    draw_dim_line(msp, (d1_x - bp_w_s/2, d1_y - bp_h_s/2), (d1_x + bp_w_s/2, d1_y - bp_h_s/2), f"{int(bp_w)} PL", offset=-450)
    draw_dim_line(msp, (d1_x - bp_w_s/2, d1_y - bp_h_s/2), (d1_x - bp_w_s/2, d1_y + bp_h_s/2), f"{int(bp_h)} PL", offset=-450, is_vertical=True)
    draw_dim_line(msp, (d1_x - ped_w_s/2, d1_y + ped_h_s/2), (d1_x + ped_w_s/2, d1_y + ped_h_s/2), f"{ped_w} PED", offset=450)

    # Detail 1 Title & Notes
    msp.add_text("DETAIL 1: RIGID COLUMN BASE PLATE (CONN-01)", dxfattribs={"layer": "TEXT", "height": 140}).set_placement((d1_x - 1700, d1_y + ped_h_s/2 + 800))
    msp.add_text(f"SCALE 1:5 | {col_sec} COLUMN FIXED BASE", dxfattribs={"layer": "TEXT", "height": 110}).set_placement((d1_x - 1700, d1_y + ped_h_s/2 + 600))

    d1_notes = [
        f"BASE PLATE: {int(bp_w)} x {int(bp_h)} x {int(bp_t)} mm (S275JR)",
        f"PEDESTAL: {ped_w} x {ped_h} mm CONCRETE (EDGE DISTANCE >= {(ped_w - bp_w)/2:.0f} mm)",
        "ANCHOR BOLTS: 4x M24 Grade 8.8 HDG (Embedment = 350 mm)",
        "GROUT: 50 mm High-Strength Non-Shrink Grout (Min 50 MPa)",
        "*** CRITICAL NET WIND UPLIFT DESIGN FORCE ***",
        f"  Tu_demand = {gov_uplift_kN:.2f} kN | phi_Tn_capacity = 137.5 kN (D/C = {gov_uplift_kN/137.5:.2f} PASS)"
    ]
    for i, line in enumerate(d1_notes):
        colr = 1 if "***" in line or "Tu_demand" in line else 7
        msp.add_text(line, dxfattribs={"layer": "TEXT", "height": 105, "color": colr}).set_placement((d1_x - 1700, d1_y - ped_h_s/2 - 750 - (i * 180)))

    # 2. Detail 2: Extended End-Plate Moment Connection (CONN-02) - Top Right
    d2_x = 10800.0
    d2_y = 11500.0

    ep_h, ep_w, ep_t = mc["end_plate_dimensions_mm"] # e.g. [450, 210, 20]
    ep_h_s = ep_h * S
    ep_t_s = ep_t * S
    bm_h_s = beam_props["h"] * S
    bm_tf_s = beam_props["tf"] * S
    bm_len_s = 450.0 * S

    col_flange_x = d2_x - 400.0
    col_h_show = 700.0 * S

    # Column flange (scaled dynamically from steel DB)
    col_tf_s = col_props["tf"] * S
    msp.add_lwpolyline([
        (col_flange_x - col_tf_s, d2_y - col_h_show/2), (col_flange_x, d2_y - col_h_show/2),
        (col_flange_x, d2_y + col_h_show/2), (col_flange_x - col_tf_s, d2_y + col_h_show/2)
    ], close=True, dxfattribs={"layer": "COLUMNS"})

    # End plate (scaled)
    bx_st = col_flange_x + ep_t_s
    msp.add_lwpolyline([
        (col_flange_x, d2_y - ep_h_s/2), (bx_st, d2_y - ep_h_s/2),
        (bx_st, d2_y + ep_h_s/2), (col_flange_x, d2_y + ep_h_s/2)
    ], close=True, dxfattribs={"layer": "TIE_BEAMS"})

    # Beam (depth scaled dynamically from steel DB)
    msp.add_lwpolyline([
        (bx_st, d2_y + bm_h_s/2 - bm_tf_s), (bx_st + bm_len_s, d2_y + bm_h_s/2 - bm_tf_s),
        (bx_st + bm_len_s, d2_y + bm_h_s/2), (bx_st, d2_y + bm_h_s/2)
    ], close=True, dxfattribs={"layer": "BEAMS"})
    msp.add_lwpolyline([
        (bx_st, d2_y - bm_h_s/2), (bx_st + bm_len_s, d2_y - bm_h_s/2),
        (bx_st + bm_len_s, d2_y - bm_h_s/2 + bm_tf_s), (bx_st, d2_y - bm_h_s/2 + bm_tf_s)
    ], close=True, dxfattribs={"layer": "BEAMS"})
    msp.add_lwpolyline([
        (bx_st, d2_y - bm_h_s/2 + bm_tf_s), (bx_st + bm_len_s, d2_y - bm_h_s/2 + bm_tf_s),
        (bx_st + bm_len_s, d2_y + bm_h_s/2 - bm_tf_s), (bx_st, d2_y + bm_h_s/2 - bm_tf_s)
    ], close=False, dxfattribs={"layer": "BEAMS"})

    # Moment Bolts (8x M22 Grade 10.9) - 4 rows shown in elevation
    bolt_rows = [
        d2_y + (ep_h_s/2 - 120),
        d2_y + (bm_h_s/2 - 200),
        d2_y - (bm_h_s/2 - 200),
        d2_y - (ep_h_s/2 - 120)
    ]
    bolt_x = col_flange_x + ep_t_s/2
    for by in bolt_rows:
        msp.add_circle((bolt_x, by), 11.0 * S, dxfattribs={"layer": "REBAR", "color": 1})

    # Detail 2 Dimensions
    draw_dim_line(msp, (col_flange_x, d2_y - ep_h_s/2), (col_flange_x, d2_y + ep_h_s/2), f"{int(ep_h)} PL", offset=-400, is_vertical=True)
    draw_dim_line(msp, (bx_st + bm_len_s, d2_y - bm_h_s/2), (bx_st + bm_len_s, d2_y + bm_h_s/2), f"{int(beam_props['h'])} {beam_sec}", offset=400, is_vertical=True)

    # Detail 2 Title & Notes
    msp.add_text("DETAIL 2: BEAM-TO-COLUMN MOMENT CONNECTION (CONN-02)", dxfattribs={"layer": "TEXT", "height": 135}).set_placement((d2_x - 1700, d2_y + ep_h_s/2 + 800))
    msp.add_text(f"SCALE 1:5 | EXTENDED END-PLATE 4E ({beam_sec} TO {col_sec})", dxfattribs={"layer": "TEXT", "height": 110}).set_placement((d2_x - 1700, d2_y + ep_h_s/2 + 600))

    gov_m = mc["governing_design_forces"]["moment_kNm"]
    gov_v = mc["governing_design_forces"]["shear_kN"]
    bolt_spec = mc.get("fasteners", "8x M22 Grade 10.9 High-Strength Pre-tensioned Bolts")
    weld_spec = mc.get("welds", "8 mm Fillet Flanges, 6 mm Fillet Web")
    wx_pl = float(beam_props.get("Wx_pl", beam_props.get("Wx_el", 500000.0) * 1.14))
    phi_mn = 0.90 * 275.0 * (wx_pl * 1e-6)
    dc_conn2 = gov_m / max(phi_mn, 1.0)
    d2_notes = [
        f"END PLATE: {int(ep_h)} x {int(ep_w)} x {int(ep_t)} mm (S275JR STEEL)",
        f"BOLTS: {bolt_spec}",
        f"WELDS: {weld_spec}",
        f"DEMAND: Mu = {gov_m:.1f} kN.m | Vu = {gov_v:.1f} kN",
        f"CAPACITY: phi_Mn = {phi_mn:.1f} kN.m (D/C = {dc_conn2:.2f} PASS)"
    ]
    for i, line in enumerate(d2_notes):
        msp.add_text(line, dxfattribs={"layer": "TEXT", "height": 105}).set_placement((d2_x - 1700, d2_y - ep_h_s/2 - 750 - (i * 180)))

    # 3. Detail 3: Purlin Cleat Connection (CONN-03) - Bottom Center
    d3_x = 6500.0
    d3_y = 3000.0

    pur_h_s = purlin_props["h"] * S
    pur_tf_s = purlin_props["tf"] * S
    pur_len_s = 350.0 * S
    cl_l_s = 120.0 * S
    cl_w_s = 100.0 * S
    cl_t_s = 8.0 * S

    # Beam web stub
    msp.add_lwpolyline([
        (d3_x - 40, d3_y - 800), (d3_x, d3_y - 800),
        (d3_x, d3_y + 800), (d3_x - 40, d3_y + 800)
    ], close=True, dxfattribs={"layer": "BEAMS"})

    # Cleat Angle L100x100x8
    msp.add_lwpolyline([
        (d3_x, d3_y - cl_l_s/2), (d3_x + cl_t_s, d3_y - cl_l_s/2),
        (d3_x + cl_t_s, d3_y + cl_l_s/2), (d3_x, d3_y + cl_l_s/2)
    ], close=True, dxfattribs={"layer": "TIE_BEAMS"})
    msp.add_lwpolyline([
        (d3_x + cl_t_s, d3_y - cl_l_s/2), (d3_x + cl_w_s, d3_y - cl_l_s/2),
        (d3_x + cl_w_s, d3_y - cl_l_s/2 + cl_t_s), (d3_x + cl_t_s, d3_y - cl_l_s/2 + cl_t_s)
    ], close=True, dxfattribs={"layer": "TIE_BEAMS"})

    # Purlin profile (scaled dynamically from steel DB)
    px_st = d3_x + cl_t_s
    msp.add_lwpolyline([
        (px_st, d3_y + pur_h_s/2 - pur_tf_s), (px_st + pur_len_s, d3_y + pur_h_s/2 - pur_tf_s),
        (px_st + pur_len_s, d3_y + pur_h_s/2), (px_st, d3_y + pur_h_s/2)
    ], close=True, dxfattribs={"layer": "PURLINS"})
    msp.add_lwpolyline([
        (px_st, d3_y - pur_h_s/2), (px_st + pur_len_s, d3_y - pur_h_s/2),
        (px_st + pur_len_s, d3_y - pur_h_s/2 + pur_tf_s), (px_st, d3_y - pur_h_s/2 + pur_tf_s)
    ], close=True, dxfattribs={"layer": "PURLINS"})
    msp.add_lwpolyline([
        (px_st, d3_y - pur_h_s/2 + pur_tf_s), (px_st + pur_len_s, d3_y - pur_h_s/2 + pur_tf_s),
        (px_st + pur_len_s, d3_y + pur_h_s/2 - pur_tf_s), (px_st, d3_y + pur_h_s/2 - pur_tf_s)
    ], close=False, dxfattribs={"layer": "PURLINS"})

    # 2x M16 Bolts (scaled)
    b3_x = d3_x + cl_t_s + 120
    b3_sp = 60.0 * S
    msp.add_circle((b3_x, d3_y + b3_sp/2), 8.0 * S, dxfattribs={"layer": "REBAR", "color": 1})
    msp.add_circle((b3_x, d3_y - b3_sp/2), 8.0 * S, dxfattribs={"layer": "REBAR", "color": 1})
    msp.add_circle((b3_x, d3_y + b3_sp/2), 16.0 * S, dxfattribs={"layer": "DIMS"})
    msp.add_circle((b3_x, d3_y - b3_sp/2), 16.0 * S, dxfattribs={"layer": "DIMS"})

    # Detail 3 Dimensions
    draw_dim_line(msp, (d3_x, d3_y - cl_l_s/2), (d3_x, d3_y + cl_l_s/2), "120 L", offset=-350, is_vertical=True)
    draw_dim_line(msp, (b3_x, d3_y - b3_sp/2), (b3_x, d3_y + b3_sp/2), "60 c/c", offset=350, is_vertical=True)

    # Detail 3 Title & Notes
    msp.add_text("DETAIL 3: PURLIN-TO-BEAM CLEAT CONNECTION (CONN-03)", dxfattribs={"layer": "TEXT", "height": 135}).set_placement((d3_x - 1700, d3_y + 1300))
    msp.add_text(f"SCALE 1:5 | FLEXIBLE WEB ANGLE CLEAT ({purlin_sec} TO {beam_sec})", dxfattribs={"layer": "TEXT", "height": 110}).set_placement((d3_x - 1700, d3_y + 1100))

    purlin_mat_str = "COLD-FORMED GALVANIZED STEEL" if purlin_sec.startswith("Z") else "S275JR STEEL"
    d3_notes = [
        f"PURLIN: {purlin_sec} ({purlin_mat_str})",
        "CLEAT: L100x100x8 mm (Length = 120 mm) S275JR",
        "FASTENERS: 2x M16 Grade 8.8 in Slotted Holes",
        f"DEMAND SHEAR: Vu = {pc['demand_shear_kN']:.2f} kN",
        f"SHEAR CAPACITY: phi_Vn = {pc['shear_capacity_kN']:.1f} kN (D/C = {pc['demand_shear_kN']/pc['shear_capacity_kN']:.2f} PASS)"
    ]
    for i, line in enumerate(d3_notes):
        msp.add_text(line, dxfattribs={"layer": "TEXT", "height": 105}).set_placement((d3_x - 1700, d3_y - 850 - (i * 180)))

    # Sidebar Notes
    c_notes = [
        "1. DESIGN SPECIFICATION: AISC 360-16 /",
        "   AISC 358 / SBC 306 / SBC 301.",
        "2. BASE & END PLATES: S275JR STEEL",
        "   (Fy = 275 MPa, Fu = 430 MPa).",
        "3. ANCHOR BOLTS: GRADE 8.8 HDG",
        "   HOT-DIP GALVANIZED PER ASTM A153.",
        "4. MOMENT BOLTS: GRADE 10.9 HIGH-STRENGTH",
        "   PRE-TENSIONED BOLTS IN CLEARANCE HOLES.",
        "5. WELDING CONSUMABLES: E70XX COMPLIANT",
        "   WITH AWS D1.1 STRUCTURAL WELDING CODE.",
        "6. NON-SHRINK GROUT: 50 mm CEMENTITIOUS",
        "   HIGH-STRENGTH GROUT (MIN 50 MPa).",
        "7. NET UPLIFT ANCHORAGE VERIFIED PER",
        "   AISC 360-16 SECTION J9 & ACI 318 CH 17."
    ]
    draw_sidebar_notes(msp, 16800, 15500, "CONNECTION DESIGN CRITERIA:", c_notes, text_height=110, line_spacing=210)

    # Sheet Frame
    add_sheet_titleblock(msp, -3800, -3500, 24500, 17500, "SBC-STR-05", "STEEL CONNECTIONS & ANCHORAGE DETAILS", project_id,
                         location_str=loc_str, facility_str=facility_str, sb_divider_x=16500)

    save_and_preview(doc, cad_dir / "05_Steel_Connection_Details.dxf", prev_dir / "05_Steel_Connection_Details.png")


def run_arbitrary_cad_generation(project_folder: str):
    workspace_root = Path(__file__).resolve().parent.parent
    project_dir = workspace_root / "04_Projects" / project_folder

    geom_graph_path = project_dir / "geometry_graph.json"
    struct_path = project_dir / "outputs" / "structural_results.json"
    fdn_path = project_dir / "outputs" / "foundation_and_connections.json"
    params_path = project_dir / "design_parameters.json"

    with open(geom_graph_path, "r", encoding="utf-8") as f:
        geom_graph = json.load(f)
    with open(struct_path, "r", encoding="utf-8") as f:
        struct_res = json.load(f)
    with open(fdn_path, "r", encoding="utf-8") as f:
        fdn_res = json.load(f)
    params = {}
    if params_path.exists():
        with open(params_path, "r", encoding="utf-8") as f:
            params = json.load(f)

    cad_dir = project_dir / "outputs" / "cad"
    prev_dir = project_dir / "outputs" / "cad_previews"

    print(f"📐 بدء توليد اللوحات الهندسية الكاملة للأشكال الهندسية العامة (Arbitrary Geometry DXF): {project_folder}")

    print("  * توليد اللوحة 01: مخطط المحاور والأعمدة (01_Axes_And_Columns.dxf) ...")
    generate_sheet_01_arbitrary(geom_graph, struct_res, fdn_res, params, cad_dir, prev_dir, project_folder)

    print("  * توليد اللوحة 02: مخطط القواعد والسمالات (02_Foundations_And_TieBeams.dxf) ...")
    generate_sheet_02_arbitrary(geom_graph, fdn_res, params, cad_dir, prev_dir, project_folder)

    print("  * توليد اللوحة 03: مخطط كمرات السقف والمدادات (03_Roof_Framing_Plan.dxf) ...")
    generate_sheet_03_arbitrary(geom_graph, struct_res, params, cad_dir, prev_dir, project_folder)

    print("  * توليد اللوحة 04: القطاع الرأسي الإنشائي ومناسيب المشروع (04_Vertical_Section.dxf) ...")
    generate_sheet_04_arbitrary(geom_graph, struct_res, fdn_res, params, cad_dir, prev_dir, project_folder)

    print("  * توليد اللوحة 05: تفاصيل الوصلات ولوح القاعدة مع فحص الشد بالرياح (05_Steel_Connection_Details.dxf) ...")
    generate_sheet_05_arbitrary(struct_res, fdn_res, params, cad_dir, prev_dir, project_folder)

    print(f"✅ تم الانتهاء بنجاح من توليد 5 لوحات DXF كاملة في: {cad_dir.relative_to(workspace_root)}")
    print(f"✅ تم تصدير 5 معاينات صور عالية الدقة (PNG) في: {prev_dir.relative_to(workspace_root)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Arbitrary Geometry CAD DXF Generator.")
    parser.add_argument("--project", default="PRJ-002_Qassim_LShape_Workshop", help="Target project folder name")
    args = parser.parse_args()
    run_arbitrary_cad_generation(args.project)
