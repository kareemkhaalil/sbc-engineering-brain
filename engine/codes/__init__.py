#!/usr/bin/env python3
"""
SBC Engineering Brain - Independent Code Layer Package
"""

from typing import Optional
from .base_code import BaseCode
from .sbc_2024 import SBCCode2024
from .ecp_201_205 import ECPCode201_205


_REGISTRY = {
    "SBC_2024": SBCCode2024,
    "SBC": SBCCode2024,
    "SBC_301": SBCCode2024,
    "ECP_201_205": ECPCode201_205,
    "ECP": ECPCode201_205,
    "ECP_201": ECPCode201_205,
    "ECP_205": ECPCode201_205,
}


def get_code_standard(code_name: Optional[str] = "SBC_2024") -> BaseCode:
    """
    Factory function to retrieve the code standard implementation.
    Defaults to SBC_2024 if None or unknown.
    """
    key = (code_name or "SBC_2024").upper().strip()
    cls = _REGISTRY.get(key, SBCCode2024)
    return cls()


__all__ = ["BaseCode", "SBCCode2024", "ECPCode201_205", "get_code_standard"]
