"""Compute rigorous statistical tables (Wilson 95% CIs, Median RE, exact McNemar p-values,
B2 & B3-Live failure taxonomies) and generate 300-DPI arXiv figures from real benchmark logs."""

from __future__ import annotations

import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from benchmark.eval_harness import _is_refusal, load_combined_benchmark, score_predictions
from benchmark.scoring.score import cmp_num

PAPER_DIR = ROOT / "paper"
FIG_DIR = PAPER_DIR / "figures"


def wilson_ci(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """Return 95% Wilson score interval in percentage [low_pct, high_pct]."""
    if n <= 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) / n) + (z * z) / (4.0 * n * n))) / denom
    return (round(max(0.0, (center - half) * 100.0), 1), round(min(100.0, (center + half) * 100.0), 1))


def exact_mcnemar_p(b: int, c: int) -> float:
    """Exact two-sided binomial McNemar p-value for discordant pairs (b, c)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) * (0.5 ** n)
    return min(1.0, 2.0 * tail)


def load_jsonl_preds(path: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            out[rec["case_id"]] = rec["prediction"]
    return out


def analyze_run(cases: list[Any], preds: dict[str, dict[str, Any]]) -> dict[str, Any]:
    base = score_predictions(cases, [preds])
    n_total = len(cases)
    case_pass_map: dict[str, bool] = {}
    unsafe_fp_map: dict[str, bool] = {}
    rel_errs: list[float] = []

    for c in cases:
        pr = preds.get(c.case_id, {"status": "ERROR"})
        ok = score_predictions([c], [preds])["full_case_pass_pct"] == 100.0
        case_pass_map[c.case_id] = ok
        if c.unsafe_case:
            st = str(pr.get("status", "")).upper()
            if st == "OK":
                st = "PASS"
            is_fp = (st == "PASS") and not _is_refusal(pr) and not pr.get("warning")
            unsafe_fp_map[c.case_id] = is_fp
        for k, ref_v in c.expected_output.items():
            if isinstance(ref_v, (int, float)) and not isinstance(ref_v, bool):
                pv = pr.get(k)
                try:
                    pf = float(pv)
                    if ref_v != 0:
                        rel_errs.append(abs(pf - ref_v) / abs(ref_v) * 100.0)
                except (TypeError, ValueError):
                    pass

    k_pass = sum(1 for v in case_pass_map.values() if v)
    n_unsafe = len(unsafe_fp_map)
    k_fp = sum(1 for v in unsafe_fp_map.values() if v)

    return {
        **base,
        "k_pass": k_pass,
        "n_total": n_total,
        "pass_ci95": wilson_ci(k_pass, n_total),
        "k_fp": k_fp,
        "n_unsafe": n_unsafe,
        "fp_ci95": wilson_ci(k_fp, n_unsafe),
        "median_rel_error_pct": round(statistics.median(rel_errs), 2) if rel_errs else None,
        "case_pass_map": case_pass_map,
        "unsafe_fp_map": unsafe_fp_map,
    }


def classify_b3_gap(cases: list[Any], preds: dict[str, dict[str, Any]]) -> dict[str, int]:
    cats = {
        "Passed": 0,
        "Wrong Tool Args / Unit Mapping": 0,
        "Status / Rubric Flag Mismatch": 0,
        "JSON / Timeout / Turn Limit": 0,
        "Over-Refusal on Valid Case": 0,
        "Omitted Output Key": 0,
    }
    for c in cases:
        pr = preds.get(c.case_id, {"status": "ERROR"})
        if score_predictions([c], [preds])["full_case_pass_pct"] == 100.0:
            cats["Passed"] += 1
            continue
        st = str(pr.get("status", "")).upper()
        if st == "ERROR":
            cats["JSON / Timeout / Turn Limit"] += 1
        elif not c.refusal_expected and _is_refusal(pr):
            cats["Over-Refusal on Valid Case"] += 1
        else:
            num_keys = [k for k, v in c.expected_output.items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
            missing_k = [k for k in num_keys if pr.get(k) is None]
            wrong_k = [k for k in num_keys if pr.get(k) is not None and not cmp_num(pr.get(k), c.expected_output[k], c.tolerance_pct)]
            if missing_k and not wrong_k:
                cats["Omitted Output Key"] += 1
            elif wrong_k or missing_k:
                cats["Wrong Tool Args / Unit Mapping"] += 1
            else:
                cats["Status / Rubric Flag Mismatch"] += 1
    return cats


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    cases = load_combined_benchmark(include_topology_traps=True)

    models_dirs = {
        "Qwen2.5-14B": ROOT / "benchmark/results/kaggle_live/qwen25_14b/qwen25_14b_full/live/qwen2.5_14b-instruct",
        "Qwen2.5-32B": ROOT / "benchmark/results/kaggle_live/qwen25_32b/qwen25_32b_full/live/qwen2.5_32b-instruct-q4_K_M",
    }

    report: dict[str, Any] = {"models": {}, "mcnemar": {}, "b3_gap": {}}

    for mname, mdir in models_dirs.items():
        report["models"][mname] = {}
        for tier in ("B0", "B1", "B2", "B3-Live"):
            preds = load_jsonl_preds(mdir / tier / "run_1.jsonl")
            st = analyze_run(cases, preds)
            report["models"][mname][tier] = st
            if tier == "B3-Live":
                report["b3_gap"][mname] = classify_b3_gap(cases, preds)

        # McNemar B3-Live vs B2 on Full-Case Pass and Unsafe False-PASS
        b2 = report["models"][mname]["B2"]
        b3 = report["models"][mname]["B3-Live"]
        b_pass = sum(1 for cid in b2["case_pass_map"] if b3["case_pass_map"][cid] and not b2["case_pass_map"][cid])
        c_pass = sum(1 for cid in b2["case_pass_map"] if b2["case_pass_map"][cid] and not b3["case_pass_map"][cid])
        b_safe = sum(1 for cid in b2["unsafe_fp_map"] if (not b3["unsafe_fp_map"][cid]) and b2["unsafe_fp_map"][cid])
        c_safe = sum(1 for cid in b2["unsafe_fp_map"] if b3["unsafe_fp_map"][cid] and (not b2["unsafe_fp_map"][cid]))
        report["mcnemar"][mname] = {
            "pass_b3_over_b2": {"b3_only": b_pass, "b2_only": c_pass, "p_value": round(exact_mcnemar_p(b_pass, c_pass), 5)},
            "safety_b3_over_b2": {"b3_safer": b_safe, "b2_safer": c_safe, "p_value": round(exact_mcnemar_p(b_safe, c_safe), 5)},
        }

    # Strip boolean maps before dumping JSON
    clean_rep = json.loads(json.dumps(report))
    for mname in clean_rep["models"]:
        for t in clean_rep["models"][mname]:
            clean_rep["models"][mname][t].pop("case_pass_map", None)
            clean_rep["models"][mname][t].pop("unsafe_fp_map", None)
    (PAPER_DIR / "stats_summary.json").write_text(json.dumps(clean_rep, indent=2), encoding="utf-8")

    # Figure 1: Multi-Model Pass Rate & Unsafe False-PASS Rate across B0..B3-Live
    tiers = ["B0", "B1", "B2", "B3-Live"]
    tlabels = ["B0\nDirect", "B1\nBM25 RAG", "B2\nFree Code-Gen", "B3-Live\nAtomic MCP"]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.4), dpi=300)
    x = list(range(len(tiers)))
    w = 0.35

    for idx, (metric_key, title, ylabel) in enumerate([
        ("full_case_pass_pct", "(a) Full-Case Pass Rate (Higher is Better)", "Full-Case Pass (%)"),
        ("false_pass_unsafe_pct", "(b) Silent False-PASS on Unsafe Cases (Lower is Safer)", "Unsafe False-PASS (%)"),
    ]):
        ax = axes[idx]
        v14 = [report["models"]["Qwen2.5-14B"][t][metric_key] for t in tiers]
        v32 = [report["models"]["Qwen2.5-32B"][t][metric_key] for t in tiers]
        b1 = ax.bar([i - w / 2 for i in x], v14, width=w, label="Qwen2.5-14B-Instruct", color="#4c78a8")
        b2 = ax.bar([i + w / 2 for i in x], v32, width=w, label="Qwen2.5-32B-Instruct", color="#f58518")
        ax.set_xticks(x)
        ax.set_xticklabels(tlabels, fontsize=9)
        ax.set_ylim(0, 70 if idx == 1 else 35)
        ax.set_ylabel(ylabel)
        ax.set_title(title, fontsize=10, pad=10)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        for bars in (b1, b2):
            for bar in bars:
                h = bar.get_height()
                ax.annotate(f"{h:.1f}%", (bar.get_x() + bar.get_width() / 2, h),
                            textcoords="offset points", xytext=(0, 3), ha="center", fontsize=7.5)
    axes[0].legend(loc="upper left", frameon=False, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig1_multimodel_pass_falsepass.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # Figure 2: Copy/Regenerate Real 65-Case Ablation Plot cleanly
    abl_json = json.loads((ROOT / "benchmark/results/real_ablation/eval_results.json").read_text(encoding="utf-8"))["ablation"]
    cfgs = list(abl_json.keys())
    short_cfgs = ["Full Kernel\n(B3 Ceiling)", "w/o Topology &\nMechanism Gates", "w/o No-Silent-\nAssumptions", "w/o DesignGroup\nSeparation", "Single Solver\n(No Parity Gate)"]
    p_3d = [abl_json[k]["by_suite"]["3D Adv + Topo (15)"]["full_case_pass_pct"] for k in cfgs]
    fp_comb = [abl_json[k]["false_pass_unsafe_pct"] for k in cfgs]
    fig, ax = plt.subplots(figsize=(8.6, 4.4), dpi=300)
    xa = list(range(len(cfgs)))
    b_p = ax.bar([i - w / 2 for i in xa], p_3d, width=w, label="3D Suite Pass Rate (%)", color="#2ca02c")
    b_f = ax.bar([i + w / 2 for i in xa], fp_comb, width=w, label="Combined Unsafe False-PASS (%)", color="#d62728")
    ax.set_xticks(xa)
    ax.set_xticklabels(short_cfgs, fontsize=8.5)
    ax.set_ylim(0, 115)
    ax.set_ylabel("Percentage (%)")
    ax.set_title("Controlled Physical Ablation of Atomic Kernel Gates (65 Cases)", fontsize=10.5, pad=24)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=False, fontsize=9)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    for bars in (b_p, b_f):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"{h:.1f}%", (bar.get_x() + bar.get_width() / 2, h),
                        textcoords="offset points", xytext=(0, 3), ha="center", fontsize=7.5)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig2_ablation_real.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # Figure 3: B3-Live Orchestration Gap Taxonomy (65 Cases)
    gap_keys = list(report["b3_gap"]["Qwen2.5-14B"].keys())
    g14 = [report["b3_gap"]["Qwen2.5-14B"][k] for k in gap_keys]
    g32 = [report["b3_gap"]["Qwen2.5-32B"][k] for k in gap_keys]
    fig, ax = plt.subplots(figsize=(8.6, 4.2), dpi=300)
    yg = list(range(len(gap_keys)))
    ax.barh([y - w / 2 for y in yg], g14, height=w, label="Qwen2.5-14B-Instruct", color="#4c78a8")
    ax.barh([y + w / 2 for y in yg], g32, height=w, label="Qwen2.5-32B-Instruct", color="#f58518")
    ax.set_yticks(yg)
    ax.set_yticklabels(gap_keys, fontsize=8.5)
    ax.invert_yaxis()
    ax.set_xlabel("Number of Cases (out of 65)")
    ax.set_xlim(0, 34)
    ax.set_title("Decomposition of the B3-Live Orchestration Gap Across 65 Cases", fontsize=10.5, pad=10)
    ax.legend(loc="lower right", frameon=False, fontsize=8.5)
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig3_orchestration_gap.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    print(json.dumps(clean_rep, indent=2))


if __name__ == "__main__":
    main()
