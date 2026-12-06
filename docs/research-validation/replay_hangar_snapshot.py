"""Re-evaluate the saved eight engine runs without running the solvers again."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

ARCHIVE = Path(__file__).resolve().parent / "02-hangar"
ROOT = ARCHIVE.parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    output = parser.parse_args().out.resolve()
    output.mkdir(parents=True)
    index = "runs-r0-section-material-wind.json"
    shutil.copyfile(ARCHIVE / index, output / index)
    records = json.loads((ARCHIVE / index).read_text(encoding="utf-8"))
    for record in records:
        source = ARCHIVE / "runs" / record["city"] / record["revision"]
        params = json.loads((source / "design_parameters.json").read_text(encoding="utf-8"))
        run = output / "runs" / record["city"] / record["revision"]
        project = run / "04_Projects" / params["project_id"]
        project.mkdir(parents=True)
        for name in ("design_parameters.json", "geometry_graph.json"):
            shutil.copyfile(source / name, project / name)
        shutil.copyfile(source / "run.json", run / "run.json")
        shutil.copytree(source / "outputs", project / "outputs")
    for name in ("compare.py", "report.py"):
        path = ROOT / "experiments" / "hangar_revision" / name
        subprocess.run([sys.executable, "-X", "utf8", str(path), str(output)], check=True)


if __name__ == "__main__":
    main()
