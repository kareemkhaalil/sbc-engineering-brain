# إعادة تشغيل الاختبارات

الأوامر تنطلق من جذر المشروع. شغّلها ببايثون بيئة المشروع. ملفات النتائج الجديدة تروح لمجلد تجريبي منفصل.

## البنشمارك وسلوك الكود

```powershell
python -m pytest -q tests experiments/hangar_revision/test_compare.py
python -X utf8 docs/research-validation/replay_b3.py --out <output>
```

التشغيل الحالي على النسخة الأصلية التي تشمل اختبارات النواة و4 اختبارات الهناجر أعطى **22 اختبارًا ناجحًا**. عدد الاختبارات يتغير حسب حالة فرع العمل. تقارير B0/B1 الأصلية موجودة في `results`، وإعادة تشغيل تجارب النموذج اللغوي لها خطواتها في [قسم البنشمارك](../../README.md#-sbc-bench-v02-benchmark-results).

## الهناجر

إعادة تقييم الحزم انطلاقًا من مخرجات المحرك المحفوظة. السكربت يعيد إنشاء ملفات الحالات ويشغل الطرق الثلاث، ويتحقق من تطابق الأحكام في إعادتي الفحص.

```powershell
python -X utf8 docs/research-validation/replay_hangar_snapshot.py --out <new-output>
```

لإعادة توليد كل تشغيل من المدخلات بدءًا من الصفر، استخدم [مشغّل تجربة الهناجر](../../experiments/hangar_revision/README.md). راجع [خطة التجربة](02-hangar/PLAN.ar.md) و[نسخ الأدوات](02-hangar/environment.json). استخدمت الرياض DXF موجود في المشروع. والدمام بدأ من ملف هندسة مولد من وصف المشروع. مخرجات المقارنة نفسها لا تُستخدم كمدخلات تشغيل للمحرك.

## النماذج الخارجية المنشورة

استرجاع بيانات النماذج بمراجعة SHA-256، مع نسخ سكربتات المرحلة إلى مجلد خارجي. يمكن تمرير `--cache <folder>` لو عندك نسخة من الملفات بنفس المسارات.

```powershell
python -X utf8 docs/research-validation/prepare_public_inputs.py external --out <external-output>
python -X utf8 docs/research-validation/prepare_public_inputs.py advanced --out <advanced-output>
```

من مجلد المرحلة الخارجية شغّل `external_transfer_test.py` و`compare_published_weeks.py`. شغّل أوامر المرحلة المتقدمة بالترتيب الموجود في [تقريرها](04-advanced/REPORT.ar.md). مرحلة التداخل الحجمي تحتاج `manifold3d==3.5.5` في بيئة الاختبار أو في `deps` بجانب ملفات التجربة، وباقي الفحوص تستخدم IfcOpenShell وNumPy وopenpyxl. نموذج Restage الأصلي حوالي 190 MB.

## التحقق من إعادة التشغيل

في 2 ديسمبر 2026، تكررت نتائج B3، وطابقت ملخصات إعادة تقييم الهناجر واختبار النقل الخارجي ومقارنة الأسبوعين نتائج الأرشيف. أعيد أيضًا تشغيل فحوص المرحلة المتقدمة من الملفات التي تم التحقق من بصمتها. تطابقت التقارير السبعة؛ واتُّخذ فرق مطلق قدره `1e-9` حدًا عند مقارنة الأعداد العشرية.

## أين أراجع النتائج؟

- [حالات الهناجر](02-hangar/case_protocol.json) · [جدول القياس](02-hangar/comparison.csv) · [الأدلة حسب الحالة](02-hangar/comparison_raw.json)
- [ملفات المصادر الخارجية](03-external/sources.json) · [مقارنة الأسبوعين](03-external/schependomlaan-comparison.json)
- [مصادر الحزم المفتوحة](04-advanced/sources.json) · [المصادر الإضافية](04-advanced/extra-sources.json) · [مصدر Smiley West](04-advanced/smiley-source.json)
