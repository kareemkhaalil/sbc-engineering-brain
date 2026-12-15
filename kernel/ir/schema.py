"""Canonical Structural Intermediate Representation (IR) using Pydantic v2 (SI kN-m-mm-MPa)."""

from __future__ import annotations

import math
from typing import Annotated, Any, Literal, Optional, Union

from pydantic import BaseModel, Field


class SiteContext(BaseModel):
    """Site environmental and geotechnical parameters (no silent engineering defaults)."""

    location: str
    wind_speed_kmh: Optional[float] = None
    exposure_category: Optional[Literal["B", "C", "D"]] = None
    site_class: Optional[Literal["A", "B", "C", "D", "E", "F"]] = None
    risk_category: Optional[Literal["I", "II", "III", "IV"]] = None
    importance_factor_Ie: Optional[float] = None
    seismic_ss: Optional[float] = None
    seismic_s1: Optional[float] = None
    seismic_sds: Optional[float] = None
    seismic_sd1: Optional[float] = None
    soil_bearing_kpa: Optional[float] = None
    coastal_distance_km: Optional[float] = None
    water_table_depth_m: Optional[float] = None


class StiffnessModifiers(BaseModel):
    """Section/shell stiffness modifiers (e.g., ACI 318 cracked Ig or AISC Ch. C 0.8 EA/EI)."""

    A_factor: float = 1.0
    Ix_factor: float = 1.0
    Iy_factor: float = 1.0
    J_factor: float = 1.0


class MaterialSpec(BaseModel):
    """Structural material specification in SI units (MPa, kg/m³)."""

    id: str
    kind: Literal["STEEL", "CONCRETE", "REBAR"]
    E_MPa: float
    nu: float
    density_kg_m3: float
    G_MPa: Optional[float] = None
    Fy_MPa: Optional[float] = None
    Fu_MPa: Optional[float] = None
    fc_MPa: Optional[float] = None
    coating_category: Optional[str] = None


class SectionSpec(BaseModel):
    """Cross-section specification in mm / mm² / mm⁴ / mm³ / mm⁶ / kg/m."""

    id: str
    kind: Literal["STEEL_CATALOG", "STEEL_BUILTUP", "RC_RECT", "RC_CIRC", "CUSTOM"]
    shape_type: Optional[
        Literal[
            "I_WIDE_FLANGE",
            "SHS",
            "RHS",
            "PIPE",
            "ANGLE",
            "CHANNEL",
            "Z_PURLIN",
            "RECT",
            "CIRC",
            "CUSTOM",
        ]
    ] = None
    profile_name: Optional[str] = None
    width_mm: Optional[float] = None
    depth_mm: Optional[float] = None
    tf_mm: Optional[float] = None
    tw_mm: Optional[float] = None
    A_mm2: Optional[float] = None
    Ix_mm4: Optional[float] = None
    Iy_mm4: Optional[float] = None
    J_mm4: Optional[float] = None
    Wx_mm3: Optional[float] = None
    Wy_mm3: Optional[float] = None
    Zx_mm3: Optional[float] = None
    Zy_mm3: Optional[float] = None
    Cw_mm6: Optional[float] = None
    rx_mm: Optional[float] = None
    ry_mm: Optional[float] = None
    rts_mm: Optional[float] = None
    Avy_mm2: Optional[float] = None
    Avz_mm2: Optional[float] = None
    weight_kg_m: Optional[float] = None
    cover_mm: Optional[float] = None
    modifiers_strength: StiffnessModifiers = Field(default_factory=StiffnessModifiers)
    modifiers_service: StiffnessModifiers = Field(default_factory=StiffnessModifiers)


class Node3D(BaseModel):
    """3D structural node in meters."""

    id: str
    x: float
    y: float
    z: float


class MemberReleases(BaseModel):
    """End moment and torsion releases for a 1D member."""

    start_my: bool = False
    start_mz: bool = False
    end_my: bool = False
    end_mz: bool = False
    start_tx: bool = False
    end_tx: bool = False


class Member1D(BaseModel):
    """1D analytical structural frame/truss/bracing segment."""

    id: str
    i_node: str
    j_node: str
    section_id: str
    material_id: str
    role: Literal[
        "COLUMN",
        "BEAM",
        "RAFTER",
        "PURLIN",
        "BRACING",
        "TIE_BEAM",
        "CHORD",
        "WEB",
        "GENERIC",
    ] = "GENERIC"
    releases: MemberReleases = Field(default_factory=MemberReleases)
    beta_angle_deg: float = 0.0
    unbraced_length_m: Optional[float] = None
    design_group_id: Optional[str] = None
    Lb_top_m: Optional[float] = None
    Lb_bottom_m: Optional[float] = None
    Lcx_m: Optional[float] = None
    Lcy_m: Optional[float] = None
    Kx: Optional[float] = None
    Ky: Optional[float] = None
    Cb: Optional[float] = None


class DesignGroup(BaseModel):
    """Physical structural member spanning one or more contiguous analytical Member1D segments."""

    id: str
    member_ids: list[str]
    role: str
    Lb_top_m: Optional[float] = None
    Lb_bottom_m: Optional[float] = None
    Lcx_m: Optional[float] = None
    Lcy_m: Optional[float] = None
    Kx: Optional[float] = None
    Ky: Optional[float] = None
    Cb: Optional[float] = None
    deflection_limit_ratio: Optional[int] = None


class Shell2D(BaseModel):
    """2D planar shell/slab/wall/deck/footing element."""

    id: str
    node_ids: list[str]
    thickness_m: float
    material_id: str
    role: Literal["SLAB", "SHEAR_WALL", "DECK", "PLATE"] = "SLAB"
    soil_subgrade_kN_m3: Optional[float] = None
    diaphragm_id: Optional[str] = None
    modifiers_strength: StiffnessModifiers = Field(default_factory=StiffnessModifiers)


class SupportSpec(BaseModel):
    """Nodal boundary condition and optional translational/rotational springs (kN/m, kN·m/rad)."""

    node_id: str
    dx: bool = True
    dy: bool = True
    dz: bool = True
    rx: bool = False
    ry: bool = False
    rz: bool = False
    compression_only_z: bool = False
    kx_kN_m: Optional[float] = None
    ky_kN_m: Optional[float] = None
    kz_kN_m: Optional[float] = None
    krx_kNm_rad: Optional[float] = None
    kry_kNm_rad: Optional[float] = None
    krz_kNm_rad: Optional[float] = None


class LoadCase(BaseModel):
    """Named structural load case."""

    name: str
    category: Literal["DEAD", "LIVE", "ROOF_LIVE", "WIND", "SEISMIC", "OTHER"]
    self_weight_multiplier: float = 0.0


class NodalLoad(BaseModel):
    """Concentrated nodal forces (kN) and moments (kN·m)."""

    kind: Literal["nodal"] = "nodal"
    case: str
    node_id: str
    fx_kN: float = 0.0
    fy_kN: float = 0.0
    fz_kN: float = 0.0
    mx_kNm: float = 0.0
    my_kNm: float = 0.0
    mz_kNm: float = 0.0


class MemberDistributedLoad(BaseModel):
    """Distributed load along a 1D member (kN/m)."""

    kind: Literal["member_dist"] = "member_dist"
    case: str
    member_id: str
    direction: Literal["FX", "FY", "FZ", "Fx", "Fy", "Fz"]
    w1_kN_m: float
    w2_kN_m: Optional[float] = None
    x1_ratio: float = 0.0
    x2_ratio: float = 1.0


class MemberPointLoad(BaseModel):
    """Concentrated point load along a 1D member (kN)."""

    kind: Literal["member_point"] = "member_point"
    case: str
    member_id: str
    direction: Literal["FX", "FY", "FZ", "Fx", "Fy", "Fz"]
    p_kN: float
    x_ratio: float = 0.5


class AreaLoad(BaseModel):
    """Uniform surface pressure on a 2D shell (kPa)."""

    kind: Literal["area"] = "area"
    case: str
    shell_id: str
    pressure_kPa: float
    direction: Literal["FX", "FY", "FZ", "LOCAL_Z"] = "FZ"


LoadAssignment = Annotated[
    Union[NodalLoad, MemberDistributedLoad, MemberPointLoad, AreaLoad],
    Field(discriminator="kind"),
]


class LoadCombination(BaseModel):
    """Factored or service load combination."""

    name: str
    limit_state: Literal["STRENGTH", "SERVICE"]
    factors: dict[str, float]
    analysis_type: Literal["LINEAR", "P_DELTA"] = "LINEAR"
    notional_load_factor: float = 0.0


class StructModel(BaseModel):
    """Canonical 3D structural model IR."""

    model_id: str
    name: str
    version: int = 1
    units: Literal["SI_kN_m"] = "SI_kN_m"
    code_standard: Literal[
        "SBC_2018", "SBC_2024", "ECP_201_205", "AISC_360", "ACI_318"
    ] = "SBC_2018"
    site: SiteContext
    materials: dict[str, MaterialSpec] = Field(default_factory=dict)
    sections: dict[str, SectionSpec] = Field(default_factory=dict)
    nodes: dict[str, Node3D] = Field(default_factory=dict)
    members: dict[str, Member1D] = Field(default_factory=dict)
    design_groups: dict[str, DesignGroup] = Field(default_factory=dict)
    shells: dict[str, Shell2D] = Field(default_factory=dict)
    supports: dict[str, SupportSpec] = Field(default_factory=dict)
    load_cases: dict[str, LoadCase] = Field(default_factory=dict)
    loads: list[LoadAssignment] = Field(default_factory=list)
    combinations: list[LoadCombination] = Field(default_factory=list)
    policy_rules: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def member_length_m(self, member_id: str) -> float:
        """Return Euclidean 3D length (m) of a member."""
        m = self.members[member_id]
        ni = self.nodes[m.i_node]
        nj = self.nodes[m.j_node]
        return math.sqrt(
            (nj.x - ni.x) ** 2 + (nj.y - ni.y) ** 2 + (nj.z - ni.z) ** 2
        )

    def bounding_box_m(self) -> dict[str, list[float]]:
        """Return axis-aligned bounding box {'min': [x,y,z], 'max': [x,y,z]} in meters."""
        if not self.nodes:
            return {"min": [0.0, 0.0, 0.0], "max": [0.0, 0.0, 0.0]}
        xs = [n.x for n in self.nodes.values()]
        ys = [n.y for n in self.nodes.values()]
        zs = [n.z for n in self.nodes.values()]
        return {
            "min": [round(min(xs), 4), round(min(ys), 4), round(min(zs), 4)],
            "max": [round(max(xs), 4), round(max(ys), 4), round(max(zs), 4)],
        }
