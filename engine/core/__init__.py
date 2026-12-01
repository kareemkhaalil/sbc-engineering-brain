"""Shared core utilities for SBC Engineering Brain."""

from .paths import (
    WORKSPACE_ROOT,
    ENGINE_DIR,
    PROJECTS_DIR,
    CONFIG_PATH,
    SECTIONS_DB_PATH,
    get_footprint_area_m2,
)
from .materials import load_steel_sections_db, load_ksa_unit_rates
from .boq_utils import calculate_tender_totals

__all__ = [
    "WORKSPACE_ROOT",
    "ENGINE_DIR",
    "PROJECTS_DIR",
    "CONFIG_PATH",
    "SECTIONS_DB_PATH",
    "get_footprint_area_m2",
    "load_steel_sections_db",
    "load_ksa_unit_rates",
    "calculate_tender_totals",
]
