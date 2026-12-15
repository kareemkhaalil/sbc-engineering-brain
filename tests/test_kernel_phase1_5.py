"""Phase 1.5 verification tests: hardened validators, pure IR adapters, and .s2k/.f2k exporters."""

from __future__ import annotations

import re
import pytest
from shapely.geometry import Polygon

from kernel.exporters import export_f2k, export_s2k
from kernel.ir import (
    AreaLoad,
    LoadCase,
    LoadCombination,
    MaterialSpec,
    Member1D,
    MemberReleases,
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


def _minimal_portal_model() -> StructModel:
    return StructModel(
        model_id="TEST-PORTAL",
        name="Minimal Portal",
        site=SiteContext(
            location="Riyadh",
            wind_speed_kmh=150.0,
            exposure_category="C",
            soil_bearing_kpa=150.0,
        ),
        materials={
            "S275": MaterialSpec(id="S275", kind="STEEL", E_MPa=200000.0, nu=0.3, density_kg_m3=7850.0, Fy_MPa=275.0)
        },
        sections={
            "IPE300": SectionSpec(id="IPE300", kind="STEEL_CATALOG", shape_type="I_WIDE_FLANGE", depth_mm=300.0, width_mm=150.0, A_mm2=5381.0, Ix_mm4=8.356e7, Iy_mm4=6.038e6)
        },
        nodes={
            "B1": Node3D(id="B1", x=0.0, y=0.0, z=0.0),
            "B2": Node3D(id="B2", x=10.0, y=0.0, z=0.0),
            "B3": Node3D(id="B3", x=0.0, y=6.0, z=0.0),
            "T1": Node3D(id="T1", x=0.0, y=0.0, z=5.0),
            "T2": Node3D(id="T2", x=10.0, y=0.0, z=5.0),
            "T3": Node3D(id="T3", x=0.0, y=6.0, z=5.0),
        },
        members={
            "C1": Member1D(id="C1", i_node="B1", j_node="T1", section_id="IPE300", material_id="S275", role="COLUMN"),
            "C2": Member1D(id="C2", i_node="B2", j_node="T2", section_id="IPE300", material_id="S275", role="COLUMN"),
            "C3": Member1D(id="C3", i_node="B3", j_node="T3", section_id="IPE300", material_id="S275", role="COLUMN"),
            "R1": Member1D(id="R1", i_node="T1", j_node="T2", section_id="IPE300", material_id="S275", role="RAFTER"),
            "R2": Member1D(id="R2", i_node="T1", j_node="T3", section_id="IPE300", material_id="S275", role="BEAM"),
        },
        supports={
            "B1": SupportSpec(node_id="B1", dx=True, dy=True, dz=True),
            "B2": SupportSpec(node_id="B2", dx=True, dy=True, dz=True),
            "B3": SupportSpec(node_id="B3", dx=True, dy=True, dz=True),
        },
        load_cases={"DEAD": LoadCase(name="DEAD", category="DEAD", self_weight_multiplier=1.0)},
    )


def test_topology_and_mechanism_traps():
    base = _minimal_portal_model()
    assert validate_topology(base).passed is True

    # 1. Floating purlin sub-graph (unattached to rafters)
    m_float = base.model_copy(deep=True)
    m_float.nodes["FP1"] = Node3D(id="FP1", x=2.0, y=1.0, z=5.0)
    m_float.nodes["FP2"] = Node3D(id="FP2", x=2.0, y=5.0, z=5.0)
    m_float.members["PUR_FLOAT"] = Member1D(
        id="PUR_FLOAT", i_node="FP1", j_node="FP2", section_id="IPE300", material_id="S275", role="PURLIN"
    )
    rep_float = validate_topology(m_float)
    assert rep_float.passed is False
    assert any("Floating disconnected" in e for e in rep_float.errors)

    # 2. T-junction: node lying on interior of unsplit rafter R1 (0..10 at y=0, z=5)
    m_tj = base.model_copy(deep=True)
    m_tj.nodes["MID"] = Node3D(id="MID", x=5.0, y=0.0, z=5.0)
    m_tj.nodes["MID_END"] = Node3D(id="MID_END", x=5.0, y=6.0, z=5.0)
    m_tj.members["PUR_TJ"] = Member1D(
        id="PUR_TJ", i_node="MID", j_node="MID_END", section_id="IPE300", material_id="S275", role="PURLIN"
    )
    rep_tj = validate_topology(m_tj)
    assert rep_tj.passed is False
    assert any("Unsplit T-junction" in e for e in rep_tj.errors)

    # 3. Double torsion release (start_tx=True, end_tx=True)
    m_tor = base.model_copy(deep=True)
    m_tor.members["R1"].releases = MemberReleases(start_tx=True, end_tx=True)
    rep_tor = validate_topology(m_tor)
    assert rep_tor.passed is False
    assert any("torsion spin" in e for e in rep_tor.errors)

    # 4. Collinear pinned supports with no rotational restraint
    m_col = base.model_copy(deep=True)
    del m_col.members["R2"]
    del m_col.members["C3"]
    del m_col.supports["B3"]
    del m_col.nodes["B3"]
    del m_col.nodes["T3"]
    rep_col = validate_topology(m_col)
    assert rep_col.passed is False
    assert any("collinear" in e.lower() for e in rep_col.errors)

    # 5. Overlapping coplanar footing shells (crossing strips)
    m_ov = base.model_copy(deep=True)
    m_ov.nodes.update({
        "S1": Node3D(id="S1", x=0.0, y=2.0, z=0.0),
        "S2": Node3D(id="S2", x=10.0, y=2.0, z=0.0),
        "S3": Node3D(id="S3", x=10.0, y=4.0, z=0.0),
        "S4": Node3D(id="S4", x=0.0, y=4.0, z=0.0),
        "X1": Node3D(id="X1", x=4.0, y=0.0, z=0.0),
        "X2": Node3D(id="X2", x=6.0, y=0.0, z=0.0),
        "X3": Node3D(id="X3", x=6.0, y=6.0, z=0.0),
        "X4": Node3D(id="X4", x=4.0, y=6.0, z=0.0),
    })
    m_ov.shells["STRIP_X"] = Shell2D(id="STRIP_X", node_ids=["S1", "S2", "S3", "S4"], thickness_m=0.5, material_id="S275", role="PLATE", soil_subgrade_kN_m3=20000.0)
    m_ov.shells["STRIP_Y"] = Shell2D(id="STRIP_Y", node_ids=["X1", "X2", "X3", "X4"], thickness_m=0.5, material_id="S275", role="PLATE", soil_subgrade_kN_m3=20000.0)
    rep_ov = validate_topology(m_ov)
    assert rep_ov.passed is False
    assert any("Overlapping coplanar shells" in e for e in rep_ov.errors)

    # 6. Missing exposure_category or missing seismic_sds
    m_no_exp = base.model_copy(deep=True)
    m_no_exp.site.exposure_category = None
    rep_exp = validate_analysis_readiness(m_no_exp, require_wind=True)
    assert rep_exp.passed is False
    assert "exposure_category" in rep_exp.missing_or_invalid_inputs

    m_no_seis = base.model_copy(deep=True)
    m_no_seis.load_cases["EQ"] = LoadCase(name="EQ", category="SEISMIC")
    rep_seis = validate_analysis_readiness(m_no_seis, require_wind=True)
    assert rep_seis.passed is False
    assert "seismic_sds" in rep_seis.missing_or_invalid_inputs


@pytest.mark.parametrize(
    "project_folder",
    [
        "PRJ-001_Jeddah_Marina_Room_6x8",
        "PRJ-002_Qassim_LShape_Workshop",
        "PRJ-003_Riyadh_Gable_Hangar_20x30",
        "PRJ-004_Jeddah_3Story_RC_Admin",
        "PRJ-005_Dammam_Logistics_Hangar_24x42",
    ],
)
def test_all_5_projects_pass_hardened_ir_and_exporters(project_folder: str):
    model = load_legacy_project_to_ir(project_folder)
    topo = validate_topology(model)
    assert topo.passed is True, f"{project_folder}: {topo.errors}"

    ready = validate_analysis_readiness(model, require_wind=True, require_soil=True)
    assert ready.passed is True, f"{project_folder}: {ready.errors}"

    s2k = export_s2k(model)
    assert "SelfWtMult=" in s2k
    assert "SelfWtFact=" not in s2k
    assert 'TABLE:  "LOAD CASE DEFINITIONS"' in s2k
    # Verify 1.0W (no 1.6W in WIND combos)
    for line in s2k.splitlines():
        if 'CaseName="WIND"' in line:
            assert "ScaleFactor=1.600" not in line, f"Legacy 1.6W found: {line}"


def test_prj005_and_prj004_exporter_integrity(tmp_path):
    from kernel.mcp_server import AtomicStructuralMCPServer

    # PRJ-005 Hangar .s2k & .f2k (zero duplicate eave members)
    m5 = load_legacy_project_to_ir("PRJ-005_Dammam_Logistics_Hangar_24x42")
    assert len(m5.design_groups) > 0
    pairs_5 = {tuple(sorted((m.i_node, m.j_node))) for m in m5.members.values()}
    assert len(pairs_5) == len(m5.members), "Duplicate (i_node, j_node) members found in PRJ-005"
    s2k_5 = export_s2k(m5)
    assert 'SectionName="L70x70x7"' in s2k_5
    assert 'Shape="Angle"' in s2k_5
    assert 'Shape="Cold Formed Z"' in s2k_5
    assert 'DesignType="Roof Live"' in s2k_5
    assert 'Case="ROOF_LIVE"' in s2k_5 and 'DesignType="Roof Live"   RunCase=Yes' in s2k_5

    # PRJ-004 RC .s2k (bay-by-bay 18 slab panels, cracked modifiers, exact Saint-Venant TorsConst)
    m4 = load_legacy_project_to_ir("PRJ-004_Jeddah_3Story_RC_Admin")
    assert len(m4.shells) == 18  # 3 stories * (3 x 2 bays)
    s2k_4 = export_s2k(m4)
    assert 'TABLE:  "CONNECTIVITY - AREA"' in s2k_4
    assert 'TABLE:  "AREA LOADS - UNIFORM"' in s2k_4
    assert 'TABLE:  "FRAME PROPERTY MODIFIERS"' in s2k_4
    assert 'TABLE:  "AREA PROPERTY MODIFIERS"' in s2k_4
    assert 'LoadPat="SEISMIC"' in s2k_4
    assert 'Case="LIVE"   Type=LinStatic   InitialCond=Zero   DesTypeOpt="Prog Det"   DesignType=Live   RunCase=Yes' in s2k_4
    for line in s2k_4.splitlines():
        if 'Shape="Rectangular"' in line:
            assert "tf=" not in line and "tw=" not in line
        if 'SectionName="COL_400x400"' in line:
            assert "TorsConst=3.605" in line
        if 'SectionName="BM_300x600"' in line:
            assert "TorsConst=3.7078" in line or "TorsConst=3.708" in line

    # Export .f2k for both PRJ-005 and PRJ-004 with deterministic reactions and verify zero overlap & negated reaction sum
    for model, expected_live_dt in ((m5, '"Roof Live"'), (m4, "Live")):
        rxns: dict[str, dict[str, dict[str, float]]] = {cname: {} for cname in model.load_cases}
        sup_ids = [s.node_id for s in model.supports.values()]
        for sid in sup_ids:
            rxns["DEAD"][sid] = {"fx_kN": 0.0, "fy_kN": 0.0, "fz_kN": 120.0, "mx_kNm": 5.0, "my_kNm": 12.0, "mz_kNm": 0.0}
            if "LIVE" in rxns:
                rxns["LIVE"][sid] = {"fx_kN": 0.0, "fy_kN": 0.0, "fz_kN": 45.0, "mx_kNm": 0.0, "my_kNm": 0.0, "mz_kNm": 0.0}
            if "ROOF_LIVE" in rxns:
                rxns["ROOF_LIVE"][sid] = {"fx_kN": 0.0, "fy_kN": 0.0, "fz_kN": 22.0, "mx_kNm": 0.0, "my_kNm": 0.0, "mz_kNm": 0.0}
            if "WIND" in rxns:
                rxns["WIND"][sid] = {"fx_kN": 8.5, "fy_kN": 0.0, "fz_kN": -15.0, "mx_kNm": 0.0, "my_kNm": 25.0, "mz_kNm": 0.0}
            if "SEISMIC" in rxns:
                rxns["SEISMIC"][sid] = {"fx_kN": 6.4, "fy_kN": 0.0, "fz_kN": 0.0, "mx_kNm": 0.0, "my_kNm": 10.0, "mz_kNm": 0.0}

        f2k = export_f2k(model, rxns)
        assert f"DesignType={expected_live_dt}" in f2k
        for line in f2k.splitlines():
            if 'LoadPat="WIND"' in line and "ScaleFactor=" in line:
                assert "ScaleFactor=1.600" not in line

        # Parse polygons from .f2k and verify zero overlap
        pts: dict[str, tuple[float, float]] = {}
        polys: list[Polygon] = []
        for line in f2k.splitlines():
            m_pt = re.search(r'Point="([^"]+)"\s+X=([-\d.]+)\s+Y=([-\d.]+)', line)
            if m_pt:
                pts[m_pt.group(1)] = (float(m_pt.group(2)), float(m_pt.group(3)))
            m_ar = re.search(r'Point1="([^"]+)"\s+Point2="([^"]+)"\s+Point3="([^"]+)"\s+Point4="([^"]+)"', line)
            if m_ar:
                polys.append(Polygon([pts[m_ar.group(k)] for k in (1, 2, 3, 4)]))
        assert len(polys) >= 1
        for i in range(len(polys)):
            for j in range(i + 1, len(polys)):
                assert polys[i].intersection(polys[j]).area < 1e-4

        # Verify negated reaction sum conservation within 0.1%
        sum_fx = sum(float(m.group(1)) for m in re.finditer(r'LoadPat="WIND".*?Fx=([-\d.]+)', f2k))
        expected_fx = -sum(rxns["WIND"][sid]["fx_kN"] for sid in sup_ids)
        assert abs(sum_fx - expected_fx) <= 0.001 * max(abs(expected_fx), 1.0)

    # End-to-end MCP export_csi_artifacts on PRJ-004 & PRJ-005: verify real non-zero DEAD/LIVE point loads and COL_7 uplift/sizing
    srv = AtomicStructuralMCPServer()
    srv.store.create(m4, note="e2e export check prj004")
    srv.export_csi_artifacts("PRJ-004_Jeddah_3Story_RC_Admin", tmp_path / "csi_prj004")
    f2k_real = (tmp_path / "csi_prj004" / "PRJ-004_Jeddah_3Story_RC_Admin.f2k").read_text(encoding="utf-8")
    dead_fz = sum(float(m.group(1)) for m in re.finditer(r'LoadPat="DEAD".*?Fz=([-\d.]+)', f2k_real))
    live_fz = sum(float(m.group(1)) for m in re.finditer(r'LoadPat="LIVE".*?Fz=([-\d.]+)', f2k_real))
    assert dead_fz < -4000.0
    assert live_fz < -600.0

    srv.store.create(m5, note="e2e export check prj005")
    srv.export_csi_artifacts("PRJ-005_Dammam_Logistics_Hangar_24x42", tmp_path / "csi_prj005")
    f2k_5_real = (tmp_path / "csi_prj005" / "PRJ-005_Dammam_Logistics_Hangar_24x42.f2k").read_text(encoding="utf-8")
    pts_5: dict[str, tuple[float, float]] = {}
    for line in f2k_5_real.splitlines():
        mp = re.search(r'Point="([^"]+)"\s+X=([-\d.]+)\s+Y=([-\d.]+)', line)
        if mp:
            pts_5[mp.group(1)] = (float(mp.group(2)), float(mp.group(3)))
    # COL_7 is the 7th support (FTG_7)
    col7_idx = [s.node_id for s in m5.supports.values()].index("7") + 1
    col8_idx = [s.node_id for s in m5.supports.values()].index("8") + 1
    bx_7 = pts_5[f"F{col7_idx}_P2"][0] - pts_5[f"F{col7_idx}_P1"][0]
    by_7 = pts_5[f"F{col7_idx}_P3"][1] - pts_5[f"F{col7_idx}_P2"][1]
    bx_8 = pts_5[f"F{col8_idx}_P2"][0] - pts_5[f"F{col8_idx}_P1"][0]
    assert bx_7 >= 3.0, f"COL_7 windward footing Bx={bx_7} < 3.0 m"
    assert bx_7 >= bx_8, f"COL_7 Bx={bx_7} < COL_8 Bx={bx_8}"
    # Zero net uplift under 0.9D + 1.0W at COL_7
    fz_d_7 = -float(re.search(r'Point="COL_7"\s+LoadPat="DEAD".*?Fz=([-\d.]+)', f2k_5_real).group(1))
    fz_w_7 = float(re.search(r'Point="COL_7"\s+LoadPat="WIND".*?Fz=([-\d.]+)', f2k_5_real).group(1))
    wf_7 = 24.0 * bx_7 * by_7 * 0.55
    assert 0.9 * (fz_d_7 + wf_7) >= fz_w_7, f"Net uplift at COL_7: 0.9*({fz_d_7}+{wf_7}) < {fz_w_7}"
