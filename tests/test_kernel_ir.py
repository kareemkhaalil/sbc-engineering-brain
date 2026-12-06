"""Tests for Canonical Structural IR, Validators, ModelStore, and Legacy Adapters."""

from __future__ import annotations

from pathlib import Path
import pytest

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


def test_scratch_cantilever_truss_and_store_versioning():
    model = _build_pratt_cantilever_truss()
    topo = validate_topology(model)
    assert topo.passed is True, topo.errors
    assert len(model.nodes) == 20
    assert len(model.members) == 38
    assert model.bounding_box_m() == {"min": [0.0, 0.0, 0.0], "max": [12.0, 4.0, 1.5]}
    assert pytest.approx(model.member_length_m("T1_DIAG0"), rel=1e-4) == (3.0**2 + 1.5**2) ** 0.5

    store = ModelStore()
    v1 = store.create(model, note="initial cantilever")
    assert v1.version == 1

    # Commit v2 with an added tip load
    v1_edit = store.get(model.model_id)
    v1_edit.loads.append(NodalLoad(case="WIND", node_id="T1_B4", fy_kN=5.0))
    v2 = store.commit(v1_edit, note="added lateral wind tip load")
    assert v2.version == 2
    assert len(v2.loads) == 4
    assert len(store.get(model.model_id, version=1).loads) == 3

    # Rollback to v1 -> produces v3 matching v1
    v3 = store.rollback(model.model_id, target_version=1, note="revert to v1")
    assert v3.version == 3
    assert len(v3.loads) == len(v1.loads)

    hist = store.history(model.model_id)
    assert len(hist) == 3
    assert [h["version"] for h in hist] == [1, 2, 3]

    summary = store.summary(model.model_id)
    assert summary["topology_valid"] is True
    assert summary["counts"]["members_by_role"]["CHORD"] == 16
    assert summary["counts"]["members_by_role"]["WEB"] == 18
    assert summary["counts"]["members_by_role"]["TIE_BEAM"] == 4


def test_topology_error_detection():
    base = _build_pratt_cantilever_truss()

    # 1. Zero-length member
    m_zero = base.model_copy(deep=True)
    m_zero.nodes["DUP"] = Node3D(id="DUP", x=0.0, y=0.0, z=0.0)
    m_zero.members["ZERO"] = Member1D(
        id="ZERO", i_node="T1_B0", j_node="DUP", section_id="HEA240", material_id="S355"
    )
    rep_zero = validate_topology(m_zero)
    assert rep_zero.passed is False
    assert any("zero-length" in e for e in rep_zero.errors)

    # 2. Dangling node reference
    m_dang = base.model_copy(deep=True)
    m_dang.members["BAD"] = Member1D(
        id="BAD", i_node="T1_B0", j_node="NO_SUCH_NODE", section_id="HEA240", material_id="S355"
    )
    rep_dang = validate_topology(m_dang)
    assert rep_dang.passed is False
    assert any("dangling j_node" in e for e in rep_dang.errors)

    # 3. Missing supports
    m_nosup = base.model_copy(deep=True)
    m_nosup.supports.clear()
    rep_nosup = validate_topology(m_nosup)
    assert rep_nosup.passed is False
    assert any("No supports" in e for e in rep_nosup.errors)

    # 4. Invalid shell (< 3 distinct nodes and <= 0 thickness)
    m_shell = base.model_copy(deep=True)
    m_shell.shells["BAD_SH"] = Shell2D(
        id="BAD_SH", node_ids=["T1_B0", "T1_B0", "T1_B1"], thickness_m=0.0, material_id="S355"
    )
    rep_shell = validate_topology(m_shell)
    assert rep_shell.passed is False
    assert any("thickness_m" in e for e in rep_shell.errors)
    assert any(">= 3 distinct nodes" in e for e in rep_shell.errors)


def test_no_silent_assumptions_guard():
    model = _build_pratt_cantilever_truss(wind_speed_kmh=None)
    rep_wind = validate_analysis_readiness(model, require_wind=True)
    assert rep_wind.passed is False
    assert "wind_speed_kmh" in rep_wind.missing_or_invalid_inputs

    model_no_soil = _build_pratt_cantilever_truss(wind_speed_kmh=150.0)
    model_no_soil.site.soil_bearing_kpa = None
    rep_soil = validate_analysis_readiness(model_no_soil, require_wind=True, require_soil=True)
    assert rep_soil.passed is False
    assert "soil_bearing_kpa" in rep_soil.missing_or_invalid_inputs


def test_model_store_disk_persistence_roundtrip(tmp_path: Path):
    store1 = ModelStore(storage_dir=tmp_path / "sessions")
    model = _build_pratt_cantilever_truss()
    v1 = store1.create(model, note="disk v1")
    v1.name = "Updated Canopy Name"
    store1.commit(v1, note="disk v2")

    # Reload in a fresh ModelStore instance
    store2 = ModelStore(storage_dir=tmp_path / "sessions")
    reloaded = store2.get(model.model_id)
    assert reloaded.version == 2
    assert reloaded.name == "Updated Canopy Name"
    assert len(store2.history(model.model_id)) == 2
    assert len(store2.list_models()) == 1


@pytest.mark.parametrize(
    ("project_folder", "expected_cols"),
    [
        ("PRJ-001_Jeddah_Marina_Room_6x8", 4),
        ("PRJ-002_Qassim_LShape_Workshop", 8),
        ("PRJ-003_Riyadh_Gable_Hangar_20x30", 12),
        ("PRJ-004_Jeddah_3Story_RC_Admin", 36),
        ("PRJ-005_Dammam_Logistics_Hangar_24x42", 16),
    ],
)
def test_legacy_adapters_all_5_projects(project_folder: str, expected_cols: int):
    model = load_legacy_project_to_ir(project_folder)
    topo = validate_topology(model)
    assert topo.passed is True, f"{project_folder} topology errors: {topo.errors}"

    ready = validate_analysis_readiness(model, require_wind=True, require_soil=True)
    assert ready.passed is True, f"{project_folder} readiness errors: {ready.errors}"

    col_count = sum(1 for m in model.members.values() if m.role == "COLUMN")
    assert col_count == expected_cols, f"{project_folder}: expected {expected_cols} cols, got {col_count}"
