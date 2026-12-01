"""Canonical workspace paths and geometry footprint helpers."""

from pathlib import Path
from typing import Any, Dict, Optional

ENGINE_DIR = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = ENGINE_DIR.parent
PROJECTS_DIR = WORKSPACE_ROOT / "04_Projects"
CONFIG_PATH = WORKSPACE_ROOT / "config" / "ksa_unit_rates_sar.json"
SECTIONS_DB_PATH = WORKSPACE_ROOT / "02_Extracted_Knowledge" / "structural_steel_sections_db.json"


def get_footprint_area_m2(
    geom_graph: Optional[Dict[str, Any]] = None,
    params: Optional[Dict[str, Any]] = None,
    struct_res: Optional[Dict[str, Any]] = None,
    default: float = 600.0,
) -> float:
    """Resolve footprint area (m2) consistently across modules 10, 14, and 16."""
    if geom_graph:
        fp = geom_graph.get("footprint")
        if isinstance(fp, dict) and fp.get("footprint_area_m2"):
            return float(fp["footprint_area_m2"])
        if geom_graph.get("footprint_area_m2"):
            return float(geom_graph["footprint_area_m2"])
    if params:
        if params.get("footprint_area_m2"):
            return float(params["footprint_area_m2"])
        geom_p = params.get("geometry", {})
        if isinstance(geom_p, dict):
            w = geom_p.get("width_m") or geom_p.get("span_x_m")
            l = geom_p.get("length_m") or geom_p.get("length_y_m")
            if w and l:
                return float(w) * float(l)
    if struct_res:
        summary = struct_res.get("project_summary", {})
        if isinstance(summary, dict) and summary.get("footprint_area_m2"):
            return float(summary["footprint_area_m2"])
    return float(default)
