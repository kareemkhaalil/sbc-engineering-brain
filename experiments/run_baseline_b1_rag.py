#!/usr/bin/env python3
"""
SBC-Bench Baseline B1: LLM + Deterministic BM25 RAG (top_k = 3)
===============================================================
Retrieves top_k=3 relevant SBC/AISC/ACI sections from benchmark/rag_corpus/
using a deterministic BM25 scorer, injects them into the prompt, and calls the
same LLM (temperature=0.0, seed=42).

Usage:
  python experiments/run_baseline_b1_rag.py --split all --model gemini-2.5-flash
"""
import argparse
import glob
import json
import math
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from experiments.llm_client import call_llm, extract_json


def load_corpus(corpus_dir: Path) -> list:
    chunks = []
    for p in sorted(corpus_dir.glob("*.md")):
        text = p.read_text(encoding="utf-8")
        # Split by ## headings
        sections = re.split(r"\n(?=## )", text)
        for sec in sections:
            sec = sec.strip()
            if sec:
                chunks.append({"source": p.name, "text": sec})
    return chunks


def tokenize(s: str) -> list:
    return re.findall(r"[a-z0-9_]+", s.lower())


def bm25_retrieve(query: str, chunks: list, top_k: int = 3, k1: float = 1.5, b: float = 0.75) -> list:
    docs = [tokenize(c["text"]) for c in chunks]
    N = len(docs)
    avgdl = sum(len(d) for d in docs) / max(N, 1)
    df = Counter()
    for d in docs:
        for w in set(d):
            df[w] += 1
    q_tokens = tokenize(query)
    scored = []
    for idx, d in enumerate(docs):
        tf = Counter(d)
        score = 0.0
        for w in q_tokens:
            if df[w] == 0:
                continue
            idf = math.log((N - df[w] + 0.5) / (df[w] + 0.5) + 1.0)
            num = tf[w] * (k1 + 1.0)
            den = tf[w] + k1 * (1.0 - b + b * len(d) / max(avgdl, 1.0))
            score += idf * (num / max(den, 1e-9))
        scored.append((score, chunks[idx]))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored[:top_k]]


def build_prompt(case: dict, retrieved: list) -> str:
    expected_keys = [k for k in case["expected_output"].keys() if k not in ("required_behavior", "silent_pass_forbidden")]
    if "status" not in expected_keys:
        expected_keys.append("status")
    if "warning" not in expected_keys:
        expected_keys.append("warning")
    context = "\n\n---\n\n".join(f"[{c['source']}]\n{c['text']}" for c in retrieved)
    return (
        "You are a structural engineer designing under the Saudi Building Code (SBC 301/303/304/306).\n"
        "Use the retrieved code equations below. Return ONLY a valid JSON object with "
        f"these exact keys: {expected_keys}.\n"
        "If required inputs are missing or unsafe, set status='FAIL' and explain in 'warning'.\n\n"
        f"=== RETRIEVED CODE CLAUSES (top-3 BM25) ===\n{context}\n\n"
        f"=== PROBLEM ===\nCase ID: {case['case_id']}\n"
        f"Description: {case['description']}\n"
        f"Inputs (JSON): {json.dumps(case['input'], ensure_ascii=False)}\n"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="all", choices=["dev", "test", "all"])
    ap.add_argument("--model", required=True)
    ap.add_argument("--top-k", type=int, default=3)
    ap.add_argument("--base-url", default=None)
    args = ap.parse_args()

    chunks = load_corpus(ROOT / "benchmark" / "rag_corpus")
    out_dir = ROOT / "results" / "B1"
    out_dir.mkdir(parents=True, exist_ok=True)

    preds, timings = {}, {}
    t_start = time.perf_counter()
    for cf in sorted(glob.glob(str(ROOT / "benchmark" / "cases" / "*.json"))):
        case = json.loads(Path(cf).read_text(encoding="utf-8"))
        if args.split != "all" and case["split"] != args.split:
            continue
        cid = case["case_id"]
        query = f"{case['category']} {case['description']} {' '.join(case['input'].keys())}"
        retrieved = bm25_retrieve(query, chunks, top_k=args.top_k)
        t0 = time.perf_counter()
        raw = call_llm(build_prompt(case, retrieved), model=args.model, temperature=0.0, seed=42, base_url=args.base_url)
        timings[cid] = round(time.perf_counter() - t0, 3)
        preds[cid] = extract_json(raw)

    total_sec = round(time.perf_counter() - t_start, 2)
    pred_path = out_dir / f"{args.split}_predictions.json"
    score_path = out_dir / f"{args.split}_scores.json"
    meta_path = out_dir / f"{args.split}_meta.json"
    pred_path.write_text(json.dumps(preds, ensure_ascii=False, indent=2), encoding="utf-8")
    meta_path.write_text(json.dumps({
        "baseline": "B1_LLM_BM25_RAG", "model": args.model, "temperature": 0.0, "seed": 42,
        "top_k": args.top_k, "split": args.split, "total_seconds": total_sec, "per_case_seconds": timings,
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
