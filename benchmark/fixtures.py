"""Shared 3D benchmark fixtures (single source of truth for tests and the real kernel runner)."""

from __future__ import annotations

from pathlib import Path
from kernel.ir import (
    LoadCase,
    LoadCombination,
    MaterialSpec,
    Member1D,
    MemberDistributedLoad,
    MemberReleases,
    ModelStore,
    NodalLoad,
    Node3D,
    SectionSpec,
    Shell2D,
    SiteContext,
    StructModel,
    SupportSpec,
    load_legacy_project_to_ir,
    validate_analysis_readiness,
    validate_topology,
)


def _build_pratt_cantilever_truss(wind_speed_kmh: float | None = 160.0) -> StructModel:
    """Build a brand-new 12 m 3D steel cantilever Pratt truss from scratch."""
    mat = MaterialSpec(
        id="S355",
        kind="STEEL",
        E_MPa=210000.0,
        nu=0.30,
        density_kg_m3=7850.0,
        Fy_MPa=355.0,
        Fu_MPa=510.0,
    )
    sec_chord = SectionSpec(
        id="HEA240",
        kind="STEEL_CATALOG",
        profile_name="HEA240",
        A_mm2=7684.0,
        Ix_mm4=77630000.0,
        Iy_mm4=27690000.0,
        weight_kg_m=60.3,
    )
    sec_web = SectionSpec(
        id="CHS114x6",
        kind="CUSTOM",
        profile_name="CHS114.3x6.3",
        A_mm2=2137.0,
        Ix_mm4=3130000.0,
        Iy_mm4=3130000.0,
        weight_kg_m=16.8,
    )

    # 4 bays x 3.0 m = 12.0 m cantilever along X, depth = 1.5 m along Z, two trusses at y=0 and y=4
    nodes: dict[str, Node3D] = {}
    members: dict[str, Member1D] = {}
    supports: dict[str, SupportSpec] = {}
    pinned = MemberReleases(start_my=True, start_mz=True, end_my=True, end_mz=True)

    for row_idx, y_val in enumerate((0.0, 4.0), start=1):
        prefix = f"T{row_idx}"
        for i in range(5):
            x_val = i * 3.0
            nodes[f"{prefix}_B{i}"] = Node3D(id=f"{prefix}_B{i}", x=x_val, y=y_val, z=0.0)
            nodes[f"{prefix}_U{i}"] = Node3D(id=f"{prefix}_U{i}", x=x_val, y=y_val, z=1.5)
        # Fixed wall supports at x = 0 (both bottom & top chords)
        supports[f"{prefix}_B0"] = SupportSpec(
            node_id=f"{prefix}_B0", dx=True, dy=True, dz=True, rx=False, ry=False, rz=False
        )
        supports[f"{prefix}_U0"] = SupportSpec(
            node_id=f"{prefix}_U0", dx=True, dy=True, dz=True, rx=False, ry=False, rz=False
        )

        # Chords, verticals, and Pratt diagonals
        for i in range(4):
            members[f"{prefix}_BC{i}"] = Member1D(
                id=f"{prefix}_BC{i}",
                i_node=f"{prefix}_B{i}",
                j_node=f"{prefix}_B{i+1}",
                section_id="HEA240",
                material_id="S355",
                role="CHORD",
            )
            members[f"{prefix}_UC{i}"] = Member1D(
                id=f"{prefix}_UC{i}",
                i_node=f"{prefix}_U{i}",
                j_node=f"{prefix}_U{i+1}",
                section_id="HEA240",
                material_id="S355",
                role="CHORD",
            )
            members[f"{prefix}_DIAG{i}"] = Member1D(
                id=f"{prefix}_DIAG{i}",
                i_node=f"{prefix}_B{i}",
                j_node=f"{prefix}_U{i+1}",
                section_id="CHS114x6",
                material_id="S355",
                role="WEB",
                releases=pinned,
            )
        for i in range(5):
            members[f"{prefix}_VERT{i}"] = Member1D(
                id=f"{prefix}_VERT{i}",
                i_node=f"{prefix}_B{i}",
                j_node=f"{prefix}_U{i}",
                section_id="CHS114x6",
                material_id="S355",
                role="WEB",
                releases=pinned,
            )

    # Transverse tie beams connecting the two trusses at top chord
    for i in range(1, 5):
        members[f"TIE_{i}"] = Member1D(
            id=f"TIE_{i}",
            i_node=f"T1_U{i}",
            j_node=f"T2_U{i}",
            section_id="CHS114x6",
            material_id="S355",
            role="TIE_BEAM",
            releases=pinned,
        )

    return StructModel(
        model_id="SCRATCH-CANTILEVER-12M",
        name="12m 3D Steel Cantilever Pratt Canopy",
        site=SiteContext(
            location="Riyadh Industrial Zone",
            wind_speed_kmh=wind_speed_kmh,
            exposure_category="C",
            soil_bearing_kpa=180.0,
        ),
        materials={"S355": mat},
        sections={"HEA240": sec_chord, "CHS114x6": sec_web},
        nodes=nodes,
        members=members,
        supports=supports,
        load_cases={
            "DEAD": LoadCase(name="DEAD", category="DEAD", self_weight_multiplier=1.0),
            "WIND": LoadCase(name="WIND", category="WIND"),
        },
        loads=[
            NodalLoad(case="DEAD", node_id="T1_U4", fz_kN=-15.0),
            NodalLoad(case="DEAD", node_id="T2_U4", fz_kN=-15.0),
            MemberDistributedLoad(case="WIND", member_id="T1_UC3", direction="FZ", w1_kN_m=4.5),
        ],
        combinations=[
            LoadCombination(name="ULS_1.4D", limit_state="STRENGTH", factors={"DEAD": 1.4}),
            LoadCombination(name="ULS_0.9D+1.0W", limit_state="STRENGTH", factors={"DEAD": 0.9, "WIND": 1.0}),
        ],
    )
