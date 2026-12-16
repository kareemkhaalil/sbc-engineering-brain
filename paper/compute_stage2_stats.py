"""Compute Stage-2 Statistical Tests (Wilson 95% CI, Exact McNemar p-value) & Generate Paper Figures."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from benchmark.eval_harness import load_combined_benchmark, score_predictions
from benchmark.ood_stress_25 import load_ood_stress_25


def load_jsonl(p: Path) -> dict[str, dict[str, Any]]:
    return {json.loads(l)["case_id"]: json.loads(l)["prediction"] for l in p.read_text(encoding="utf-8").splitlines() if l.strip()}


def wilson_ci(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    phat = k / n
    denom = 1.0 + z * z / n
    center = (phat + z * z / (2 * n)) / denom
    margin = z * math.sqrt((phat * (1 - phat) + z * z / (4 * n)) / n) / denom
    return (round(max(0.0, center - margin) * 100.0, 2), round(min(1.0, center + margin) * 100.0, 2))


def exact_mcnemar(a_pass: dict[str, bool], b_pass: dict[str, bool]) -> dict[str, Any]:
    b = sum(1 for k in a_pass if not a_pass[k] and b_pass[k])
    c = sum(1 for k in a_pass if a_pass[k] and not b_pass[k])
    n = b + c
    if n == 0:
        p = 1.0
    else:
        k = min(b, c)
        p = min(1.0, 2.0 * sum(math.comb(n, i) * (0.5**n) for i in range(k + 1)))
    return {"b_improved": b, "c_regressed": c, "p_value": round(p, 6)}


def per_case_pass_map(cases: list[Any], preds: dict[str, dict[str, Any]]) -> dict[str, bool]:
    out: dict[str, bool] = {}
    for c in cases:
        m = score_predictions([c], [preds])
        out[c.case_id] = m["full_case_pass_pct"] == 100.0
    return out


def main() -> None:
    eval_dir = ROOT / "benchmark" / "results" / "stage2_eval"
    cases_65 = load_combined_benchmark(include_topology_traps=True)
    cases_25 = load_ood_stress_25()

    pb_65 = load_jsonl(eval_dir / "qwen25_7b_base_heldout_65.jsonl")
    ps_65 = load_jsonl(eval_dir / "sbc_qwen7b_sft_heldout_65.jsonl")
    pb_25 = load_jsonl(eval_dir / "qwen25_7b_base_ood_25.jsonl")
    ps_25 = load_jsonl(eval_dir / "sbc_qwen7b_sft_ood_25.jsonl")

    stats: dict[str, Any] = {}

    for name, cases, pb, ps in [("ood_25", cases_25, pb_25, ps_25), ("heldout_65", cases_65, pb_65, ps_65)]:
        mb = score_predictions(cases, [pb])
        ms = score_predictions(cases, [ps])
        pm_b = per_case_pass_map(cases, pb)
        pm_s = per_case_pass_map(cases, ps)
        kb, ks, n = sum(pm_b.values()), sum(pm_s.values()), len(cases)
        stats[name] = {
            "n": n,
            "base": {**mb, "passed": kb, "wilson_95ci": wilson_ci(kb, n), "error_count": sum(1 for v in pb.values() if v.get("status") == "ERROR")},
            "sft": {**ms, "passed": ks, "wilson_95ci": wilson_ci(ks, n), "error_count": sum(1 for v in ps.values() if v.get("status") == "ERROR")},
            "mcnemar_full_pass": exact_mcnemar(pm_b, pm_s),
        }

    # Sub-level breakdown on Heldout-65
    levels: dict[str, Any] = {}
    for pref in ("L1_", "L2_", "L3_", "ADV-", "TOPO-"):
        sub = [c for c in cases_65 if c.case_id.startswith(pref)]
        levels[pref] = {
            "n": len(sub),
            "base": score_predictions(sub, [pb_65]),
            "sft": score_predictions(sub, [ps_65]),
        }
    stats["heldout_65_by_level"] = levels

    # OOD-25 by axis
    ood_axes: dict[str, Any] = {}
    for pref in ("OOD-AR-", "OOD-EXT-", "OOD-TRAP-", "OOD-DIST-", "OOD-3D-"):
        sub = [c for c in cases_25 if c.case_id.startswith(pref)]
        ood_axes[pref] = {
            "n": len(sub),
            "base": score_predictions(sub, [pb_25]),
            "sft": score_predictions(sub, [ps_25]),
        }
    stats["ood_25_by_axis"] = ood_axes

    # Save JSON
    out_json = ROOT / "paper" / "stage2_stats.json"
    out_json.write_text(json.dumps(stats, indent=2), encoding="utf-8")

    # Plot publication figure: Base 7B vs SBC-Qwen-7B-SFT across OOD-25 & Heldout-65
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.6), dpi=200)

    # Panel A: OOD-25 headline metrics
    labels_a = ["Full-Case\nPass (%)", "Numeric Field\nAcc (%)", "Refusal\nPrecision (%)"]
    base_a = [stats["ood_25"]["base"]["full_case_pass_pct"], stats["ood_25"]["base"]["numeric_field_acc_pct"], stats["ood_25"]["base"]["refusal_precision_pct"]]
    sft_a = [stats["ood_25"]["sft"]["full_case_pass_pct"], stats["ood_25"]["sft"]["numeric_field_acc_pct"], stats["ood_25"]["sft"]["refusal_precision_pct"]]
    x = np.arange(len(labels_a))
    w = 0.34
    b1 = axes[0].bar(x - w / 2, base_a, w, label="Qwen2.5-7B-Base (B3-Live)", color="#94a3b8")
    b2 = axes[0].bar(x + w / 2, sft_a, w, label="SBC-Qwen2.5-7B-SFT (Ours)", color="#0284c7")
    axes[0].set_ylim(0, 112)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(labels_a)
    axes[0].set_ylabel("Percentage (%)")
    axes[0].set_title("(a) OOD-Stress-25 (Arabic, Extremes, Distractors, 3D)")
    axes[0].grid(axis="y", alpha=0.3)
    axes[0].legend(loc="upper left", fontsize=8.5)
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            axes[0].text(bar.get_x() + bar.get_width() / 2, h + 2, f"{h:.1f}%", ha="center", va="bottom", fontsize=8.5, fontweight="bold")

    # Panel B: OOD-25 per-axis Full-Case Pass
    axis_keys = ["OOD-AR-", "OOD-EXT-", "OOD-TRAP-", "OOD-DIST-", "OOD-3D-"]
    axis_names = ["Arabic\nMixed", "Extreme\nParams", "Warning vs\nRefusal", "Distractor\nNoise", "Unseen\n3D FEA"]
    base_b = [ood_axes[k]["base"]["full_case_pass_pct"] for k in axis_keys]
    sft_b = [ood_axes[k]["sft"]["full_case_pass_pct"] for k in axis_keys]
    x2 = np.arange(len(axis_names))
    c1 = axes[1].bar(x2 - w / 2, base_b, w, label="Qwen2.5-7B-Base", color="#94a3b8")
    c2 = axes[1].bar(x2 + w / 2, sft_b, w, label="SBC-Qwen2.5-7B-SFT", color="#059669")
    axes[1].set_ylim(0, 115)
    axes[1].set_xticks(x2)
    axes[1].set_xticklabels(axis_names, fontsize=8.5)
    axes[1].set_ylabel("Full-Case Pass (%)")
    axes[1].set_title("(b) OOD-Stress-25 Breakdown by Generalization Axis")
    axes[1].grid(axis="y", alpha=0.3)
    axes[1].legend(loc="upper right", fontsize=8.5)
    for bars in (c1, c2):
        for bar in bars:
            h = bar.get_height()
            axes[1].text(bar.get_x() + bar.get_width() / 2, h + 2, f"{h:.0f}%", ha="center", va="bottom", fontsize=8)

    fig.tight_layout()
    fig_out = ROOT / "paper" / "figures" / "fig_stage2_ood_comparison.png"
    plt.savefig(fig_out)
    plt.close()

    print("=== OOD-25 SUMMARY ===")
    print(json.dumps(stats["ood_25"], indent=2))
    print("=== OOD-25 BY AXIS ===")
    for k, v in ood_axes.items():
        print(f"  {k:10s} Base={v['base']['full_case_pass_pct']:5.1f}% (num={v['base']['numeric_field_acc_pct']}) | SFT={v['sft']['full_case_pass_pct']:5.1f}% (num={v['sft']['numeric_field_acc_pct']})")
    print("=== HELDOUT-65 BY LEVEL ===")
    for k, v in levels.items():
        print(f"  {k:6s} (n={v['n']:2d}) Base={v['base']['full_case_pass_pct']:5.1f}% (num={v['base']['numeric_field_acc_pct']}) | SFT={v['sft']['full_case_pass_pct']:5.1f}% (num={v['sft']['numeric_field_acc_pct']})")


if __name__ == "__main__":
    main()
