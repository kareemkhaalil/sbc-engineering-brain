#!/usr/bin/env python3
"""Reproducibly build experiments/sbc_bench_kaggle_bundle.zip from benchmark/ and experiments/."""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
bundle_path = ROOT / "experiments" / "sbc_bench_kaggle_bundle.zip"
include_dirs = [
    ROOT / "benchmark" / "cases",
    ROOT / "benchmark" / "reference",
    ROOT / "benchmark" / "rag_corpus",
]
include_files = [
    ROOT / "benchmark" / "splits.json",
    ROOT / "benchmark" / "scoring" / "score.py",
    ROOT / "experiments" / "llm_client.py",
    ROOT / "experiments" / "run_baseline_b0.py",
    ROOT / "experiments" / "run_baseline_b1_rag.py",
]

with zipfile.ZipFile(bundle_path, "w", zipfile.ZIP_DEFLATED) as z:
    for d in include_dirs:
        for f in sorted(d.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(ROOT))
    for f in include_files:
        z.write(f, f.relative_to(ROOT))

print(f"Built {bundle_path} ({bundle_path.stat().st_size} bytes)")
