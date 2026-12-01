"""Assemble SBC-Bench: 50 cases + provisional references + splits + docs + zip."""
import json
import os
import random
import shutil
import zipfile

import cases_l1
import cases_l2
import cases_l3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEED = 42
DEV_FRACTION = 0.30

README = """# SBC-Bench v0.2 — 50 حالة اختبار لنظام SBC Engineering Brain

اختبار مرجعي (benchmark) متدرج الصعوبة: 50 حالة، كل حالة ملف JSON مستقل + إجابة مرجعية في `reference/`.
محدّث ليعالج: انبعاج الليّ الجانبي (LTB AISC F2.2/F2.3)، حالات فشل حقيقية في L2، وثوابت اتزان مستقلة عن المحلل في L3.

> **أهم سطر في الملف ده:** كل إجابة مرجعية هنا **مبدئية (PROVISIONAL)**. اتحسبت بمعادلات مفتوحة (AISC 360-16، ACI 318-19، ASCE 7-16) بكود Python ظاهر ومكتوب في `scripts/`. **لازم مهندس مرخّص يراجعها على نص SBC الفعلي** قبل ما تعتبر أي رقم ground truth. أرقام بنود SBC مكتوبة `TO_VERIFY` عن قصد.

## اللي جوه

```
cases/            50 ملف JSON — المدخلات + الإجابة المتوقعة + tolerance
reference/        50 ملف مرجعي — الخطوات والقيم الوسيطة ومصدر كل معادلة
splits.json       قسمة dev (20) / test (30) بـ seed = 42
review/
  SBC-Bench_review.xlsx    ورقة واحدة للمهندس: صف لكل حالة + عمود "رأي المراجع"
  SBC-Bench_review.csv     نفس الجدول CSV
scoring/
  score.py        سكريبت تقييم: بيقرا تنبؤات النظام ويطلع M1 و M4 وملخص
  metrics.md      تعريف المقاييس M1-M6
scripts/
  refmath.py      كل المعادلات (مفتوحة، stdlib فقط)
  cases_l1.py     تعريف الـ 26 حالة L1
  cases_l2.py     تعريف الـ 16 حالة L2
  cases_l3.py     تعريف الـ 8 حالات L3
  build_bench.py  بيبني كل الملفات من جديد (deterministic)
LICENSE-DATA      CC-BY-4.0 للبيانات
```

## التوزيع

| المستوى | العدد | إيه اللي بيختبره |
|---|---|---|
| L1 حساب منفرد | 26 | عزم كمرة (4)، قص كمرة (3)، ضغط عمود (4)، ضغط رياح (4)، زلازل (3)، قاعدة (3)، تسليح كمرة RC (3)، عمود RC (2) |
| L2 عنصر كامل | 16 | كمرة حديد (3)، عمود حديد (3)، قاعدة كاملة (3)، base plate ومسامير (3)، كمرة RC كاملة (2)، عمود RC كامل (2) |
| L3 مبنى كامل وحالات حافة | 8 | سقف مسطح 4 أعمدة، L-shape 8 أعمدة، جملون 12 عمود، RC 3 أدوار، رياح ناقصة، حمل زائد، تربة ضعيفة، ساحل Exposure D |

## شكل الحالة

```json
{
  "case_id": "L1_beam_flexure_001",
  "level": 1,
  "category": "beam_flexure",
  "description": "...",
  "sbc_clauses": ["SBC 306 ... clause no. TO_VERIFY; aligned with AISC 360-16 F2"],
  "input": { "...": "..." },
  "expected_output": { "Mu_kNm": 112.5, "phi_Mn_kNm": 277.5, "dc_ratio": 0.405, "status": "PASS" },
  "reference_source": "AISC 360-16 F2.1 ...",
  "tolerance_pct": 2.0,
  "split": "test",
  "reference_status": "PROVISIONAL - engineer verification required"
}
```

## إزاي تستخدمه مع نظامك

1. اقرا `splits.json` واستخدم `dev` بس في التطوير والضبط.
2. `test` متتفتحش غير في التقرير النهائي. لو ضبطت النظام بعد ما شفت test، اكتب ده في الورقة.
3. حوّل مدخلات كل حالة لصيغة `run_project.py` عندك (adapter صغير، ملف واحد). الشكل هنا متعمّد يكون مسطح ومقروء، مش نسخة من الـ input files بتاعتك.
4. شغّل النظام، طلّع تنبؤات في ملف واحد بالشكل:

```json
{ "L1_beam_flexure_001": {"Mu_kNm": 112.4, "phi_Mn_kNm": 278.0, "dc_ratio": 0.404, "status": "PASS"},
  "L1_beam_flexure_002": {"...": "..."} }
```

5. `python scoring/score.py --cases cases --reference reference --pred predictions.json --out results/`

## حدود صريحة (اقراها قبل ما تعتمد على أي رقم)

1. **الإجابات مبدئية.** مفيش أي إجابة اتقابلت مع نص SBC. أي بند مكتوب `TO_VERIFY`.
2. **مغطى LTB (AISC F2.2/F2.3).** حالات عزم الكمرة تغطي `Lb <= Lp` (yielding) و `Lp < Lb <= Lr` (inelastic LTB) بمعادلات مفتوحة (`Cb = 1.0`).
3. **`phi_v = 0.90` في القص.** بعض إصدارات AISC بتسمح بـ 1.00 لما `h/tw <= 2.24√(E/Fy)`. اتأكد من الإصدار اللي SBC بيتبناه.
4. **قطاعات الحديد مبنية من أبعاد ألواح** (ملحومة، من غير fillets) عشان الحساب يطلع مضبوط 100% من المدخلات. لو نظامك بيقرا جدول قطاعات (IPE/HEA)، الأرقام هتختلف شوية بسبب الـ fillets — قارن بنفس القطاع.
5. **L3 مش تصميم كامل.** المرجع في L3 هو قيم توازن أولية (وزن زلزالي، حمل عمود، قص قاعدة) + سلوك مطلوب (rubric). موديل 3D كامل ممكن يختلف، وعشان كده tolerance 10%.
6. **حالات الـ rubric** (رياح ناقصة، حمل زائد، تربة ضعيفة، ساحل) مالهاش رقم واحد صح — بتتقيّم على السلوك (رفض/تحذير/علم)، و`score.py` بيحطها في قايمة مراجعة يدوية.
7. **الزلازل:** SDS و SD1 مدخلات مباشرة (مش محسوبة من Ss/S1 و Fa/Fv)، عشان نتجنب جداول معاملات مش متأكدين منها. لو عايز تختبر اختيار Fa/Fv، دي حالة v0.2.
8. **الرياح:** الحالات على حوائط بس (windward/leeward). ضغوط السقف (Fig 27.3-2) مش مغطاة.
9. **الترخيص:** البيانات CC-BY-4.0. كود `scripts/` و`scoring/` Apache-2.0 (نفس اختيارك للمشروع).

## اللي محتاج قرارك انت وعمك

- مراجعة الإجابات على نص SBC (الورقة اللي في `review/`).
- هل تثبت `phi` factors وحدود الـ compactness زي ما هي، ولا SBC بيتبنى إصدار تاني من AISC/ACI؟
- إضافة 50 حالة تانية (v0.2): LTB، سقف رياح، Fa/Fv، connections، punching بـ moment، وحالات مبنى حقيقية من مشاريع عمك.
"""

METRICS = """# المقاييس (M1-M6)

| المقياس | التعريف | إزاي بيتقاس | الهدف |
|---|---|---|---|
| M1 | دقة الأرقام | `|pred-ref|/ref <= tolerance_pct` لكل حقل رقمي في `expected_output` | >= 90% من الحالات |
| M2 | صحة الاستشهاد | مطابقة رقم البند وقيمته لنص SBC | مراجعة يدوية على عينة 20 حالة |
| M3 | المطابقة النهائية | فحص مستقل لعنصر واحد على الأقل لكل حالة | >= 95% |
| M4 | الأخطاء الصامتة | النظام قال PASS والمرجع FAIL (أو رقم غلط بدون تحذير) | = 0 للنظام الكامل |
| M5 | التكرار | 5 تشغيلات × نفس الحالة → نفس الناتج | 100% |
| M6 | الوقت والتكلفة | وقت التشغيل + وقت مراجعة المهندس | يتقاس ويقارن |

`score.py` بيحسب M1 و M4 تلقائي. M2 و M3 محتاجين المهندس. M5 بيحتاج تشغيل متكرر. M6 من الـ logs.
"""

SCORE = '''#!/usr/bin/env python3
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
    print(f"\\nwrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''

LICENSE_DATA = """SBC-Bench case data (cases/, reference/, splits.json, review/)

Copyright (c) 2026 Kareem Khalil and the SBC-Bench contributors.

This data is licensed under the Creative Commons Attribution 4.0
International License (CC BY 4.0): https://creativecommons.org/licenses/by/4.0/

The reference values are PROVISIONAL and must be verified by a licensed
engineer against the official Saudi Building Code text before use as ground
truth. Code text itself is not reproduced here.

Code in scripts/ and scoring/ is licensed under Apache-2.0.
"""


def split_cases(cases):
    rng = random.Random(SEED)
    by_cat = {}
    for c in cases:
        by_cat.setdefault(c["category"], []).append(c["case_id"])
    dev = []
    for cat in sorted(by_cat):
        ids = sorted(by_cat[cat])
        rng.shuffle(ids)
        n = max(1, round(len(ids) * DEV_FRACTION)) if len(ids) > 1 else 1
        dev.extend(ids[:n])
    dev = sorted(dev)
    test = sorted(c["case_id"] for c in cases if c["case_id"] not in dev)
    return dev, test


def main():
    cases = cases_l1.build() + cases_l2.build() + cases_l3.build()
    assert len(cases) == 50, len(cases)
    ids = [c[0]["case_id"] for c in cases]
    assert len(set(ids)) == 50, "duplicate case_id"

    dev, test = split_cases([c[0] for c in cases])
    devset = set(dev)

    for d in ("cases", "reference", "scoring", "scripts", "review"):
        os.makedirs(os.path.join(ROOT, d), exist_ok=True)

    summary = []
    for case, ref in cases:
        case["split"] = "dev" if case["case_id"] in devset else "test"
        with open(os.path.join(ROOT, "cases", case["case_id"] + ".json"), "w", encoding="utf-8") as f:
            json.dump(case, f, ensure_ascii=False, indent=2)
        with open(os.path.join(ROOT, "reference", case["case_id"] + "_ref.json"), "w", encoding="utf-8") as f:
            json.dump(ref, f, ensure_ascii=False, indent=2)
        summary.append(case)

    splits = {"seed": SEED,
              "rule": "stratified by category: each category contributes round(30%) of its cases to dev, shuffled with random.Random(42)",
              "dev": dev, "test": test,
              "counts": {"dev": len(dev), "test": len(test), "total": len(cases)}}
    with open(os.path.join(ROOT, "splits.json"), "w", encoding="utf-8") as f:
        json.dump(splits, f, ensure_ascii=False, indent=2)

    with open(os.path.join(ROOT, "README.md"), "w", encoding="utf-8") as f:
        f.write(README)
    with open(os.path.join(ROOT, "scoring", "metrics.md"), "w", encoding="utf-8") as f:
        f.write(METRICS)
    with open(os.path.join(ROOT, "scoring", "score.py"), "w", encoding="utf-8") as f:
        f.write(SCORE)
    with open(os.path.join(ROOT, "LICENSE-DATA"), "w", encoding="utf-8") as f:
        f.write(LICENSE_DATA)

    # copies of the generator for auditability
    here = os.path.dirname(os.path.abspath(__file__))
    for fn in ("refmath.py", "cases_l1.py", "cases_l2.py", "cases_l3.py", "build_bench.py"):
        src = os.path.join(here, fn)
        dst = os.path.join(ROOT, "scripts", fn)
        if os.path.exists(src) and os.path.abspath(src) != os.path.abspath(dst):
            shutil.copy2(src, dst)

    with open(os.path.join(ROOT, "scoring", "predictions.example.json"), "w", encoding="utf-8") as f:
        json.dump({c["case_id"]: c["expected_output"] for c in summary[:2]}, f,
                  ensure_ascii=False, indent=2)

    with open(os.path.join(ROOT, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({"version": "0.1", "n_cases": len(cases),
                   "by_level": {str(lv): sum(1 for c in summary if c["level"] == lv) for lv in (1, 2, 3)},
                   "cases": [{"case_id": c["case_id"], "level": c["level"],
                              "category": c["category"], "split": c["split"],
                              "description": c["description"],
                              "expected_output": c["expected_output"],
                              "reference_source": c["reference_source"],
                              "sbc_clauses": c["sbc_clauses"],
                              "tolerance_pct": c["tolerance_pct"],
                              "input": c["input"]} for c in summary]}, f, ensure_ascii=False, indent=2)

    print(f"wrote {len(cases)} cases; dev={len(dev)} test={len(test)}")
    print("levels:", {lv: sum(1 for c in summary if c["level"] == lv) for lv in (1, 2, 3)})


if __name__ == "__main__":
    main()
