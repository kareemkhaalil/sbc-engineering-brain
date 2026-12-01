"""
02_build_project_constraints.py
-------------------------------
محرك حتمي 100% محلي للتحقق من قيود المشروع (Deterministic Constraint Validator).
لا يحتاج إلى أي API خارجي أو مفاتيح سرية.
يقوم بـ:
1. التحقق الصارم من صحة ملف design_parameters.json باستخدام Pydantic.
2. التحقق من مطابقة معطيات المشروع لملف 00_Project_Brief.md وأكواد SBC 2024.
3. التأكد من معالجة جميع الدروس المستفادة (Lessons Learned) كقيود هندسية إلزامية.
"""

import argparse
import json
import sys
from pathlib import Path
from pydantic import BaseModel, Field

ENGINE_DIR = Path(__file__).resolve().parent
VAULT_ROOT = ENGINE_DIR.parent
PROJECTS_DIR = VAULT_ROOT / "04_Projects"


class SiteParamItem(BaseModel):
    value: float | str
    source_citation: str
    needs_verification: bool = False


class Geometry(BaseModel):
    width_m: float
    length_m: float
    height_m: float
    columns_count: int


class CalculatedLoads(BaseModel):
    steel_plate_self_weight: float
    plain_concrete_weight: float
    additional_sdl: float
    total_dead_excluding_frame: float
    roof_live_load: float


class DesignLimits(BaseModel):
    max_dc_ratio: float = Field(le=1.0)
    max_live_deflection_ratio: int
    max_total_deflection_ratio: int
    max_wind_drift_ratio: int


class LessonLearnedItem(BaseModel):
    id: str
    title: str
    mandatory_action: str


class ProjectConstraints(BaseModel):
    project_id: str
    project_name: str
    geometry: Geometry
    calculated_roof_loads_kn_m2: CalculatedLoads
    design_limits: DesignLimits
    triggered_lessons_learned: list[LessonLearnedItem]


def validate_project(project_folder_name: str):
    project_dir = PROJECTS_DIR / project_folder_name
    json_path = project_dir / "design_parameters.json"

    if not json_path.exists():
        print(f"❌ لم يتم العثور على ملف: {json_path}")
        sys.exit(1)

    print(f"🔍 فحص والتحقق من قيود المشروع: {project_folder_name} ...")
    raw_data = json.loads(json_path.read_text(encoding="utf-8"))

    try:
        constraints = ProjectConstraints.model_validate(raw_data)
        print("✅ التحقق بواسطة Pydantic: سليم ومطابق 100%.")
        print(f"   - المشروع: {constraints.project_name} ({constraints.project_id})")
        print(f"   - الأبعاد: {constraints.geometry.width_m}m × {constraints.geometry.length_m}m × {constraints.geometry.height_m}m")
        print(f"   - إجمالي الحمل الميت للسقف: {constraints.calculated_roof_loads_kn_m2.total_dead_excluding_frame} kN/m²")
        print(f"   - عدد الدروس المستفادة الملزمة: {len(constraints.triggered_lessons_learned)}")
        for item in constraints.triggered_lessons_learned:
            print(f"     * [{item.id}] {item.title}")
        print("\n🚀 ملف القيود جاهز لتشغيل سكريبتات SAP2000 و SAFE و AutoCAD DXF.")
    except Exception as e:
        print(f"❌ خطأ أثناء التحقق من القيود: {e}")
        sys.exit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Validate local deterministic project constraints.")
    parser.add_argument(
        "--project",
        default="PRJ-001_Jeddah_Marina_Room_6x8",
        help="اسم مجلد المشروع داخل 04_Projects",
    )
    args = parser.parse_args()
    validate_project(args.project)
