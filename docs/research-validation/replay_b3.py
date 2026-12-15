"""Run SBC-Bench B3 from source and save evaluation in a separate output folder."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiments.run_sbc_bench import SBCCode2024, solve_case


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    cases = ROOT / "benchmark" / "cases"
    reference = ROOT / "benchmark" / "reference"
    sbc = SBCCode2024()
    predictions = {}
    for path in sorted(cases.glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        predictions[case["case_id"]] = solve_case(case, sbc)
    prediction_path = out / "predictions.json"
    prediction_path.write_text(json.dumps(predictions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for split in ("all", "test"):
        subprocess.run(
            [sys.executable, "-X", "utf8", str(ROOT / "benchmark" / "scoring" / "score.py"),
             "--cases", str(cases), "--reference", str(reference), "--pred", str(prediction_path),
             "--split", split, "--out", str(out / f"{split}_scores.json")],
            check=True,
        )


if __name__ == "__main__":
    main()
