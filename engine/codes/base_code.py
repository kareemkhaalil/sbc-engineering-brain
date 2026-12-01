#!/usr/bin/env python3
"""
SBC Engineering Brain - Independent Code Layer
BaseCode: Abstract Base Class defining standard engineering contracts across building codes.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any


class BaseCode(ABC):
    """
    Abstract Base Class for structural building codes (SBC, AISC/ASCE, Eurocode, etc.)
    Decouples design requirements from FEA solvers and drawing engines.
    """

    @property
    @abstractmethod
    def code_name(self) -> str:
        """Official name and standard designation of the code."""
        pass

    @abstractmethod
    def get_load_combinations(self) -> Dict[str, Dict[str, float]]:
        """
        Returns factored LRFD/Ultimate and unfactored Service load combinations.
        Format: {"COMBO_NAME": {"CASE_ID": factor, ...}}
        """
        pass

    @abstractmethod
    def get_wind_pressures(
        self,
        basic_speed_m_s: float,
        exposure: str,
        height_m: float,
        roof_angle_deg: float = 0.0
    ) -> Dict[str, float]:
        """
        Calculates design wind pressures for walls, flat roofs, and pitched/gable roofs.
        Returns pressures in kPa (positive = inward/pressure, negative = suction/uplift).
        """
        pass

    @abstractmethod
    def get_deflection_limits(self) -> Dict[str, float]:
        """
        Returns allowable serviceability deflection denominators (e.g. L/240 -> 240.0).
        """
        pass

    @abstractmethod
    def get_drift_limit(self, building_type: str = "industrial") -> float:
        """
        Returns allowable lateral drift denominator (e.g. H/200 -> 200.0).
        """
        pass

    @abstractmethod
    def get_steel_resistance_factors(self) -> Dict[str, float]:
        """
        Returns LRFD strength reduction factors (phi_b, phi_c, phi_v, phi_t).
        """
        pass

    @abstractmethod
    def get_soil_safety_factors(self) -> Dict[str, float]:
        """
        Returns bearing capacity and overturning safety factors.
        """
        pass
