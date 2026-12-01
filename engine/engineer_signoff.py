#!/usr/bin/env python3
"""30-Second Engineer Sign-Off Card generator for SBC Engineering Brain."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

VAULT_ROOT = Path(__file__).resolve().parent.parent
PROJECTS_DIR = VAULT_ROOT / "04_Projects"


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def compute_signoff_summary(
    project_folder: str,
    engineer_approved_override: bool | None = None,
) -> dict[str, Any]:
    """Builds a 1-page engineering sign-off summary from project outputs."""
    prj_dir = PROJECTS_DIR / project_folder
    out = prj_dir / "outputs"
    dp = _load_json(prj_dir / "design_parameters.json")
    sr = _load_json(out / "structural_results.json")
    qa = _load_json(out / "qa_gatekeeper_report.json")
    ops = _load_json(out / "opensees_comparison.json")
    boq = _load_json(out / "boq_and_cost_estimate.json") or _load_json(out / "boq_and_cost_estimation.json")

    perf = sr.get("performance_metrics", {})
    dc_items = {k: v for k, v in perf.items() if "dc_ratio" in k and isinstance(v, (int, float))}
    gov_dc_key = max(dc_items, key=dc_items.get) if dc_items else "n/a"
    max_dc = float(dc_items[gov_dc_key]) if dc_items else 999.0

    eq_err = float(sr.get("equilibrium_check", {}).get("error_percentage", 999.0))
    ops_diff = float(ops.get("max_difference_percentage", 999.0))
    qa_passed = int(qa.get("passed_gates_count", 0))
    qa_total = int(qa.get("total_gates_count", 0))
    qa_ok = qa.get("overall_status") == "PASS" and qa_total > 0

    reasons: list[str] = []
    if not qa_ok:
        reasons.append(f"QA Gates {qa_passed}/{qa_total} ({qa.get('overall_status', 'MISSING')})")
    if max_dc > 1.0:
        reasons.append(f"Max D/C {max_dc:.3f} > 1.000 ({gov_dc_key})")
    if eq_err > 0.5:
        reasons.append(f"Equilibrium error {eq_err:.3f}% > 0.50%")
    if ops_diff > 5.0:
        reasons.append(f"OpenSeesPy diff {ops_diff:.2f}% > 5.00%")

    technically_verified = len(reasons) == 0
    licensed_approved = (
        bool(engineer_approved_override)
        if engineer_approved_override is not None
        else bool(dp.get("engineer_approved", False))
    )
    if not technically_verified:
        verdict = "HOLD — REVISIONS REQUIRED"
        approved = False
    elif licensed_approved:
        verdict = "APPROVED FOR ISSUE"
        approved = True
    else:
        verdict = "PENDING_LICENSED_ENGINEER_REVIEW"
        approved = False

    total_sar = (
        boq.get("financial_estimate_sar", {}).get("grand_tender_total_sar")
        or boq.get("summary", {}).get("total_estimated_cost_sar")
        or boq.get("total_cost_sar")
    )

    return {
        "project_id": project_folder,
        "project_name": sr.get("project_name", project_folder),
        "verdict": verdict,
        "approved": approved,
        "technically_verified": technically_verified,
        "engineer_approved": licensed_approved,
        "reasons": reasons,
        "max_dc": max_dc,
        "governing_dc_metric": gov_dc_key,
        "equilibrium_error_pct": eq_err,
        "opensees_max_diff_pct": ops_diff,
        "qa_gates": f"{qa_passed}/{qa_total}",
        "total_cost_sar": total_sar,
    }


def write_signoff_card(project_folder: str) -> Path:
    """Writes Engineer_SignOff.md into the project's outputs folder and prints it."""
    s = compute_signoff_summary(project_folder)
    out = PROJECTS_DIR / project_folder / "outputs"
    out.mkdir(parents=True, exist_ok=True)
    card_path = out / "Engineer_SignOff.md"

    cost_str = f"{s['total_cost_sar']:,.2f} SAR" if isinstance(s["total_cost_sar"], (int, float)) else "N/A"
    lines = [
        f"# 30-Second Engineer Sign-Off: {s['project_name']}",
        "",
        f"**Verdict:** {'✅ ' if s['approved'] else '❌ '}{s['verdict']}",
        "",
        "| Check | Measured | Limit | Status |",
        "| :--- | :---: | :---: | :---: |",
        f"| **Max D/C Ratio** (`{s['governing_dc_metric']}`) | `{s['max_dc']:.3f}` | `<= 1.000` | {'✅' if s['max_dc'] <= 1.0 else '❌'} |",
        f"| **Static Equilibrium Error** | `{s['equilibrium_error_pct']:.3f}%` | `<= 0.50%` | {'✅' if s['equilibrium_error_pct'] <= 0.5 else '❌'} |",
        f"| **Dual-Solver Diff (Pynite vs OpenSeesPy)** | `{s['opensees_max_diff_pct']:.2f}%` | `<= 5.00%` | {'✅' if s['opensees_max_diff_pct'] <= 5.0 else '❌'} |",
        f"| **QA Gatekeeper** | `{s['qa_gates']}` | `All PASS` | {'✅' if s['qa_gates'].split('/')[0] == s['qa_gates'].split('/')[-1] and not s['qa_gates'].startswith('0/') else '❌'} |",
        f"| **Estimated Cost** | `{cost_str}` | — | ℹ️ |",
    ]
    if s["reasons"]:
        lines += ["", "## Blocking Issues", *[f"- {r}" for r in s["reasons"]]]

    card_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    flag = "APPROVED" if s["approved"] else "HOLD"
    print(f"[{flag}] {project_folder} | Max D/C={s['max_dc']:.3f} | EqErr={s['equilibrium_error_pct']:.3f}% | OpenSees={s['opensees_max_diff_pct']:.2f}% | QA={s['qa_gates']}")
    return card_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate 30-Second Engineer Sign-Off Card.")
    parser.add_argument("--project", default="PRJ-001_Jeddah_Marina_Room_6x8")
    parser.add_argument("--all", action="store_true", help="Run for all benchmark projects")
    args = parser.parse_args()

    if args.all:
        for p in sorted(PROJECTS_DIR.iterdir()):
            if p.is_dir() and (p / "outputs" / "structural_results.json").exists():
                write_signoff_card(p.name)
    else:
        write_signoff_card(args.project)
