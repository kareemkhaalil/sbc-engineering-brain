"""Focused tests for inputs, provenance and controlled changes in the pilot."""
import shutil

from compare import add_fault, cement_code, revision_checks, SOLVER
from generate import ARTIFACTS, digest, write


def make_run(path, revision, speed):
    outputs = path / "outputs"
    outputs.mkdir(parents=True)
    write(path / "design_parameters.json", {"wind_km_h": speed})
    write(path / "geometry_graph.json", {"nodes": [1, 2]})
    for name in ARTIFACTS:
        (outputs / name).write_text("same checked content", encoding="utf-8")
    write(path / "lineage.json", {
        name: {
            "revision": revision,
            "sha256": digest(outputs / name),
            "input_sha256": digest(path / "design_parameters.json"),
            "geometry_sha256": digest(path / "geometry_graph.json"),
        } for name in ARTIFACTS
    })
    return path


def test_fresh_evidence_is_consistent(tmp_path):
    template = make_run(tmp_path / "current", "city-wind", 183)
    bundle = tmp_path / "bundle"
    shutil.copytree(template, bundle)
    add_fault(bundle, template, template, "wind", "clean")
    assert revision_checks(bundle, bundle / "outputs") == []


def test_stale_same_content_is_caught_without_a_hash_mismatch(tmp_path):
    baseline = make_run(tmp_path / "old", "city-r0", 166)
    template = make_run(tmp_path / "new", "city-wind", 183)
    bundle = tmp_path / "bundle"
    shutil.copytree(template, bundle)
    assert add_fault(bundle, template, baseline, "wind", "stale") == SOLVER
    issues = revision_checks(bundle, bundle / "outputs")
    assert {(item["file"], item["check"]) for item in issues} == {
        (SOLVER, "revision"), (SOLVER, "source_input"),
    }


def test_changed_geometry_is_caught_even_if_revision_labels_are_current(tmp_path):
    template = make_run(tmp_path / "template", "city-section", 166)
    bundle = tmp_path / "bundle"
    shutil.copytree(template, bundle)
    add_fault(bundle, template, template, "section", "clean")
    write(bundle / "geometry_graph.json", {"nodes": [1, 2, 3]})
    checks = revision_checks(bundle, bundle / "outputs")
    assert {(item["file"], item["check"]) for item in checks} == {
        (name, "source_geometry") for name in ARTIFACTS
    }


def test_equivalent_cement_labels_compare_by_type():
    assert cement_code("SRC_Type_V") == cement_code("Type V / Sulfate Resistant Cement")
    assert cement_code("Type I / Ordinary Portland Cement (OPC)") == "OPC"
