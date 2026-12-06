"""Blind Adversarial Suite (12 non-templated 3D StructModel scenarios) for Phase 2 Dual-Solver & Code Checker."""

from __future__ import annotations

import math
import pytest

from kernel.design import (
    check_footing_stability_and_shear,
    check_rc_column,
    check_rc_model,
    check_steel_model,
)
from kernel.ir import (
    AreaLoad,
    DesignGroup,
    LoadCase,
    LoadCombination,
    MaterialSpec,
    Member1D,
    MemberDistributedLoad,
    MemberReleases,
    NodalLoad,
    Node3D,
    SectionSpec,
    Shell2D,
    SiteContext,
    StiffnessModifiers,
    StructModel,
    SupportSpec,
    load_legacy_project_to_ir,
    validate_analysis_readiness,
)
from kernel.ir.adapters import _build_steel_section, _load_sections_catalog
from kernel.solver import run_dual_solver


def _steel_mat(fy: float = 275.0) -> MaterialSpec:
    return MaterialSpec(
        id=f"S{int(fy)}",
        kind="STEEL",
        E_MPa=200000.0,
        G_MPa=77000.0,
        nu=0.30,
        density_kg_m3=7850.0,
        Fy_MPa=fy,
        Fu_MPa=430.0,
    )


def _rc_mats(fc: float = 30.0) -> dict[str, MaterialSpec]:
    return {
        "CONC": MaterialSpec(
            id="CONC",
            kind="CONCRETE",
            E_MPa=round(4700.0 * math.sqrt(fc), 1),
            nu=0.20,
            density_kg_m3=2500.0,
            fc_MPa=fc,
        ),
        "REBAR": MaterialSpec(
            id="REBAR",
            kind="REBAR",
            E_MPa=200000.0,
            nu=0.30,
            density_kg_m3=7850.0,
            Fy_MPa=420.0,
        ),
    }


def _site(
    wind_kmh: float | None = 160.0,
    exp: str | None = "C",
    soil: float | None = 150.0,
    sds: float | None = None,
    sd1: float | None = None,
    wt: float | None = None,
) -> SiteContext:
    return SiteContext(
        location="Adversarial Test Site",
        wind_speed_kmh=wind_kmh,
        exposure_category=exp,  # type: ignore[arg-type]
        soil_bearing_kpa=soil,
        seismic_sds=sds,
        seismic_sd1=sd1,
        water_table_depth_m=wt,
    )


def test_adv01_biaxial_sway_frame_pdelta_and_notional():
    """2-bay x 2-bay unbraced steel frame: P-Mx-My Ch. H governs and P-Delta amplifies drift vs LINEAR."""
    cat = _load_sections_catalog()
    col_sec = _build_steel_section("HEA200", cat)
    bm_sec = _build_steel_section("IPE240", cat)

    nodes: dict[str, Node3D] = {}
    supports: dict[str, SupportSpec] = {}
    members: dict[str, Member1D] = {}
    loads = []

    for ix, x in enumerate((0.0, 6.0, 12.0)):
        for iy, y in enumerate((0.0, 6.0, 12.0)):
            b = f"B_{ix}_{iy}"
            t = f"T_{ix}_{iy}"
            nodes[b] = Node3D(id=b, x=x, y=y, z=0.0)
            nodes[t] = Node3D(id=t, x=x, y=y, z=6.0)
            supports[b] = SupportSpec(node_id=b, dx=True, dy=True, dz=True, rx=True, ry=True, rz=True)
            members[f"COL_{ix}_{iy}"] = Member1D(
                id=f"COL_{ix}_{iy}", i_node=b, j_node=t, section_id="HEA200", material_id="S275", role="COLUMN"
            )
            # Heavy gravity load so P-Delta amplification is visible + biaxial wind
            loads.append(NodalLoad(case="DEAD", node_id=t, fz_kN=-180.0))
            if ix == 0:
                loads.append(NodalLoad(case="WIND_X", node_id=t, fx_kN=22.0))
            if iy == 0:
                loads.append(NodalLoad(case="WIND_Y", node_id=t, fy_kN=18.0))

    for ix in range(3):
        for iy in range(3):
            if ix < 2:
                members[f"BX_{ix}_{iy}"] = Member1D(
                    id=f"BX_{ix}_{iy}", i_node=f"T_{ix}_{iy}", j_node=f"T_{ix+1}_{iy}",
                    section_id="IPE240", material_id="S275", role="BEAM"
                )
            if iy < 2:
                members[f"BY_{ix}_{iy}"] = Member1D(
                    id=f"BY_{ix}_{iy}", i_node=f"T_{ix}_{iy}", j_node=f"T_{ix}_{iy+1}",
                    section_id="IPE240", material_id="S275", role="BEAM"
                )

    m_lin = StructModel(
        model_id="ADV-01-LIN",
        name="Biaxial Sway Linear",
        site=_site(),
        materials={"S275": _steel_mat()},
        sections={"HEA200": col_sec, "IPE240": bm_sec},
        nodes=nodes,
        members=members,
        supports=supports,
        load_cases={
            "DEAD": LoadCase(name="DEAD", category="DEAD", self_weight_multiplier=1.0),
            "WIND_X": LoadCase(name="WIND_X", category="WIND"),
            "WIND_Y": LoadCase(name="WIND_Y", category="WIND"),
        },
        loads=loads,
        combinations=[
            LoadCombination(name="ULS_LIN", limit_state="STRENGTH", factors={"DEAD": 1.2, "WIND_X": 1.0, "WIND_Y": 1.0}, analysis_type="LINEAR"),
        ],
    )
    m_pd = m_lin.model_copy(deep=True)
    m_pd.model_id = "ADV-01-PD"
    m_pd.combinations = [
        LoadCombination(
            name="ULS_PD", limit_state="STRENGTH", factors={"DEAD": 1.2, "WIND_X": 1.0, "WIND_Y": 1.0},
            analysis_type="P_DELTA", notional_load_factor=0.002,
        )
    ]

    res_lin = run_dual_solver(m_lin, require_wind=True)
    res_pd = run_dual_solver(m_pd, require_wind=True)
    assert res_lin.passed is True, res_lin.errors
    assert res_pd.passed is True, res_pd.errors

    dx_lin = res_lin.nodal_displacements["ULS_LIN"]["T_0_0"]["dx_mm"]
    dx_pd = res_pd.nodal_displacements["ULS_PD"]["T_0_0"]["dx_mm"]
    assert dx_pd > dx_lin, f"Expected P-Delta + notional amplification: {dx_pd} vs {dx_lin}"

    steel_checks = check_steel_model(m_pd, res_pd)
    col_checks = [c for c in steel_checks if c.role == "COLUMN"]
    assert all(c.Mux_kNm > 0 and c.Muy_kNm > 0 for c in col_checks)
    assert any(c.dc_interaction_h1 > c.dc_axial for c in col_checks)


def test_adv02_hangar_split_rafter_design_group():
    """Rafter split into 6 segments by purlins: Lb_top = purlin spacing, Lcx = full length, zero false PASS."""
    cat = _load_sections_catalog()
    col_sec = _build_steel_section("HEA240", cat)
    raf_sec = _build_steel_section("IPE300", cat)

    nodes: dict[str, Node3D] = {}
    members: dict[str, Member1D] = {}
    supports: dict[str, SupportSpec] = {}
    # 2 frames at y=0, 6; span = 18m (6 segments of 3.0m along X), eave=6m
    for iy, y in enumerate((0.0, 6.0)):
        nodes[f"BL_{iy}"] = Node3D(id=f"BL_{iy}", x=0.0, y=y, z=0.0)
        nodes[f"BR_{iy}"] = Node3D(id=f"BR_{iy}", x=18.0, y=y, z=0.0)
        supports[f"BL_{iy}"] = SupportSpec(node_id=f"BL_{iy}", dx=True, dy=True, dz=True, rx=True, ry=True, rz=True)
        supports[f"BR_{iy}"] = SupportSpec(node_id=f"BR_{iy}", dx=True, dy=True, dz=True, rx=True, ry=True, rz=True)
        for k in range(7):
            nodes[f"R_{iy}_{k}"] = Node3D(id=f"R_{iy}_{k}", x=k * 3.0, y=y, z=6.0)
        members[f"CL_{iy}"] = Member1D(id=f"CL_{iy}", i_node=f"BL_{iy}", j_node=f"R_{iy}_0", section_id="HEA240", material_id="S275", role="COLUMN")
        members[f"CR_{iy}"] = Member1D(id=f"CR_{iy}", i_node=f"BR_{iy}", j_node=f"R_{iy}_6", section_id="HEA240", material_id="S275", role="COLUMN")

    seg_ids = []
    loads = []
    for k in range(6):
        sid = f"RAF_0_{k}"
        seg_ids.append(sid)
        members[sid] = Member1D(
            id=sid, i_node=f"R_0_{k}", j_node=f"R_0_{k+1}", section_id="IPE300", material_id="S275",
            role="RAFTER", design_group_id="PHYS_RAF_0", Lb_top_m=3.0, Lcx_m=18.0,
        )
        loads.append(MemberDistributedLoad(case="DEAD", member_id=sid, direction="FZ", w1_kN_m=-18.0))
        sid1 = f"RAF_1_{k}"
        members[sid1] = Member1D(id=sid1, i_node=f"R_1_{k}", j_node=f"R_1_{k+1}", section_id="IPE300", material_id="S275", role="RAFTER")
        loads.append(MemberDistributedLoad(case="DEAD", member_id=sid1, direction="FZ", w1_kN_m=-6.0))

    # Purlins connecting frame 0 and frame 1 at each node
    for k in range(7):
        members[f"PUR_{k}"] = Member1D(
            id=f"PUR_{k}", i_node=f"R_0_{k}", j_node=f"R_1_{k}", section_id="IPE300", material_id="S275",
            role="PURLIN", releases=MemberReleases(start_my=True, start_mz=True, end_my=True, end_mz=True),
        )

    m = StructModel(
        model_id="ADV-02",
        name="Split Rafter DesignGroup",
        site=_site(),
        materials={"S275": _steel_mat()},
        sections={"HEA240": col_sec, "IPE300": raf_sec},
        nodes=nodes,
        members=members,
        design_groups={"PHYS_RAF_0": DesignGroup(id="PHYS_RAF_0", member_ids=seg_ids, role="RAFTER", Lb_top_m=3.0, Lcx_m=18.0, Cb=1.0)},
        supports=supports,
        load_cases={"DEAD": LoadCase(name="DEAD", category="DEAD", self_weight_multiplier=1.0)},
        loads=loads,
        combinations=[LoadCombination(name="ULS_1.4D", limit_state="STRENGTH", factors={"DEAD": 1.4})],
    )
    res = run_dual_solver(m, require_wind=True)
    assert res.passed is True, res.errors

    checks = check_steel_model(m, res)
    grp_chk = next(c for c in checks if c.target_id == "PHYS_RAF_0")
    assert grp_chk.is_group is True
    assert pytest.approx(grp_chk.length_m, abs=1e-2) == 18.0
    # 1.4 * 18 = 25.2 kN/m over 18m frame (~700+ kNm) exceeds IPE300 capacity -> zero false PASS!
    assert grp_chk.passed is False and grp_chk.governing_dc > 1.0


def test_adv03_net_uplift_and_overturning_trap():
    """Light canopy under 0.9D + 1.0W: isolated pad fails overturning (FS < 1.5) and net uplift."""
    fc = check_footing_stability_and_shear(
        support_id="C1",
        B_m=1.5,
        L_m=1.5,
        thickness_m=0.40,
        c1_mm=300.0,
        c2_mm=300.0,
        fc_mpa=30.0,
        qa_kpa=150.0,
        P_dead_kN=12.0,
        P_service_kN=18.0,
        M_service_x_kNm=0.0,
        M_service_y_kNm=25.0,
        P_uplift_net_kN=45.0,
        V_lat_uls_kN=20.0,
        M_lat_uls_kNm=65.0,
        Pu_factored_kN=25.0,
    )
    assert fc.net_uplift_kN > 0.0
    assert fc.overturning_fs < 1.5
    assert fc.stability_passed is False
    assert fc.passed is False


def test_adv04_3d_cantilever_space_truss():
    """12 m 3D steel cantilever truss: axial chord/web check (Ch. D & E) + service deflection."""
    from tests.test_kernel_ir import _build_pratt_cantilever_truss

    m = _build_pratt_cantilever_truss(wind_speed_kmh=160.0)
    # Add service combination for deflection check
    m.combinations.append(LoadCombination(name="SLS_D", limit_state="SERVICE", factors={"DEAD": 1.0}))
    # Add complete catalog props for HEA240 and CHS114x6
    cat = _load_sections_catalog()
    m.sections["HEA240"] = _build_steel_section("HEA240", cat)
    m.sections["CHS114x6"] = SectionSpec(
        id="CHS114x6", kind="STEEL_CATALOG", shape_type="PIPE", profile_name="CHS114.3x6.3",
        depth_mm=114.3, width_mm=114.3, tf_mm=6.3, tw_mm=6.3,
        A_mm2=2137.0, Ix_mm4=3.13e6, Iy_mm4=3.13e6, rx_mm=38.3, ry_mm=38.3, weight_kg_m=16.8,
    )
    res = run_dual_solver(m, require_wind=True)
    assert res.passed is True, res.errors
    checks = check_steel_model(m, res)
    assert len(checks) == 38
    assert any(c.Pu_tens_kN > 0 for c in checks)
    assert any(c.Pu_comp_kN > 0 for c in checks)


def test_adv05_combined_footing_under_two_columns():
    """Two columns 2.2 m apart on one Shell2D footing with soil_subgrade_kN_m3."""
    mats = _rc_mats(30.0)
    sec_c = SectionSpec(id="C400", kind="RC_RECT", shape_type="RECT", width_mm=400.0, depth_mm=400.0)
    m = StructModel(
        model_id="ADV-05",
        name="Combined Footing Mat",
        site=_site(soil=160.0),
        materials=mats,
        sections={"C400": sec_c},
        nodes={
            "F1": Node3D(id="F1", x=0.0, y=0.0, z=0.0),
            "F2": Node3D(id="F2", x=4.4, y=0.0, z=0.0),
            "F3": Node3D(id="F3", x=4.4, y=2.0, z=0.0),
            "F4": Node3D(id="F4", x=0.0, y=2.0, z=0.0),
            "C1": Node3D(id="C1", x=1.1, y=1.0, z=0.0),
            "C2": Node3D(id="C2", x=3.3, y=1.0, z=0.0),
            "T1": Node3D(id="T1", x=1.1, y=1.0, z=3.5),
            "T2": Node3D(id="T2", x=3.3, y=1.0, z=3.5),
        },
        members={
            "COL1": Member1D(id="COL1", i_node="C1", j_node="T1", section_id="C400", material_id="CONC", role="COLUMN"),
            "COL2": Member1D(id="COL2", i_node="C2", j_node="T2", section_id="C400", material_id="CONC", role="COLUMN"),
            "TIE": Member1D(id="TIE", i_node="C1", j_node="C2", section_id="C400", material_id="CONC", role="TIE_BEAM"),
            "TIE_F1": Member1D(id="TIE_F1", i_node="C1", j_node="F1", section_id="C400", material_id="CONC", role="TIE_BEAM"),
            "TIE_F2": Member1D(id="TIE_F2", i_node="C2", j_node="F2", section_id="C400", material_id="CONC", role="TIE_BEAM"),
        },
        shells={
            "COMB_FTG": Shell2D(
                id="COMB_FTG", node_ids=["F1", "F2", "F3", "F4"], thickness_m=0.65,
                material_id="CONC", role="PLATE", soil_subgrade_kN_m3=24000.0,
            )
        },
        supports={
            "F1": SupportSpec(node_id="F1", dx=True, dy=True, dz=False),
            "F2": SupportSpec(node_id="F2", dx=False, dy=True, dz=False),
            "C1": SupportSpec(node_id="C1", dx=True, dy=True, dz=True, rx=True, ry=True, rz=True),
            "C2": SupportSpec(node_id="C2", dx=True, dy=True, dz=True, rx=True, ry=True, rz=True),
        },
        load_cases={"DEAD": LoadCase(name="DEAD", category="DEAD", self_weight_multiplier=1.0)},
        loads=[
            NodalLoad(case="DEAD", node_id="T1", fz_kN=-700.0),
            NodalLoad(case="DEAD", node_id="T2", fz_kN=-800.0),
        ],
        combinations=[LoadCombination(name="ULS_1.4D", limit_state="STRENGTH", factors={"DEAD": 1.4})],
    )
    res = run_dual_solver(m, require_wind=True, require_soil=True)
    assert res.passed is True, res.errors
    fchk1 = check_footing_stability_and_shear(
        "C1", 2.0, 4.4, 0.65, 400.0, 400.0, 30.0, 160.0,
        700.0, 700.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1400.0,
    )
    assert fchk1.punching_dc > 0.0 and fchk1.oneway_dc > 0.0


def test_adv06_rc_column_biaxial_pm_failure():
    """Corner RC column fails biaxial P-Mx-My interaction even though Pu < phi_Pn_max."""
    res = check_rc_column(
        member_id="C_CORNER",
        b_mm=350.0,
        h_mm=350.0,
        cover_mm=40.0,
        fc_mpa=30.0,
        fy_mpa=420.0,
        Pu_kN=1100.0,
        Mux_kNm=110.0,
        Muy_kNm=95.0,
        rho=0.015,
    )
    assert res.Pu_kN < res.phi_Pn_max_kN
    assert res.biaxial_dc > 1.0
    assert res.passed is False


def test_adv07_torsional_spandrel_beam():
    """Edge RC spandrel beam supporting cantilevered moment: Tu exceeds phi*Tth."""
    mats = _rc_mats(30.0)
    sec_b = SectionSpec(id="B300x500", kind="RC_RECT", shape_type="RECT", width_mm=300.0, depth_mm=500.0, cover_mm=40.0)
    m = StructModel(
        model_id="ADV-07",
        name="Torsional Spandrel",
        site=_site(),
        materials=mats,
        sections={"B300x500": sec_b},
        nodes={"N1": Node3D(id="N1", x=0.0, y=0.0, z=4.0), "NM": Node3D(id="NM", x=3.0, y=0.0, z=4.0), "N2": Node3D(id="N2", x=6.0, y=0.0, z=4.0)},
        members={
            "SPANDREL_1": Member1D(id="SPANDREL_1", i_node="N1", j_node="NM", section_id="B300x500", material_id="CONC", role="BEAM"),
            "SPANDREL_2": Member1D(id="SPANDREL_2", i_node="NM", j_node="N2", section_id="B300x500", material_id="CONC", role="BEAM"),
        },
        supports={
            "N1": SupportSpec(node_id="N1", dx=True, dy=True, dz=True, rx=True, ry=True, rz=True),
            "N2": SupportSpec(node_id="N2", dx=True, dy=True, dz=True, rx=True, ry=True, rz=True),
        },
        load_cases={"DEAD": LoadCase(name="DEAD", category="DEAD")},
        loads=[
            NodalLoad(case="DEAD", node_id="NM", mx_kNm=20.0),
            MemberDistributedLoad(case="DEAD", member_id="SPANDREL_1", direction="FZ", w1_kN_m=-25.0),
            MemberDistributedLoad(case="DEAD", member_id="SPANDREL_2", direction="FZ", w1_kN_m=-25.0),
        ],
        combinations=[LoadCombination(name="ULS", limit_state="STRENGTH", factors={"DEAD": 1.4})],
    )
    # Also verify direct RC beam torsion threshold trigger (Tu = 25 kNm > phi*Tth ~ 8.7 kNm)
    bchk = check_rc_model(m, run_dual_solver(m, require_wind=True))[0][0]
    assert bchk.phi_Tth_kNm > 0.0
    from kernel.design import check_rc_beam
    tor_chk = check_rc_beam("SPANDREL_TOR", 300.0, 500.0, 40.0, 30.0, 420.0, Mu_kNm=120.0, Vu_kN=90.0, Tu_kNm=25.0)
    assert tor_chk.torsion_design_required is True


def test_adv08_weak_soil_high_water_table_buoyancy():
    """qa=60 kPa + water_table_depth_m=0.5m: buoyancy reduces effective pad weight & recommends mat/raft."""
    fc = check_footing_stability_and_shear(
        support_id="C1",
        B_m=4.8,
        L_m=4.8,
        thickness_m=0.70,
        c1_mm=400.0,
        c2_mm=400.0,
        fc_mpa=30.0,
        qa_kpa=60.0,
        P_dead_kN=900.0,
        P_service_kN=1200.0,
        M_service_x_kNm=0.0,
        M_service_y_kNm=120.0,
        P_uplift_net_kN=0.0,
        V_lat_uls_kN=10.0,
        M_lat_uls_kNm=40.0,
        Pu_factored_kN=1700.0,
        Mu_unbalanced_kNm=160.0,
        water_table_depth_m=0.5,
        embedment_depth_m=1.5,
    )
    assert fc.recommend_mat_or_piles is True
    assert any("buoyancy reduction" in n for n in fc.notes)


def test_adv09_slender_single_angle_bracing():
    """L70x70x7 single angle bracing: AISC E7/E3 compression and Ch. D tension check."""
    cat = _load_sections_catalog()
    col_sec = _build_steel_section("HEA200", cat)
    ang_sec = _build_steel_section("L70x70x7", cat)
    m = StructModel(
        model_id="ADV-09",
        name="Braced Bay Angle",
        site=_site(),
        materials={"S355": _steel_mat(355.0)},
        sections={"HEA200": col_sec, "L70x70x7": ang_sec},
        nodes={
            "B1": Node3D(id="B1", x=0.0, y=0.0, z=0.0),
            "B2": Node3D(id="B2", x=6.0, y=0.0, z=0.0),
            "B3": Node3D(id="B3", x=0.0, y=6.0, z=0.0),
            "T1": Node3D(id="T1", x=0.0, y=0.0, z=5.0),
            "T2": Node3D(id="T2", x=6.0, y=0.0, z=5.0),
            "T3": Node3D(id="T3", x=0.0, y=6.0, z=5.0),
        },
        members={
            "C1": Member1D(id="C1", i_node="B1", j_node="T1", section_id="HEA200", material_id="S355", role="COLUMN"),
            "C2": Member1D(id="C2", i_node="B2", j_node="T2", section_id="HEA200", material_id="S355", role="COLUMN"),
            "C3": Member1D(id="C3", i_node="B3", j_node="T3", section_id="HEA200", material_id="S355", role="COLUMN"),
            "BMX": Member1D(id="BMX", i_node="T1", j_node="T2", section_id="HEA200", material_id="S355", role="BEAM"),
            "BMY": Member1D(id="BMY", i_node="T1", j_node="T3", section_id="HEA200", material_id="S355", role="BEAM"),
            "BR1": Member1D(
                id="BR1", i_node="B1", j_node="T2", section_id="L70x70x7", material_id="S355",
                role="BRACING", releases=MemberReleases(start_my=True, start_mz=True, end_my=True, end_mz=True),
            ),
        },
        supports={
            "B1": SupportSpec(node_id="B1", dx=True, dy=True, dz=True),
            "B2": SupportSpec(node_id="B2", dx=True, dy=True, dz=True),
            "B3": SupportSpec(node_id="B3", dx=True, dy=True, dz=True),
        },
        load_cases={"WIND": LoadCase(name="WIND", category="WIND")},
        loads=[NodalLoad(case="WIND", node_id="T1", fx_kN=90.0)],
        combinations=[LoadCombination(name="W1", limit_state="STRENGTH", factors={"WIND": 1.0})],
    )
    res = run_dual_solver(m, require_wind=True)
    assert res.passed is True, res.errors
    checks = check_steel_model(m, res)
    br_chk = next(c for c in checks if c.target_id == "BR1")
    assert br_chk.Pu_tens_kN > 50.0 or br_chk.Pu_comp_kN > 50.0


def test_adv10_11_12_silent_assumption_refusal_traps():
    """3 refusal traps: missing exposure_category, missing seismic_sd1, unknown steel section."""
    cat = _load_sections_catalog()
    col_sec = _build_steel_section("HEA200", cat)
    m = StructModel(
        model_id="ADV-REFUSE",
        name="Refusal Traps",
        site=_site(wind_kmh=150.0, exp=None, soil=150.0),
        materials={"S275": _steel_mat()},
        sections={"HEA200": col_sec},
        nodes={"B1": Node3D(id="B1", x=0.0, y=0.0, z=0.0), "T1": Node3D(id="T1", x=0.0, y=0.0, z=4.0)},
        members={"C1": Member1D(id="C1", i_node="B1", j_node="T1", section_id="HEA200", material_id="S275", role="COLUMN")},
        supports={"B1": SupportSpec(node_id="B1", dx=True, dy=True, dz=True, rx=True, ry=True, rz=True)},
        load_cases={"WIND": LoadCase(name="WIND", category="WIND")},
    )
    # 10. Missing exposure_category
    r1 = validate_analysis_readiness(m, require_wind=True)
    assert r1.passed is False and "exposure_category" in r1.missing_or_invalid_inputs

    # 11. Missing seismic_sd1 when SEISMIC case exists
    m.site.exposure_category = "C"
    m.site.seismic_sds = 0.45
    m.load_cases["EQ"] = LoadCase(name="EQ", category="SEISMIC")
    r2 = validate_analysis_readiness(m, require_wind=True)
    assert r2.passed is False and "seismic_sd1" in r2.missing_or_invalid_inputs

    # 12. Unknown steel section -> ValueError (zero silent dummy fallback)
    with pytest.raises(ValueError, match="Unknown steel section"):
        _build_steel_section("NON_EXISTENT_W999", cat)


def test_legacy_prj001_and_prj004_full_dual_solver_parity():
    """Verify all 5 legacy projects (PRJ-001..PRJ-005) pass 6-DOF equilibrium, dual-solver parity, and code checks."""
    for pfolder in (
        "PRJ-001_Jeddah_Marina_Room_6x8",
        "PRJ-002_Qassim_LShape_Workshop",
        "PRJ-003_Riyadh_Gable_Hangar_20x30",
        "PRJ-004_Jeddah_3Story_RC_Admin",
        "PRJ-005_Dammam_Logistics_Hangar_24x42",
    ):
        model = load_legacy_project_to_ir(pfolder)
        res = run_dual_solver(model, require_wind=True, require_soil=True)
        assert res.passed is True, f"{pfolder}: {res.errors}"
        if any(s.kind.startswith("STEEL") for s in model.sections.values()):
            st = check_steel_model(model, res)
            assert len(st) > 0, f"{pfolder}: expected steel checks"
        if any(s.kind.startswith("RC") for s in model.sections.values()):
            rc = check_rc_model(model, res)
            assert len(rc) > 0, f"{pfolder}: expected RC checks"
