#!/usr/bin/env python3
"""
SBC Engineering Brain - Independent Code Layer
ECPCode201_205: Concrete implementation of the Egyptian Building Code:
- ECP 201: Egyptian Code for Calculating Loads and Forces on Buildings
- ECP 205: Egyptian Code of Practice for Steel Construction and Bridges (LRFD Edition)
- ECP 202: Egyptian Code for Soil Mechanics and Foundation Design
"""

import math
from typing import Dict, Any
from .base_code import BaseCode


class ECPCode201_205(BaseCode):
    """
    Egyptian Code implementation (ECP 201/202/205).
    Provides design combinations, wind loads, resistance factors, and serviceability limits
    for structural steel buildings designed in the Arab Republic of Egypt.
    """

    # Basic wind velocities for Egyptian reference zones (ECP 201 Table 7-1)
    REFERENCE_WIND_SPEEDS_M_S = {
        "CAIRO": 33.0,
        "10TH_OF_RAMADAN": 33.0,
        "6TH_OF_OCTOBER": 33.0,
        "ALEXANDRIA": 36.0,
        "PORT_SAID": 36.0,
        "MATROUH": 36.0,
        "RED_SEA": 38.0,
        "HURGHADA": 38.0,
        "SUEZ": 35.0,
        "ISMAILIA": 33.0,
        "ASWAN": 30.0,
        "ASSIUT": 30.0,
    }

    @property
    def code_name(self) -> str:
        return "ECP 201/205 (Egyptian Code for Loads & Steel Construction - LRFD)"

    def get_load_combinations(self) -> Dict[str, Dict[str, float]]:
        """
        ECP 201 Section 2.4 & ECP 205 LRFD load combinations.
        Note: ECP uses wind load factor 1.30 (vs 1.60 in SBC/ASCE).
        """
        return {
            "LRFD_1": {"D": 1.4},
            "LRFD_2": {"D": 1.2, "Lr": 1.6},
            "LRFD_3": {"D": 1.2, "Lr": 0.5, "Wx": 1.3},
            "LRFD_4": {"D": 1.2, "Lr": 0.5, "Wy": 1.3},
            "LRFD_5": {"D": 1.2, "Lr": 0.5, "Ex": 1.2},
            "LRFD_6": {"D": 1.2, "Lr": 0.5, "Ey": 1.2},
            "LRFD_7_UPLIFT_X": {"D": 0.9, "Wx": 1.3},  # Net Uplift Wind X
            "LRFD_8_UPLIFT_Y": {"D": 0.9, "Wy": 1.3},  # Net Uplift Wind Y
            "SERV_TOTAL": {"D": 1.0, "Lr": 1.0},
            "SERV_LIVE": {"Lr": 1.0},
            "SERV_WIND_X": {"Wx": 1.0},
            "SERV_WIND_Y": {"Wy": 1.0},
        }

    def get_wind_pressures(
        self,
        basic_speed_m_s: float,
        exposure: str,
        height_m: float,
        roof_angle_deg: float = 0.0
    ) -> Dict[str, float]:
        """
        Calculates design wind pressure according to ECP 201 Chapter 7:
        q = 0.5 * rho * V^2 * C_e * C_t * C_s (N/m2)
        rho = 1.25 kg/m3 (standard Egyptian air density at sea level).
        """
        h = max(height_m, 3.0)
        v = float(basic_speed_m_s)

        # Height / Exposure Factor C_e (ECP 201 Table 7-2)
        # Class A (Open country/desert/agricultural)
        if h <= 10.0:
            c_e = 1.00
        elif h <= 20.0:
            c_e = 1.15
        elif h <= 30.0:
            c_e = 1.40
        else:
            c_e = 1.60

        c_t = 1.00  # Topographic factor (flat ground)
        rho = 1.25  # kg/m3

        # Basic velocity pressure q (kPa)
        # q (N/m2) = 0.5 * 1.25 * V^2 * C_e * C_t
        q_pa = 0.5 * rho * (v ** 2) * c_e * c_t
        qh_kpa = q_pa / 1000.0

        # External wall pressure coefficients (ECP 201 Section 7.3)
        c_wall_windward = 0.80
        c_wall_leeward = -0.50

        p_wall_windward_kpa = qh_kpa * c_wall_windward
        p_wall_leeward_kpa = qh_kpa * c_wall_leeward
        p_wall_net_kpa = p_wall_windward_kpa - p_wall_leeward_kpa  # Total lateral across building

        # Roof External Pressure Coefficients (ECP 201 Section 7.4)
        theta = max(0.0, float(roof_angle_deg))
        if theta <= 10.0:
            c_roof_windward = -0.80
            c_roof_leeward = -0.40
        elif theta <= 20.0:
            c_roof_windward = -0.50
            c_roof_leeward = -0.40
        else:
            c_roof_windward = 0.20
            c_roof_leeward = -0.40

        # Internal pressure coefficient (Enclosed building)
        c_i_pos = 0.20

        # Net roof uplift
        p_roof_windward_uplift_kpa = qh_kpa * (c_roof_windward - c_i_pos)
        p_roof_leeward_uplift_kpa = qh_kpa * (c_roof_leeward - c_i_pos)
        p_roof_peak_uplift_kpa = min(p_roof_windward_uplift_kpa, p_roof_leeward_uplift_kpa)

        return {
            "qh_kpa": round(qh_kpa, 4),
            "kz": round(c_e, 3),
            "kd": 1.0,  # Included in ECP base formulation
            "p_wall_windward_kpa": round(p_wall_windward_kpa, 4),
            "p_wall_leeward_kpa": round(p_wall_leeward_kpa, 4),
            "p_wall_net_kpa": round(p_wall_net_kpa, 4),
            "p_roof_windward_kpa": round(p_roof_windward_uplift_kpa, 4),
            "p_roof_leeward_kpa": round(p_roof_leeward_uplift_kpa, 4),
            "p_roof_peak_uplift_kpa": round(p_roof_peak_uplift_kpa, 4),
            "roof_angle_deg": round(theta, 2),
        }

    def get_deflection_limits(self) -> Dict[str, float]:
        """
        ECP 205 (Steel Construction) Chapter 10 Serviceability Limits:
        Delta_allow = L / Denominator.
        """
        return {
            "rafter_total": 200.0,   # L / 200
            "rafter_live": 300.0,    # L / 300
            "beam_total": 200.0,     # L / 200
            "beam_live": 300.0,      # L / 300
            "purlin_total": 180.0,   # L / 180 (Flexible steel sheeting / sandwich panel)
            "purlin_live": 240.0,    # L / 240
        }

    def get_drift_limit(self, building_type: str = "industrial") -> float:
        """
        ECP 205 Section 10.2: Allowable lateral story drift:
        - Industrial portal frames without brittle finishes: H / 200 (or H / 150)
        """
        if building_type == "industrial":
            return 200.0  # H / 200
        return 300.0

    def get_steel_resistance_factors(self) -> Dict[str, float]:
        """
        ECP 205 LRFD Strength Reduction Factors (phi).
        Slightly more conservative than AISC/SBC:
        - Flexure phi_b = 0.85
        - Axial compression phi_c = 0.80
        - Shear phi_v = 0.85
        """
        return {
            "phi_b": 0.85,
            "phi_c": 0.80,
            "phi_t_yield": 0.85,
            "phi_t_rupture": 0.70,
            "phi_v": 0.85,
        }

    def get_soil_safety_factors(self) -> Dict[str, float]:
        """
        ECP 202 (Foundations) Allowable Stress Safety Factors.
        """
        return {
            "bearing_capacity_fs": 2.5,
            "overturning_fs": 1.5,
            "sliding_fs": 1.5,
        }
