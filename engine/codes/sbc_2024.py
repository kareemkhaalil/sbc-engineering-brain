#!/usr/bin/env python3
"""
SBC Engineering Brain - Independent Code Layer
SBCCode2024: Concrete implementation of the Saudi Building Code (SBC 301/303/304/306 - 2024 Edition).
"""

import math
from typing import Dict, Any
from .base_code import BaseCode


class SBCCode2024(BaseCode):
    """
    Saudi Building Code (SBC) 2024 Implementation:
    - SBC 301: Minimum Design Loads (Wind, Seismic, Combinations)
    - SBC 303: Soil & Foundations
    - SBC 304: Concrete Structures
    - SBC 306: Structural Steel
    """

    @property
    def code_name(self) -> str:
        return "SBC 2024 (Saudi Building Code 301/303/304/306)"

    def get_load_combinations(self) -> Dict[str, Dict[str, float]]:
        """
        SBC 301 Chapter 2, Section 2.3.2 (LRFD) & Section 2.4.1 (ASD/Service).
        """
        return {
            "LRFD_1": {"D": 1.4},
            "LRFD_2": {"D": 1.2, "Lr": 1.6},
            "LRFD_3": {"D": 1.2, "Lr": 0.5, "Wx": 1.6},
            "LRFD_4": {"D": 1.2, "Lr": 0.5, "Wy": 1.6},
            "LRFD_5": {"D": 1.2, "Lr": 0.5, "Ex": 1.0},
            "LRFD_6": {"D": 1.2, "Lr": 0.5, "Ey": 1.0},
            "LRFD_7_UPLIFT_X": {"D": 0.9, "Wx": 1.6},  # Net Uplift Wind X
            "LRFD_8_UPLIFT_Y": {"D": 0.9, "Wy": 1.6},  # Net Uplift Wind Y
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
        Calculates design wind velocity pressure and surface pressures according to SBC 301 Chapter 6.
        - Directionality factor Kd = 0.85 (Table 6.4-1)
        - Importance factor I = 1.0 (Table 6.5-1)
        - Topographic factor Kzt = 1.0
        - Internal pressure GCpi = +/- 0.18 (Enclosed)
        - Gust factor G = 0.85
        - Supports Flat and Gable/Pitched roofs (Windward & Leeward slopes).
        """
        exp = exposure.upper().strip()
        h = max(height_m, 4.0)

        # Velocity pressure exposure coefficient Kz (SBC 301 Table 6.4-2)
        if exp == "B":
            # Urban / obstructed
            alpha, zg = 7.0, 365.76
            kz_min = 0.57
        elif exp == "D":
            # Flat coastal / marine (LL-001)
            alpha, zg = 11.5, 213.36
            kz_min = 1.03
        else:
            # Exposure C (Standard open terrain)
            alpha, zg = 9.5, 274.32
            kz_min = 0.85

        if h <= 4.5:
            kz = kz_min
        else:
            kz = 2.01 * ((h / zg) ** (2.0 / alpha))
            kz = max(kz_min, min(kz, 1.80))

        kd = 0.85
        i_factor = 1.0
        kzt = 1.0
        g = 0.85

        # q_h = 0.613 * Kz * Kzt * Kd * V^2 * I (N/m2) -> converted to kPa
        qh_pa = 0.613 * kz * kzt * kd * (basic_speed_m_s ** 2) * i_factor
        qh_kpa = qh_pa / 1000.0

        # Wall External Pressure Coefficients (SBC 301 Figure 6.4-2)
        cp_wall_windward = 0.80
        cp_wall_leeward = -0.50
        cp_wall_side = -0.70

        p_wall_windward_kpa = qh_kpa * g * cp_wall_windward
        p_wall_leeward_kpa = qh_kpa * g * cp_wall_leeward
        p_wall_net_kpa = p_wall_windward_kpa - p_wall_leeward_kpa  # Total lateral wind pressure across building

        # Roof External Pressure Coefficients (SBC 301 Figure 6.4-2 / ASCE 7-05 Fig 6-6)
        # Low-slope & Pitched / Gable Roofs:
        theta = max(0.0, float(roof_angle_deg))
        if theta <= 10.0:
            # Low slope regime (Flat or gentle pitch e.g. 1:10 = 5.71 deg)
            cp_roof_windward = -0.70  # Suction
            cp_roof_leeward = -0.50   # Suction
        elif theta <= 20.0:
            # Moderate pitch
            # Windward can transition, suction governs
            cp_roof_windward = -0.50
            cp_roof_leeward = -0.50
        else:
            # Steep pitch (positive windward possible)
            cp_roof_windward = 0.20
            cp_roof_leeward = -0.50

        # Internal pressure coefficient (Enclosed building)
        gcpi_pos = 0.18
        gcpi_neg = -0.18

        # Uplift on roof slopes (governing suction: external suction + internal positive pressure)
        p_roof_windward_uplift_kpa = qh_kpa * (g * cp_roof_windward - gcpi_pos)
        p_roof_leeward_uplift_kpa = qh_kpa * (g * cp_roof_leeward - gcpi_pos)

        # Peak governing roof uplift (for purlin / anchor check)
        p_roof_peak_uplift_kpa = min(p_roof_windward_uplift_kpa, p_roof_leeward_uplift_kpa)

        return {
            "qh_kpa": round(qh_kpa, 4),
            "kz": round(kz, 3),
            "kd": kd,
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
        SBC 301 Table 16.1 & SBC 306 Chapter 16:
        Allowable service deflection denominators: Delta_allow = L / Denominator.
        """
        return {
            "rafter_total": 240.0,   # L / 240
            "rafter_live": 360.0,    # L / 360
            "beam_total": 240.0,     # L / 240
            "beam_live": 360.0,      # L / 360
            "purlin_total": 200.0,   # L / 200 (Flexible roof cladding)
            "purlin_live": 240.0,    # L / 240
        }

    def get_drift_limit(self, building_type: str = "industrial") -> float:
        """
        Allowable lateral drift limit denominator:
        - Industrial portal frames without brittle finishes: H / 150 to H / 200 (SBC 301 Table 16.1)
        """
        if building_type == "industrial":
            return 200.0  # H / 200
        return 400.0      # H / 400 for standard commercial buildings

    def get_steel_resistance_factors(self) -> Dict[str, float]:
        """
        SBC 306 / AISC 360-16 LRFD Resistance Factors.
        """
        return {
            "phi_b": 0.90,   # Flexure
            "phi_c": 0.90,   # Compression
            "phi_t_yield": 0.90,
            "phi_t_rupture": 0.75,
            "phi_v": 0.90,   # Shear
        }

    def get_soil_safety_factors(self) -> Dict[str, float]:
        """
        SBC 303 Chapter 4 Allowable Stress Factors.
        """
        return {
            "bearing_capacity_fs": 3.0,
            "overturning_fs": 1.5,
            "sliding_fs": 1.5,
        }
