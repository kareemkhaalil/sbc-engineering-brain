"""Unseen 3D Generality Tests — 3 non-templated 3D structures never derived from PRJ-001..005 or SBC-Bench."""

from __future__ import annotations

import math
from pathlib import Path

from kernel.ir.adapters import _build_steel_section, _load_sections_catalog
from kernel.ir.schema import (
    DesignGroup,
    LoadCase,
    LoadCombination,
    MaterialSpec,
    Member1D,
    MemberDistributedLoad,
    MemberPointLoad,
    NodalLoad,
    Node3D,
    SectionSpec,
    SiteContext,
    StiffnessModifiers,
    StructModel,
    SupportSpec,
)
from kernel.mcp_server import AtomicStructuralMCPServer
from kernel.solver.dual_solver import run_dual_solver


def _steel_mat() -> MaterialSpec:
    return MaterialSpec(id="S275", kind="STEEL", E_MPa=200000.0, G_MPa=77000.0, nu=0.30, density_kg_m3=7850.0, Fy_MPa=275.0, Fu_MPa=430.0)


def _rc_mats() -> dict[str, MaterialSpec]:
    return {
        "CONC": MaterialSpec(id="CONC", kind="CONCRETE", E_MPa=round(4700.0 * math.sqrt(30.0), 1), nu=0.20, density_kg_m3=2500.0, fc_MPa=30.0),
        "REBAR": MaterialSpec(id="REBAR", kind="REBAR", E_MPa=200000.0, nu=0.30, density_kg_m3=7850.0, Fy_MPa=420.0),
    }


def test_unseen_01_irregular_lshape_2story_steel_pdelta(tmp_path: Path):
    """Irregular L-shaped 2-story steel frame with eccentric gravity + biaxial wind + P-Delta + notional loads."""
    cat = _load_sections_catalog()
    col_sec = _build_steel_section("HEA240", cat)
    bm_sec = _build_steel_section("IPE300", cat)

    # L-shape footprint: 5 columns (missing corner (10, 6))
    coords = [(0.0, 0.0), (5.0, 0.0), (10.0, 0.0), (0.0, 6.0), (5.0, 6.0)]
    nodes, supports, members, loads = {}, {}, {}, []
    for idx, (x, y) in enumerate(coords):
        for iz, z in enumerate((0.0, 4.0, 7.5)):
            nid = f"N{idx}_{iz}"
            nodes[nid] = Node3D(id=nid, x=x, y=y, z=z)
        supports[f"N{idx}_0"] = SupportSpec(node_id=f"N{idx}_0", dx=True, dy=True, dz=True, rx=True, ry=True, rz=True)
        members[f"C{idx}_1"] = Member1D(id=f"C{idx}_1", i_node=f"N{idx}_0", j_node=f"N{idx}_1", section_id="HEA240", material_id="S275", role="COLUMN")
        members[f"C{idx}_2"] = Member1D(id=f"C{idx}_2", i_node=f"N{idx}_1", j_node=f"N{idx}_2", section_id="HEA240", material_id="S275", role="COLUMN")
        loads.append(NodalLoad(case="DEAD", node_id=f"N{idx}_1", fz_kN=-60.0))
        loads.append(NodalLoad(case="DEAD", node_id=f"N{idx}_2", fz_kN=-40.0))
        if x == 0.0:
            loads.append(NodalLoad(case="WIND", node_id=f"N{idx}_1", fx_kN=10.0, fy_kN=6.0))
            loads.append(NodalLoad(case="WIND", node_id=f"N{idx}_2", fx_kN=8.0, fy_kN=5.0))

    beam_pairs = [(0, 1), (1, 2), (0, 3), (1, 4), (3, 4)]
    for iz in (1, 2):
        for a, b in beam_pairs:
            mid = f"B_{a}_{b}_{iz}"
            members[mid] = Member1D(id=mid, i_node=f"N{a}_{iz}", j_node=f"N{b}_{iz}", section_id="IPE300", material_id="S275", role="BEAM")

    server = AtomicStructuralMCPServer()
    res = server.build_struct_model(
        model_id="UNSEEN-L-STEEL",
        name="Unseen Irregular L-Shape 2-Story Steel Frame",
        site={"location": "Riyadh", "wind_speed_kmh": 145.0, "exposure_category": "C", "soil_bearing_kpa": 200.0},
        materials={"S275": _steel_mat().model_dump()},
        sections={"HEA240": col_sec.model_dump(), "IPE300": bm_sec.model_dump()},
        nodes={k: v.model_dump() for k, v in nodes.items()},
        members={k: v.model_dump() for k, v in members.items()},
        supports={k: v.model_dump() for k, v in supports.items()},
        load_cases={
            "DEAD": {"name": "DEAD", "category": "DEAD", "self_weight_multiplier": 1.0},
            "WIND": {"name": "WIND", "category": "WIND"},
        },
        loads=[ld.model_dump() for ld in loads],
        combinations=[
            {"name": "ULS_PD", "limit_state": "STRENGTH", "factors": {"DEAD": 1.2, "WIND": 1.0}, "analysis_type": "P_DELTA", "notional_load_factor": 0.002},
            {"name": "SLS_D", "limit_state": "SERVICE", "factors": {"DEAD": 1.0}},
        ],
    )
    assert res["validation"]["passed"] is True, res["validation"]["errors"]
    sol = server.solve_model("UNSEEN-L-STEEL", require_wind=True)
    assert sol["passed"] is True, sol["errors"]
    chk = server.check_code_compliance("UNSEEN-L-STEEL")
    assert chk["review_status"] == "PENDING_LICENSED_ENGINEER_REVIEW"
    assert len(chk["steel_checks"]) == len(members)
    exp = server.export_csi_artifacts("UNSEEN-L-STEEL", tmp_path / "csi_l")
    assert Path(exp["s2k_path"]).exists() and Path(exp["f2k_path"]).exists()


def test_unseen_02_mezzanine_midspan_crane_point_load_dual_parity():
    """Industrial steel mezzanine with mid-span crane MemberPointLoad + split girder DesignGroup."""
    cat = _load_sections_catalog()
    col_sec = _build_steel_section("HEA240", cat)
    girder_sec = _build_steel_section("IPE360", cat)

    # 8m portal frame with split girder (0..4m, 4..8m) + eccentric crane MemberPointLoad at x_ratio=0.5 on first segment (x=2.0m)
    m = StructModel(
        model_id="UNSEEN-MEZZ-PT",
        name="Mezzanine Crane Point Load",
        site=SiteContext(location="Dammam", wind_speed_kmh=150.0, exposure_category="C", soil_bearing_kpa=180.0),
        materials={"S275": _steel_mat()},
        sections={"HEA240": col_sec, "IPE360": girder_sec},
        nodes={
            "B1": Node3D(id="B1", x=0.0, y=0.0, z=0.0),
            "B2": Node3D(id="B2", x=8.0, y=0.0, z=0.0),
            "T1": Node3D(id="T1", x=0.0, y=0.0, z=4.5),
            "TM": Node3D(id="TM", x=4.0, y=0.0, z=4.5),
            "T2": Node3D(id="T2", x=8.0, y=0.0, z=4.5),
        },
        members={
            "C1": Member1D(id="C1", i_node="B1", j_node="T1", section_id="HEA240", material_id="S275", role="COLUMN"),
            "C2": Member1D(id="C2", i_node="B2", j_node="T2", section_id="HEA240", material_id="S275", role="COLUMN"),
            "G1": Member1D(id="G1", i_node="T1", j_node="TM", section_id="IPE360", material_id="S275", role="BEAM", design_group_id="G_PHYS"),
            "G2": Member1D(id="G2", i_node="TM", j_node="T2", section_id="IPE360", material_id="S275", role="BEAM", design_group_id="G_PHYS"),
        },
        design_groups={"G_PHYS": DesignGroup(id="G_PHYS", member_ids=["G1", "G2"], role="BEAM", Lb_top_m=4.0, Lcx_m=8.0)},
        supports={
            "B1": SupportSpec(node_id="B1", dx=True, dy=True, dz=True, rx=True, ry=True, rz=True),
            "B2": SupportSpec(node_id="B2", dx=True, dy=True, dz=True, rx=True, ry=True, rz=True),
        },
        load_cases={"DEAD": LoadCase(name="DEAD", category="DEAD", self_weight_multiplier=1.0), "CRANE": LoadCase(name="CRANE", category="LIVE")},
        loads=[
            MemberDistributedLoad(case="DEAD", member_id="G1", direction="FZ", w1_kN_m=-10.0),
            MemberDistributedLoad(case="DEAD", member_id="G2", direction="FZ", w1_kN_m=-10.0),
            MemberPointLoad(case="CRANE", member_id="G1", direction="FZ", p_kN=-45.0, x_ratio=0.5),
            MemberPointLoad(case="CRANE", member_id="G2", direction="FZ", p_kN=-30.0, x_ratio=0.25),
        ],
        combinations=[
            LoadCombination(name="ULS_CRANE", limit_state="STRENGTH", factors={"DEAD": 1.2, "CRANE": 1.6}),
            LoadCombination(name="SLS_CRANE", limit_state="SERVICE", factors={"DEAD": 1.0, "CRANE": 1.0}),
        ],
    )
    res = run_dual_solver(m, require_wind=False)
    assert res.passed is True, res.errors
    # Verify point loads actually produced non-trivial moment and matched both solvers within 1%
    assert res.group_envelopes_strength["G_PHYS"]["My_max_kNm"] > 120.0
    assert res.parity_checks["ULS_CRANE"]["max_force_diff_pct"] <= 1.0
    assert res.parity_checks["ULS_CRANE"]["max_disp_diff_pct"] <= 1.0


def test_unseen_03_stepped_2story_rc_frame_and_compliance(tmp_path: Path):
    """Stepped-elevation 2-story RC frame with cracked modifiers + full MCP compliance & CSI export."""
    mats = _rc_mats()
    col_sec = SectionSpec(
        id="C400", kind="RC_RECT", shape_type="RECT", width_mm=400.0, depth_mm=400.0, cover_mm=40.0,
        modifiers_strength=StiffnessModifiers(Ix_factor=0.70, Iy_factor=0.70),
    )
    bm_sec = SectionSpec(
        id="B300x550", kind="RC_RECT", shape_type="RECT", width_mm=300.0, depth_mm=550.0, cover_mm=40.0,
        modifiers_strength=StiffnessModifiers(Ix_factor=0.35, Iy_factor=0.35),
    )
    # 2x2 grid on story 1 (z=3.5m), stepped to 1x2 penthouse on story 2 (z=7.0m)
    nodes = {
        "B00": Node3D(id="B00", x=0, y=0, z=0), "B10": Node3D(id="B10", x=5, y=0, z=0),
        "B01": Node3D(id="B01", x=0, y=5, z=0), "B11": Node3D(id="B11", x=5, y=5, z=0),
        "S1_00": Node3D(id="S1_00", x=0, y=0, z=3.5), "S1_10": Node3D(id="S1_10", x=5, y=0, z=3.5),
        "S1_01": Node3D(id="S1_01", x=0, y=5, z=3.5), "S1_11": Node3D(id="S1_11", x=5, y=5, z=3.5),
        "S2_00": Node3D(id="S2_00", x=0, y=0, z=7.0), "S2_01": Node3D(id="S2_01", x=0, y=5, z=7.0),
    }
    supports = {nid: SupportSpec(node_id=nid, dx=True, dy=True, dz=True, rx=True, ry=True, rz=True) for nid in ("B00", "B10", "B01", "B11")}
    members = {
        "C1_00": Member1D(id="C1_00", i_node="B00", j_node="S1_00", section_id="C400", material_id="CONC", role="COLUMN"),
        "C1_10": Member1D(id="C1_10", i_node="B10", j_node="S1_10", section_id="C400", material_id="CONC", role="COLUMN"),
        "C1_01": Member1D(id="C1_01", i_node="B01", j_node="S1_01", section_id="C400", material_id="CONC", role="COLUMN"),
        "C1_11": Member1D(id="C1_11", i_node="B11", j_node="S1_11", section_id="C400", material_id="CONC", role="COLUMN"),
        "C2_00": Member1D(id="C2_00", i_node="S1_00", j_node="S2_00", section_id="C400", material_id="CONC", role="COLUMN"),
        "C2_01": Member1D(id="C2_01", i_node="S1_01", j_node="S2_01", section_id="C400", material_id="CONC", role="COLUMN"),
        "B1_X0": Member1D(id="B1_X0", i_node="S1_00", j_node="S1_10", section_id="B300x550", material_id="CONC", role="BEAM"),
        "B1_X1": Member1D(id="B1_X1", i_node="S1_01", j_node="S1_11", section_id="B300x550", material_id="CONC", role="BEAM"),
        "B1_Y0": Member1D(id="B1_Y0", i_node="S1_00", j_node="S1_01", section_id="B300x550", material_id="CONC", role="BEAM"),
        "B1_Y1": Member1D(id="B1_Y1", i_node="S1_10", j_node="S1_11", section_id="B300x550", material_id="CONC", role="BEAM"),
        "B2_Y0": Member1D(id="B2_Y0", i_node="S2_00", j_node="S2_01", section_id="B300x550", material_id="CONC", role="BEAM"),
    }
    loads = [
        MemberDistributedLoad(case="DEAD", member_id=bid, direction="FZ", w1_kN_m=-18.0)
        for bid in ("B1_X0", "B1_X1", "B1_Y0", "B1_Y1", "B2_Y0")
    ]
    server = AtomicStructuralMCPServer()
    res = server.build_struct_model(
        model_id="UNSEEN-STEPPED-RC",
        name="Unseen Stepped 2-Story RC Frame",
        site={"location": "Jeddah", "wind_speed_kmh": 155.0, "exposure_category": "C", "soil_bearing_kpa": 180.0},
        materials={k: v.model_dump() for k, v in mats.items()},
        sections={"C400": col_sec.model_dump(), "B300x550": bm_sec.model_dump()},
        nodes={k: v.model_dump() for k, v in nodes.items()},
        members={k: v.model_dump() for k, v in members.items()},
        supports={k: v.model_dump() for k, v in supports.items()},
        load_cases={"DEAD": {"name": "DEAD", "category": "DEAD", "self_weight_multiplier": 1.0}},
        loads=[ld.model_dump() for ld in loads],
        combinations=[
            {"name": "ULS_1.4D", "limit_state": "STRENGTH", "factors": {"DEAD": 1.4}},
            {"name": "SLS_D", "limit_state": "SERVICE", "factors": {"DEAD": 1.0}},
        ],
    )
    assert res["validation"]["passed"] is True, res["validation"]["errors"]
    sol = server.solve_model("UNSEEN-STEPPED-RC")
    assert sol["passed"] is True, sol["errors"]
    chk = server.check_code_compliance("UNSEEN-STEPPED-RC")
    assert chk["review_status"] == "PENDING_LICENSED_ENGINEER_REVIEW"
    assert len(chk["rc_checks"]) == len(members)
    assert len(chk["foundation_checks"]) == 4
    exp = server.export_csi_artifacts("UNSEEN-STEPPED-RC", tmp_path / "csi_rc")
    assert Path(exp["s2k_path"]).exists() and Path(exp["f2k_path"]).exists()
