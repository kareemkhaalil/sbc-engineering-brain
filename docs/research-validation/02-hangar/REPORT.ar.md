# نتيجة تجربة اتساق مخرجات الهناجر

التجربة تقيس اتساق حزم التحليل والأساسات والحصر بعد التعديل. الحزم الاختبارية مبنية على تشغيل محلي لحالتي الرياض والدمام.

## النتيجة

| الطريقة | حزم مختلة أُبلغ عنها | حزم مختلة مرت | إنذارات على ضوابط سليمة |
|---|---:|---:|---:|
| بوابات المشروع | 2 | 16 | 0 |
| البوابات وفحص وجود الملفات والقيم | 16 | 2 | 0 |
| الفحص المباشر وتتبّع المراجعة | 18 | 0 | 0 |

| نوع الحالة | العدد | البوابات | مع الفحص المباشر | مع التتبّع |
|---|---:|---:|---:|---:|
| ملف من مراجعة سابقة | 6 | 2 | 4 | 6 |
| قيمة معدلة | 6 | 0 | 6 | 6 |
| دليل ناقص | 6 | 0 | 6 | 6 |
| ضابط سليم | 6 | 0 | 0 | 0 |

أُعيد فحص كل حزمة مرتين وتطابقت الأحكام. أرقام الوقت قياس محلي لوقت الفاحص.

- وسيط زمن qa بلغ 37.94 مللي ثانية.
- وسيط زمن direct_extra بلغ 3.00 مللي ثانية.
- وسيط زمن revision_extra بلغ 8.51 مللي ثانية.

## ما أضافه تتبّع المراجعة

- riyadh-wind-stale — opensees_comparison.json
- dammam-wind-stale — opensees_comparison.json

الفحص الإضافي أثبت إصدار الملف ومصدره في الحزمة. القيمة العملية للإنذار تعتمد على حاجة الفريق إلى إثبات صدور الملف عن المراجعة الحالية.

## إعادة توليد المشاريع

| المشروع | المراجعة | كود الخروج | مرشح اجتاز المحسّن | OpenSees | QA | المدادة | ضغط الرياح kPa |
|---|---|---:|---|---|---|---|---:|
| riyadh | r0 | 0 | True | PASS | PASS | Z200x2.0 | 1.029 |
| dammam | r0 | 0 | True | PASS | PASS | Z200x2.0 | 1.176 |
| riyadh | section | 0 | True | PASS | PASS | IPE140 | 1.029 |
| dammam | section | 0 | True | PASS | PASS | IPE140 | 1.176 |
| riyadh | material | 0 | True | PASS | PASS | Z200x2.0 | 1.029 |
| dammam | material | 0 | True | PASS | PASS | Z200x2.0 | 1.176 |
| riyadh | wind | 0 | True | PASS | PASS | Z200x2.0 | 1.245 |
| dammam | wind | 0 | True | PASS | PASS | Z200x2.5 | 1.423 |

## المخرجات الأصلية وضوابط الاختبار

- riyadh/material — boq_and_cost_estimate.json — concrete_grade: المرجع C35، المخرج C30.
- dammam/r0 — foundation_and_connections.json — cement_type: المرجع SRC، المخرج OPC.
- dammam/r0 — boq_and_cost_estimate.json — concrete_grade: المرجع C35، المخرج C30.
- dammam/section — foundation_and_connections.json — cement_type: المرجع SRC، المخرج OPC.
- dammam/section — boq_and_cost_estimate.json — concrete_grade: المرجع C35، المخرج C30.
- dammam/material — foundation_and_connections.json — cement_type: المرجع SRC، المخرج OPC.
- dammam/wind — foundation_and_connections.json — cement_type: المرجع SRC، المخرج OPC.
- dammam/wind — boq_and_cost_estimate.json — concrete_grade: المرجع C35، المخرج C30.

بعض ضوابط الاختبار احتاجت توحيد تسمية الخرسانة أو الأسمنت لكي يكون المتوقع متسقًا. سجلنا هذه التسويات في ملفات fixture.json، واحتفظنا بالمخرجات الأصلية وبصماتها. التسوية تخص التحكم في تجربة كشف التناقض، ولا تتضمن إعادة تسعير أو تحققًا هندسيًا مستقلًا. الأخطاء المتعمدة والنتائج الطبيعية معروضة في سجلات منفصلة.

الوحدات المستقلة في التجربة مشروعان. الـ24 حزمة مشتقة منهما، وبعض أخطائها مصطنع. النتائج تخص الحالات والحقول وقواعد الفحص المختبرة. للدراسة التالية نحتاج حزمًا معدلة من مشروع خارجي وتحديد الأثر الهندسي لكل اختلاف بمراجعة مستقلة.

[الجدول الكامل](comparison.csv) · [النتائج التفصيلية](comparison_raw.json) · [سجل توليد المشاريع](runs-r0-section-material-wind.json)
