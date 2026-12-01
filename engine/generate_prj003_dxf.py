#!/usr/bin/env python3
"""
Generate input_architectural_plan.dxf for PRJ-003_Riyadh_Gable_Hangar_20x30
Contains standard architectural/structural layers:
- ARCH_SLAB (LWPOLYLINE closed boundary 20m x 30m)
- ARCH_COLS (12 columns at X=0 and X=20)
- ARCH_BEAMS (Transverse rafters X=0->10, 10->20 + Longitudinal eave and ridge ties)
- ARCH_PURLINS (Purlin lines along Y spaced at ~1.43m on roof slopes)
- ARCH_RIDGE (Centerline apex line at X=10m)
"""

import sys
from pathlib import Path
import ezdxf

def generate_prj003_dxf():
    project_dir = Path(__file__).resolve().parent.parent / "04_Projects" / "PRJ-003_Riyadh_Gable_Hangar_20x30"
    project_dir.mkdir(parents=True, exist_ok=True)
    dxf_path = project_dir / "input_architectural_plan.dxf"

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # إنشاء الطبقات
    doc.layers.new("ARCH_SLAB", dxfattribs={"color": 7})       # White/Black
    doc.layers.new("ARCH_COLS", dxfattribs={"color": 1})       # Red
    doc.layers.new("ARCH_BEAMS", dxfattribs={"color": 4})      # Cyan
    doc.layers.new("ARCH_PURLINS", dxfattribs={"color": 2})    # Yellow
    doc.layers.new("ARCH_RIDGE", dxfattribs={"color": 6})      # Magenta

    span_x = 20.0
    length_y = 30.0
    bay_y = 6.0
    y_frames = [0.0, 6.0, 12.0, 18.0, 24.0, 30.0]
    ridge_x = 10.0

    # 1. ARCH_SLAB (محيط السقف الخارجي 20x30 م)
    slab_pts = [(0.0, 0.0), (span_x, 0.0), (span_x, length_y), (0.0, length_y)]
    msp.add_lwpolyline(slab_pts, close=True, dxfattribs={"layer": "ARCH_SLAB"})

    # 2. ARCH_COLS (12 عمود على المحاور الخارجية X=0 و X=20)
    col_coords = []
    # صف الأعمدة الأيسر X=0
    for y in y_frames:
        col_coords.append((0.0, y))
    # صف الأعمدة الأيمن X=20
    for y in y_frames:
        col_coords.append((span_x, y))

    for cx, cy in col_coords:
        msp.add_point((cx, cy), dxfattribs={"layer": "ARCH_COLS"})
        # دائرة رمزية للتوضيح البصري
        msp.add_circle((cx, cy), radius=0.25, dxfattribs={"layer": "ARCH_COLS"})

    # 3. ARCH_BEAMS (الرافترز العرضية والكمرات الطولية)
    # (أ) الرافترز العرضية من الأطراف إلى الذروة (X=0 -> 10 و X=10 -> 20)
    for y in y_frames:
        msp.add_line((0.0, y), (ridge_x, y), dxfattribs={"layer": "ARCH_BEAMS"})
        msp.add_line((ridge_x, y), (span_x, y), dxfattribs={"layer": "ARCH_BEAMS"})

    # (ب) الكمرات الطولية عند الإفريز (Eave Struts)
    for i in range(len(y_frames) - 1):
        y1, y2 = y_frames[i], y_frames[i+1]
        msp.add_line((0.0, y1), (0.0, y2), dxfattribs={"layer": "ARCH_BEAMS"})
        msp.add_line((span_x, y1), (span_x, y2), dxfattribs={"layer": "ARCH_BEAMS"})
        # كمرة طولية عند الذروة (Ridge Tie)
        msp.add_line((ridge_x, y1), (ridge_x, y2), dxfattribs={"layer": "ARCH_BEAMS"})

    # 4. ARCH_RIDGE (خط الذروة)
    msp.add_line((ridge_x, 0.0), (ridge_x, length_y), dxfattribs={"layer": "ARCH_RIDGE"})

    # 5. ARCH_PURLINS (المدادات الثانوية على طول السقف باتجاه Y)
    # تباعد المدادات ~1.43 م على المسقط الأفقي (7 مسافات لكل نصف سقف)
    purlin_x_left = [round(i * (10.0 / 7.0), 3) for i in range(1, 7)]
    purlin_x_right = [round(10.0 + i * (10.0 / 7.0), 3) for i in range(1, 7)]
    all_purlin_x = purlin_x_left + [10.0] + purlin_x_right

    for px in all_purlin_x:
        for i in range(len(y_frames) - 1):
            y1, y2 = y_frames[i], y_frames[i+1]
            msp.add_line((px, y1), (px, y2), dxfattribs={"layer": "ARCH_PURLINS"})

    doc.saveas(str(dxf_path))
    print(f"✅ تم توليد ملف DXF لمشروع PRJ-003 بنجاح: {dxf_path}")
    print(f"   - أبعاد المنشأ: 20.0 م × 30.0 م (مساحة {span_x * length_y} م²)")
    print(f"   - الأعمدة: {len(col_coords)} أعمدة")
    print(f"   - الإطارات الجملونية: {len(y_frames)} إطارات بميل 1:10")
    print(f"   - خطوط المدادات: {len(all_purlin_x)} خطاً على طول المنشأ")

if __name__ == "__main__":
    generate_prj003_dxf()
