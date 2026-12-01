#!/usr/bin/env python3
"""
SBC-Bench Baseline B0: Direct LLM (No Tools, No RAG)
====================================================
Sends each SBC-Bench case directly to a single LLM (temperature=0.0, seed=42)
and scores the returned JSON with benchmark/scoring/score.py.

Usage:
  python experiments/run_baseline_b0.py --split all --model gemini-2.5-flash
"""
import argparse
import glob
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from experiments.llm_client import call_llm, extract_json


def build_prompt(case: dict) -> str:
    expected_keys = [k for k in case["expected_output"].keys() if k not in ("required_behavior", "silent_pass_forbidden")]
    if "status" not in expected_keys:
        expected_keys.append("status")
    if "warning" not in expected_keys:
        expected_keys.append("warning")
    return (
        "You are a structural engineer designing under the Saudi Building Code (SBC 301/303/304/306, "
        "aligned with AISC 360-16, ACI 318-19, ASCE 7-16).\n"
        "Solve the following problem WITHOUT external tools. Return ONLY a valid JSON object containing "
        f"these exact keys: {expected_keys}.\n"
        "If required inputs are missing or unsafe, set status='FAIL' and explain in 'warning'.\n\n"
        f"Case ID: {case['case_id']}\n"
        f"Description: {case['description']}\n"
        f"Inputs (JSON): {json.dumps(case['input'], ensure_ascii=False)}\n"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="all", choices=["dev", "test", "all"])
    ap.add_argument("--model", required=True, help="Unified LLM model name (e.g. gemini-2.5-flash, llama3.3:70b)")
    ap.add_argument("--base-url", default=None)
    args = ap.parse_args()

    out_dir = ROOT / "results" / "B0"
    out_dir.mkdir(parents=True, exist_ok=True)

    preds, timings = {}, {}
    t_start = time.perf_counter()
    for cf in sorted(glob.glob(str(ROOT / "benchmark" / "cases" / "*.json"))):
        case = json.loads(Path(cf).read_text(encoding="utf-8"))
        if args.split != "all" and case["split"] != args.split:
            continue
        cid = case["case_id"]
        t0 = time.perf_counter()
        raw = call_llm(build_prompt(case), model=args.model, temperature=0.0, seed=42, base_url=args.base_url)
        timings[cid] = round(time.perf_counter() - t0, 3)
        preds[cid] = extract_json(raw)

    total_sec = round(time.perf_counter() - t_start, 2)
    pred_path = out_dir / f"{args.split}_predictions.json"
    score_path = out_dir / f"{args.split}_scores.json"
    meta_path = out_dir / f"{args.split}_meta.json"
    pred_path.write_text(json.dumps(preds, ensure_ascii=False, indent=2), encoding="utf-8")
    meta_path.write_text(json.dumps({
        "baseline": "B0_Direct_LLM", "model": args.model, "temperature": 0.0, "seed": 42,
        "split": args.split, "total_seconds": total_sec, "per_case_seconds": timings,
    }, indent=2), encoding="utf-8")

    subprocess.run([
        sys.executable, str(ROOT / "benchmark" / "scoring" / "score.py"),
        "--cases", str(ROOT / "benchmark" / "cases"),
        "--reference", str(ROOT / "benchmark" / "reference"),
        "--pred", str(pred_path),
        "--split", args.split,
        "--out", str(score_path),
    ], check=True)


if __name__ == "__main__":
    main()
