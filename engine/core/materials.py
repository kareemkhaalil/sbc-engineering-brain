"""Loaders for structural steel sections DB and KSA regional unit rates."""

import json
from pathlib import Path
from typing import Any, Dict, Optional

from .paths import CONFIG_PATH, SECTIONS_DB_PATH


def load_steel_sections_db(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load structural steel sections catalog JSON."""
    target = path or SECTIONS_DB_PATH
    with open(target, "r", encoding="utf-8") as f:
        return json.load(f)


def load_ksa_unit_rates(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load KSA unit rates and markup configuration JSON."""
    target = path or CONFIG_PATH
    with open(target, "r", encoding="utf-8") as f:
        return json.load(f)
