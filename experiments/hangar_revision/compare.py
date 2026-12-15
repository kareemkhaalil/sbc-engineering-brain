"""Compare gatekeeper, direct checks and revision provenance on identical bundles."""
import argparse
import contextlib
import csv
import importlib.util
import json
import math
from pathlib import Path
import re
import shutil
import sys
import time

from generate import ARTIFACTS, PROJECTS, REVISIONS, ROOT, digest, read, write

STRUCT, FOUNDATION, BOQ, SOLVER, SAP, SAFE = ARTIFACTS
SOURCE_FILES = (*ARTIFACTS, "ideastatica_connections_input.json")
FAULTS = ("clean", "stale", "value", "missing")
STALE_FILES = {"section": SAP, "material": BOQ, "wind": SOLVER}
VALUE_FILES = {"section": BOQ, "material": FOUNDATION, "wind": STRUCT}


def load_gatekeeper():
    engine = ROOT / "engine"
    sys.path.insert(0, str(engine))
    spec = importlib.util.spec_from_file_location("pilot_gatekeeper", engine / "09_qa_gatekeeper.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cost_item(data):
    return next(item for item in data["financial_estimate_sar"]["itemized_direct_costs"]
                if item["description"].startswith("Substructure Reinforced Concrete"))


def cement_code(value):
    text = value.upper().replace("_", " ")
    if re.search(r"\b(?:OPC|TYPE I)\b", text):
        return "OPC"
    if re.search(r"\b(?:SRC|TYPE V)\b", text):
        return "SRC"
    return text.strip()


def direct_checks(project, outputs):
    missing = [{"file": name, "check": "required", "status": "MISSING"}
               for name in ARTIFACTS if not (outputs / name).is_file()]
    if missing:
        return missing
    params = read(project / "design_parameters.json")
    analysis = read(outputs / STRUCT)
    foundation = read(outputs / FOUNDATION)["footing_reinforcement"]
    boq = read(outputs / BOQ)
    model = (outputs / SAP).read_text(encoding="utf-8-sig")
    safe_model = (outputs / SAFE).read_text(encoding="utf-8-sig")
    safe_strength = re.search(r'Material="CONC_C[0-9]+"\s+Fc=([0-9.]+)', safe_model)
    safe_strength_mpa = None
    if safe_strength and 'CurrUnits="KN, m, C"' in safe_model:
        safe_strength_mpa = float(safe_strength.group(1)) / 1000
    grade = re.search(r"\bC\d+\b", cost_item(boq)["description"])
    expected_grade = params["materials"]["concrete_grade"]
    comparisons = [
        (FOUNDATION, "strength_mpa", params["materials"]["fc_prime_mpa"],
         foundation["concrete_compressive_strength_mpa"]),
        (SAFE, "strength_mpa", params["materials"]["fc_prime_mpa"], safe_strength_mpa),
        (FOUNDATION, "cement_type", cement_code(params["materials"]["cement_type"]),
         cement_code(foundation["cement_type"])),
        (BOQ, "concrete_grade", expected_grade, grade.group() if grade else None),
        (BOQ, "steel_base_tonnes", analysis["performance_metrics"]["total_steel_weight_tonnes"],
         boq["quantities_summary"]["structural_steel_base_tonnes"]),
        (STRUCT, "wind_m_s", round(params["environmental_sbc301"]["basic_wind_speed_m_s"], 2),
         analysis["environmental_loads_sbc301"]["basic_wind_speed_m_s"]),
    ]
    assignments = re.findall(r'Frame="([^"]+)"\s+SectionName="([^"]+)"', model)
    for role, prefix in (("columns", "COL_"), ("main_beams", "BM_"), ("purlins", "PUR_")):
        expected = [analysis["optimal_sections"][role]]
        actual = sorted({section for frame, section in assignments if frame.startswith(prefix)})
        comparisons.append((SAP, role, expected, actual))
    return [
        {"file": file, "check": check, "expected": expected, "actual": actual, "status": "DIFFERENT"}
        for file, check, expected, actual in comparisons
        if not (
            math.isclose(expected, actual, abs_tol=0.011, rel_tol=0)
            if isinstance(expected, (int, float)) and isinstance(actual, (int, float))
            else expected == actual
        )
    ]


def build_template(data, city, revision):
    run = data / "runs" / city / revision
    record = read(run / "run.json")
    source = run / "04_Projects" / PROJECTS[city]
    if digest(source / "design_parameters.json") != record["inputs"]["design_parameters.json"]:
        raise RuntimeError(f"Design parameters changed during or after {record['id']}")
    for name in ARTIFACTS:
        if digest(source / "outputs" / name) != record["artifacts"][name]:
            raise RuntimeError(f"Original artifact changed after {record['id']}: {name}")
    template = data / "templates" / city / revision
    template.mkdir(parents=True)
    for name in ("design_parameters.json", "geometry_graph.json"):
        shutil.copy2(source / name, template / name)
    outputs = template / "outputs"
    outputs.mkdir()
    for name in SOURCE_FILES:
        path = source / "outputs" / name
        if path.is_file():
            shutil.copy2(path, outputs / name)
    raw_findings = direct_checks(source, source / "outputs")
    adjustments = []
    # Model the consistent material labels for a control fixture; raw files remain evidence.
    # Cost totals in these controls are inherited and excluded from the experiment.
    for finding in raw_findings:
        if finding["check"] == "concrete_grade":
            bom = read(outputs / BOQ)
            item = cost_item(bom)
            before = item["description"]
            item["description"] = re.sub(r"\bC\d+\b", finding["expected"], before, count=1)
            write(outputs / BOQ, bom)
            adjustments.append(finding | {"fixture_field": "description only; no repricing"})
        if finding["check"] == "cement_type":
            fdn = read(outputs / FOUNDATION)
            fdn["footing_reinforcement"]["cement_type"] = read(template / "design_parameters.json")["materials"]["cement_type"]
            write(outputs / FOUNDATION, fdn)
            adjustments.append(finding | {"fixture_field": "cement label only; no redesign"})
    lineage = {
        name: {"revision": record["id"], "sha256": digest(outputs / name),
               "input_sha256": record["inputs"]["design_parameters.json"],
               "geometry_sha256": digest(source / "geometry_graph.json"),
               "raw_sha256": record["artifacts"][name],
               "origin": "control-normalization" if any(a["file"] == name for a in adjustments)
                         else "fresh-engine-output"}
        for name in ARTIFACTS if (outputs / name).is_file()
    }
    write(template / "lineage.json", lineage)
    write(template / "fixture.json", {"raw_findings": raw_findings, "adjustments": adjustments})
    return template


def add_fault(project, template, baseline, revision, fault):
    outputs = project / "outputs"
    current = read(template / "lineage.json")
    reference = {name: row["revision"] for name, row in current.items()}
    change = None
    if fault == "stale":
        file = STALE_FILES[revision]
        shutil.copy2(baseline / "outputs" / file, outputs / file)
        current[file] = read(baseline / "lineage.json")[file]
        change = file
    elif fault == "value":
        file = VALUE_FILES[revision]
        data = read(outputs / file)
        if revision == "section":
            data["quantities_summary"]["structural_steel_base_tonnes"] += 1.25
        elif revision == "material":
            data["footing_reinforcement"]["concrete_compressive_strength_mpa"] += 5
        else:
            data["environmental_loads_sbc301"]["basic_wind_speed_m_s"] += 2.5
        write(outputs / file, data)
        change = file
    elif fault == "missing":
        (outputs / SOLVER).unlink()
        current.pop(SOLVER, None)
        change = SOLVER
    write(project / "lineage.json", current)
    write(project / "delivery_manifest.json", reference)
    return change


def revision_checks(project, outputs):
    manifests = read(project / "delivery_manifest.json")
    sources = read(project / "lineage.json")
    current_input = digest(project / "design_parameters.json")
    current_geometry = digest(project / "geometry_graph.json")
    issues = []
    for name in ARTIFACTS:
        path = outputs / name
        if not path.is_file():
            continue
        evidence = sources.get(name)
        if evidence is None:
            issues.append({"file": name, "check": "source evidence", "status": "MISSING"})
            continue
        for field, expected, actual in (
            ("revision", manifests.get(name), evidence["revision"]),
            ("source_input", current_input, evidence["input_sha256"]),
            ("source_geometry", current_geometry, evidence["geometry_sha256"]),
            ("content_hash", evidence["sha256"], digest(path)),
        ):
            if expected != actual:
                issues.append({"file": name, "check": field, "status": "DIFFERENT",
                               "expected": expected, "actual": actual})
    return issues


def measure(module, root, project_id, project, log):
    outputs = project / "outputs"
    module.VAULT_ROOT = root
    module.PROJECTS_DIR = project.parent
    started = time.perf_counter()
    with log.open("w", encoding="utf-8") as stream, contextlib.redirect_stdout(stream):
        try:
            status = module.run_qa_gatekeeper(project_id)["overall_status"]
        except SystemExit:
            qa_result = outputs / "qa_gatekeeper_report.json"
            status = read(qa_result)["overall_status"] if qa_result.exists() else "ERROR"
    qa_time = time.perf_counter() - started
    started = time.perf_counter()
    direct = direct_checks(project, outputs)
    direct_time = time.perf_counter() - started
    started = time.perf_counter()
    checks = revision_checks(project, outputs)
    return {
        "qa": status, "direct": direct, "revision": checks,
        "milliseconds": {"qa": 1000 * qa_time, "direct_extra": 1000 * direct_time,
                         "revision_extra": 1000 * (time.perf_counter() - started)},
    }


def summarize(data, rows):
    results = {}
    for key in ("qa_flag", "direct_flag", "revision_flag"):
        runs = {"fault_detected": 0, "fault_missed": 0, "clean_alert": 0, "clean_pass": 0}
        for row in rows:
            if row["fault"] == "clean":
                runs["clean_alert" if row[key] else "clean_pass"] += 1
            else:
                runs["fault_detected" if row[key] else "fault_missed"] += 1
        results[key] = runs
    write(data / "comparison_summary.json", results)
    print(json.dumps(results, indent=2))
    csv_rows = [{key: row[key] for key in
                 ("case", "city", "revision_type", "fault", "expected_affected_file",
                  "qa", "qa_flag", "direct_flag", "revision_flag",
                  "direct_identified_file", "revision_identified_file")} for row in rows]
    with (data / "comparison.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(csv_rows[0]))
        writer.writeheader()
        writer.writerows(csv_rows)



def verify_variants(data, records):
    indexed = {(row["city"], row["revision"]): row for row in records}
    rows = []
    for city in PROJECTS:
        old = indexed[city, "r0"]
        section = indexed[city, "section"]
        wind = indexed[city, "wind"]
        material = indexed[city, "material"]
        old_section = old["sections"]["purlins"]
        new_section = section["sections"]["purlins"]
        old_wind = old["wind"]["qz_kpa"]
        new_wind = wind["wind"]["qz_kpa"]
        foundation = data / "runs" / city / "material" / "04_Projects" / PROJECTS[city] / "outputs" / FOUNDATION
        old_grade, expected_grade = material["changes"]["foundation_strength_mpa"]
        actual_grade = read(foundation)["footing_reinforcement"]["concrete_compressive_strength_mpa"]
        row = {
            "city": city, "purlin": [old_section, new_section], "qz_kpa": [old_wind, new_wind],
            "foundation_mpa": [old_grade, actual_grade],
            "purlin_changed": old_section != new_section,
            "wind_pressure_increased": new_wind > old_wind,
            "expected_material_strength": actual_grade == expected_grade and old_grade != actual_grade,
        }
        rows.append(row)
    write(data / "generation_validation.json", rows)
    if not all(row["purlin_changed"] and row["wind_pressure_increased"] and row["expected_material_strength"]
               for row in rows):
        raise SystemExit("One or more input revisions did not reach the expected output. See generation_validation.json.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = args.output.resolve()
    module = load_gatekeeper()
    records = read(data / ("runs-" + "-".join(REVISIONS) + ".json"))
    for record in records:
        if any(name not in record["artifacts"] for name in ARTIFACTS):
            raise SystemExit(f"Incomplete generation: {record['id']}")
    verify_variants(data, records)
    expectations = [
        (city, revision, fault) for city in PROJECTS for revision in REVISIONS[1:] for fault in FAULTS
    ]
    write(data / "case_protocol.json", [
        {"city": city, "revision": revision, "fault": fault,
         "expected": "PASS" if fault == "clean" else "FLAG",
         "expected_file": {"clean": None, "stale": STALE_FILES[revision],
                           "value": VALUE_FILES[revision], "missing": SOLVER}[fault]}
        for city, revision, fault in expectations
    ])
    for city in PROJECTS:
        for revision in REVISIONS:
            build_template(data, city, revision)
    rows = []
    for city, revision, fault in expectations:
        case = f"{city}-{revision}-{fault}"
        root = data / "bundles" / case
        project = root / "04_Projects" / PROJECTS[city]
        template = data / "templates" / city / revision
        shutil.copytree(template, project)
        changed_file = add_fault(project, template, data / "templates" / city / "r0", revision, fault)
        first = measure(module, root, PROJECTS[city], project, root / "qa.log")
        second = measure(module, root, PROJECTS[city], project, root / "qa-repeat.log")
        for key in ("qa", "direct", "revision"):
            if first[key] != second[key]:
                raise RuntimeError(f"Nonreproducible result: {case} {key}")
        qa_flag = first["qa"] != "PASS"
        direct_flag = qa_flag or bool(first["direct"])
        rows.append({
            "case": case, "city": city, "revision_type": revision, "fault": fault,
            "expected_affected_file": changed_file or "",
            "qa_flag": qa_flag, "direct_flag": direct_flag,
            "revision_flag": direct_flag or bool(first["revision"]),
            "direct_identified_file": any(issue["file"] == changed_file for issue in first["direct"]),
            "revision_identified_file": any(issue["file"] == changed_file for issue in first["direct"] + first["revision"]),
            **first,
        })
    write(data / "comparison_raw.json", rows)
    summarize(data, rows)


if __name__ == "__main__":
    main()
