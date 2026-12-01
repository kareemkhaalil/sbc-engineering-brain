#!/usr/bin/env python3
"""
M5 Determinism & Reproducibility Check
======================================
Runs 3 consecutive identical passes on a 10-case stratified sample (L1/L2/L3)
to measure exact run-to-run agreement (M5).
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.codes.sbc_2024 import SBCCode2024
from experiments.run_sbc_bench import solve_case

SAMPLE_10 = [
    "L1_beam_flexure_001",
    "L1_beam_flexure_004",
    "L1_column_compression_001",
    "L1_wind_pressure_004",
    "L2_steel_beam_full_002",
    "L2_footing_full_003",
    "L2_rc_beam_full_002",
    "L3_steel_gable_12col",
    "L3_rc_3story_12col",
    "L3_edge_missing_wind",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    args = ap.parse_args()

    sbc = SBCCode2024()
    cases = {
        cid: json.loads((ROOT / "benchmark" / "cases" / f"{cid}.json").read_text(encoding="utf-8"))
        for cid in SAMPLE_10
    }

    b3_runs = []
    t0 = time.perf_counter()
    for r in range(args.runs):
        b3_runs.append({cid: solve_case(cases[cid], sbc) for cid in SAMPLE_10})
    elapsed = round(time.perf_counter() - t0, 3)

    exact_matches = 0
    for cid in SAMPLE_10:
        first = json.dumps(b3_runs[0][cid], sort_keys=True)
        if all(json.dumps(b3_runs[i][cid], sort_keys=True) == first for i in range(1, args.runs)):
            exact_matches += 1

    m5_rate = round(exact_matches / len(SAMPLE_10), 4)
    out = {
        "runs": args.runs,
        "sample_size": len(SAMPLE_10),
        "sample_cases": SAMPLE_10,
        "B3": {
            "exact_matches": exact_matches,
            "m5_agreement_rate": m5_rate,
            "total_seconds_for_3_runs": elapsed,
            "avg_seconds_per_case": round(elapsed / (args.runs * len(SAMPLE_10)), 4),
        },
    }
    out_path = ROOT / "results" / "m5_determinism_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"M5 Determinism (B3, {args.runs} runs x {len(SAMPLE_10)} cases): {m5_rate*100:.1f}% ({exact_matches}/{len(SAMPLE_10)}) in {elapsed}s")


if __name__ == "__main__":
    main()
