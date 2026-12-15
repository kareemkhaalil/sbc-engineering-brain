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


from benchmark.fixtures import _build_pratt_cantilever_truss  # noqa: E402,F401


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
