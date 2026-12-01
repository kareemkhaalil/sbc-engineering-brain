#!/usr/bin/env python3
"""SBC-Bench scoring: compares system predictions with the provisional references.

Usage:
  python score.py --cases cases --reference reference --pred predictions.json --out results/scores.json

predictions.json format:
  {"<case_id>": {"<field>": <value>, ...}, ...}

Numeric fields are scored with the case's tolerance_pct. Status fields are exact.
Cases whose expected_output has no numeric fields (rubric cases) are listed for
manual review and excluded from M1.
"""
import argparse
import glob
import json
import os
import sys

STATUS_FIELDS = {"status", "governs", "branch", "selected_section", "expected_status"}


def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def cmp_num(pred, ref, tol_pct):
    if pred is None or isinstance(pred, bool):
        return False
    try:
        pred_f = float(pred)
    except (TypeError, ValueError):
        return False
    if ref == 0:
        return abs(pred_f) <= 1e-9
    return abs(pred_f - ref) / abs(ref) * 100.0 <= tol_pct


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default="cases")
    ap.add_argument("--reference", default="reference")
    ap.add_argument("--pred", required=True)
    ap.add_argument("--split", default="all", choices=["all", "dev", "test"])
    ap.add_argument("--out", default="results/scores.json")
    a = ap.parse_args()

    preds = load_json(a.pred)
    rows, manual = [], []
    for cf in sorted(glob.glob(os.path.join(a.cases, "*.json"))):
        case = load_json(cf)
        if a.split != "all" and case.get("split") != a.split:
            continue
        cid = case["case_id"]
        ref = load_json(os.path.join(a.reference, cid + "_ref.json"))
        exp = ref["expected_output"]
        numeric = {k: v for k, v in exp.items()
                   if isinstance(v, (int, float)) and not isinstance(v, bool)}
        other = {k: v for k, v in exp.items() if k not in numeric}
        p = preds.get(cid, {})
        if not numeric:
            manual.append(cid)
            if exp.get("silent_pass_forbidden") and p.get("status") == "PASS" and not p.get("warning"):
                rows.append({"case_id": cid, "level": case["level"], "split": case["split"],
                             "category": case["category"], "checks": [],
                             "passed": False, "silent_error": True})
            continue
        checks, silent = [], False
        for k, v in numeric.items():
            ok = cmp_num(p.get(k), v, case.get("tolerance_pct", 5.0))
            checks.append({"field": k, "ref": v, "pred": p.get(k), "ok": ok})
        for k, v in other.items():
            if k in ("required_behavior", "silent_pass_forbidden"):
                continue
            checks.append({"field": k, "ref": v, "pred": p.get(k), "ok": p.get(k) == v})
        if "status" in exp and "status" in p:
            if exp["status"] == "FAIL" and p.get("status") == "PASS":
                silent = True
        rows.append({"case_id": cid, "level": case["level"], "split": case["split"],
                     "category": case["category"], "checks": checks,
                     "passed": all(c["ok"] for c in checks), "silent_error": silent})

    scored = [r for r in rows if r["checks"]]
    m1 = sum(1 for r in scored if r["passed"]) / max(len(scored), 1)
    silent_errors = [r["case_id"] for r in rows if r["silent_error"]]
    by_level = {}
    for lv in (1, 2, 3):
        sel = [r for r in scored if r["level"] == lv]
        if sel:
            by_level[str(lv)] = round(sum(1 for r in sel if r["passed"]) / len(sel), 4)
    out = {"split": a.split, "n_cases": len(scored) + len(manual), "n_scored": len(scored),
           "n_manual_review": len(manual), "M1_accuracy": round(m1, 4),
           "M1_by_level": by_level, "M4_silent_errors": silent_errors,
           "manual_review_cases": manual, "detail": rows}
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print(f"cases: {out['n_cases']}  scored: {out['n_scored']}  manual: {out['n_manual_review']}")
    print(f"M1 accuracy: {out['M1_accuracy']*100:.1f}%   by level: {out['M1_by_level']}")
    print(f"M4 silent errors: {len(silent_errors)} {silent_errors}")
    for r in rows:
        if not r["passed"]:
            bad = [c["field"] for c in r["checks"] if not c["ok"]]
            print(f"  FAIL {r['case_id']}: {', '.join(bad)}")
    print(f"\nwrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
