"""Run current engine from clean per-variant sandboxes for the hangar pilot."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
PROJECTS = {
    "riyadh": "PRJ-003_Riyadh_Gable_Hangar_20x30",
    "dammam": "PRJ-005_Dammam_Logistics_Hangar_24x42",
}
REVISIONS = ("r0", "section", "material", "wind")
ARTIFACTS = (
    "structural_results.json", "foundation_and_connections.json",
    "boq_and_cost_estimate.json", "opensees_comparison.json",
    "sap2000_model.s2k", "safe_foundation_model.f2k",
)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stage_inputs(project_dir, input_root, city, revision):
    source = ROOT / "04_Projects" / PROJECTS[city]
    geometry = "input_architectural_plan.dxf" if city == "riyadh" else "geometry_graph.json"
    path = source / geometry
    if not path.is_file() and city == "riyadh":
        path = input_root / "04_Projects" / PROJECTS[city] / geometry
    shutil.copy2(path, project_dir / geometry)
    params = read(source / "design_parameters.json")
    changes = {}
    if revision == "section":
        material = params["materials"]
        changes["purlin_type"] = [material["purlin_type"], "hot_rolled"]
        material["purlin_type"] = "hot_rolled"
    elif revision == "material":
        material = params["materials"]
        previous = material["fc_prime_mpa"]
        strength = 35 if previous == 30 else 30
        changes["foundation_strength_mpa"] = [previous, strength]
        material["fc_prime_mpa"] = strength
        material["concrete_grade"] = f"C{strength}"
    elif revision == "wind":
        wind = params["environmental_sbc301"]
        previous = wind["basic_wind_speed_km_h"]
        speed = round(previous * 1.10, 4)
        changes["wind_km_h"] = [previous, speed]
        wind["basic_wind_speed_km_h"] = speed
        wind["basic_wind_speed_m_s"] = round(speed / 3.6, 6)
    write(project_dir / "design_parameters.json", params)
    return changes, {geometry: digest(project_dir / geometry),
                     "design_parameters.json": digest(project_dir / "design_parameters.json")}


def execute(args, city, revision):
    run = args.output / "runs" / city / revision
    run.mkdir(parents=True)
    project = run / "04_Projects" / PROJECTS[city]
    project.mkdir(parents=True)
    (project / "outputs").mkdir()
    shutil.copytree(ROOT / "engine", run / "engine",
                    ignore=shutil.ignore_patterns(".venv*", "__pycache__", ".pytest_cache"))
    shutil.copytree(ROOT / "02_Extracted_Knowledge", run / "02_Extracted_Knowledge")
    shutil.copytree(ROOT / "config", run / "config")
    changes, inputs = stage_inputs(project, args.input_root, city, revision)
    launcher = (
        "import sys; sys.path.insert(0, 'engine'); import run_project as runner; "
        "runner.OPS_EXEC = sys.argv[1]; runner.PY_EXEC = sys.executable; "
        "runner.orchestrate_project(sys.argv[2])"
    )
    context = os.environ | {
        "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1",
        "MPLBACKEND": "Agg", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1",
    }
    started = time.perf_counter()
    with (run / "pipeline.log").open("w", encoding="utf-8") as log:
        process = subprocess.run(
            [args.python, "-u", "-c", launcher, str(args.opensees), PROJECTS[city]],
            cwd=run, env=context, stdout=log, stderr=subprocess.STDOUT,
        )
    outputs = project / "outputs"
    structural = outputs / "structural_results.json"
    results = read(structural) if structural.exists() else {}
    solver = outputs / "opensees_comparison.json"
    report = outputs / "qa_gatekeeper_report.json"
    proof = {
        "id": f"{city}-{revision}", "city": city, "revision": revision,
        "inputs": inputs, "changes": changes,
        "engine_base": subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True
        ).strip(),
        "elapsed_s": round(time.perf_counter() - started, 2),
        "returncode": process.returncode,
        "optimizer_passed": any(row["passed"] for row in results.get("optimizer_iteration_log", [])),
        "sections": results.get("optimal_sections"),
        "wind": results.get("environmental_loads_sbc301"),
        "opensees": read(solver)["status"] if solver.exists() else None,
        "qa": read(report)["overall_status"] if report.exists() else None,
        "artifacts": {name: digest(outputs / name) for name in ARTIFACTS if (outputs / name).is_file()},
    }
    write(run / "run.json", proof)
    print(f"{city} {revision}: {proof['elapsed_s']}s / exit {process.returncode} / "
          f"optimizer {proof['optimizer_passed']} / OpenSees {proof['opensees']} / "
          f"QA {proof['qa']}", flush=True)
    return proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=ROOT, help="Source for the local Riyadh DXF")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--python", type=Path, default=Path(sys.executable))
    parser.add_argument("--opensees", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--revisions", choices=REVISIONS, nargs="+", default=REVISIONS)
    parser.add_argument("--compare", action="store_true", help="Run the full comparison after generation")
    args = parser.parse_args()
    if args.compare and tuple(args.revisions) != REVISIONS:
        parser.error("--compare requires the full revision matrix")
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    environments = {}
    packages = ((args.python, "Pynite,ezdxf,numpy", ("PyNiteFEA", "ezdxf", "numpy")),
                (args.opensees, "openseespy.opensees", ("openseespy",)))
    for command, imports, names in packages:
        probe = (f"import sys, {imports}; from importlib.metadata import version; "
                 f"print(sys.version); print({names!r}); print([version(n) for n in {names!r}])")
        environments[str(command)] = subprocess.check_output([command, "-c", probe], text=True).strip()
        print(environments[str(command)])
    write(args.output / "environment.json", environments)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        tasks = [pool.submit(execute, args, city, rev) for rev in args.revisions for city in PROJECTS]
        records = [task.result() for task in tasks]
    write(args.output / ("runs-" + "-".join(args.revisions) + ".json"), records)
    if args.compare:
        for script in ("compare.py", "report.py"):
            result = subprocess.run([args.python, "-X", "utf8", str(Path(__file__).with_name(script)), str(args.output)], check=False)
            if result.returncode:
                return result.returncode
        return 0
    return int(any(row["returncode"] for row in records))


if __name__ == "__main__":
    sys.exit(main())
