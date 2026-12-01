# SBC-Bench v0.2 — 50 حالة اختبار لنظام SBC Engineering Brain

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

- **خطوط المقارنة (`Baselines`):** `B0` = Direct LLM، `B1` = LLM + BM25 RAG (`top_k=3`)، `B2` = Planned Ablation: LLM + Python/FEA Tools without QA Gatekeeper، `B3` = Full Deterministic Engine + `PyniteFEA` + 6 QA Gates.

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
9. **الترخيص:** البيانات `CC-BY-4.0`. كود `scripts/` و`scoring/` مرخّص تحت `MIT` (مطابق لملف `LICENSE` الرئيسي).

## Open Licensed-Engineer Verification Roadmap

- مراجعة الإجابات المبدئية على نص SBC الرسمي (عبر جدول المراجعة في `review/`).
- تثبيت معاملات `phi` وحدود الـ compactness وفق النسخة المعتمدة من SBC (AISC/ACI).
- توسيع الحالات إلى `v0.2` (100 حالة): LTB متقدم، أحمال رياح الأسقف، معاملات `Fa/Fv`، تصميم الوصلات، واختراق البلاطات تحت العزوم.
