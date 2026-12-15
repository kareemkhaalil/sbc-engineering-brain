# دليل نشر المرحلة الأولى (arXiv + Overleaf + Zenodo DOI + GitHub Release)

هذا الدليل يشرح خطوة بخطوة رفع حزمة المرحلة الأولى الجاهزة الآن في أقل من **15 دقيقة** وبصفر تكلفة.

---

## 1) معاينة وتوليد ملف الـ PDF على Overleaf (دقيقتين — مجاني)
حزمة الرفع الجاهزة موجودة في:
`dist/arxiv_submission.zip` (تحتوي على `main.tex` ومجلد `figures/` بالرسوم الثلاثة بدقة 300 DPI).

1. افتح [https://www.overleaf.com](https://www.overleaf.com) وسجّل دخولك.
2. اضغط **New Project → Upload Project** وارفع الملف `dist/arxiv_submission.zip`.
3. سيقوم Overleaf تلقائياً بعمل Compile وعرض الـ PDF الكامل (6 أقسام + 5 جداول + 3 رسوم بيانية + قسم صريح للـ Limitations).
4. في أول ملف `main.tex` (السطر 15)، يمكنك إضافة بريدك الإلكتروني الأكاديمي/الشخصي أو رقم **ORCID** الخاص بك قبل التحميل.

---

## 2) إصدار DOI رسمي للمشروع والـ Benchmark على Zenodo (3 دقائق — مجاني)
وجود **Zenodo DOI** داخل ورقة arXiv وفي طلب زمالة OpenAI يعطي توثيقاً علمياً دائماً لكودك ولـ `SBC-Bench v0.4`:

1. تأكد أن مستودع GitHub (`kareemkhaalil/sbc-engineering-brain`) مضبوط على **Public** (ودمج فرع `feat/atomic-mcp-kernel` في `main` أو عمل Release منه).
2. افتح [https://zenodo.org](https://zenodo.org) وسجّل دخول بحساب **GitHub**.
3. من قائمة حسابك أعلى اليمين اختر **GitHub**، وفعّل الزر (On) بجوار مستودع `sbc-engineering-brain`.
4. ارجع لصفحة المستودع على GitHub → اضغط **Releases → Draft a new release** → اكتب Tag مثل `v0.4.0-stage1` واضغط **Publish release**.
5. خلال دقيقة سيقرأ Zenodo ملف `.zenodo.json` تلقائياً ويصدر لك رقم **DOI رسمي دائم** (مثل `10.5281/zenodo.XXXXXXX`) — ضعه في مقدمة أو خلاصة `main.tex`!

---

## 3) الرفع على arXiv.org (10 دقائق — مجاني)
1. افتح [https://arxiv.org](https://arxiv.org) وسجّل حساب باحث (لو أول مرة ترفع في تصنيف `cs.AI` أو `cs.CE` قد يطلب منك arXiv إما بريد جامعي/مؤسسي أو **Endorsement** بسيط من باحث سبق له النشر في نفس التصنيف؛ تصنيف **`cs.CE` — Computational Engineering, Finance, and Science** كتصنيف أساسي مع `cs.AI` كتصنيف ثانوي هو الأنسب والأدق لورقتك).
2. اضغط **START NEW SUBMISSION**.
3. ارفع الملف `dist/arxiv_submission.zip` مباشرة (arXiv يبني الـ PDF من ملف `main.tex` والرسوم تلقائياً — وهذا سبب تجهيزنا لـ `.zip` مسطح بدون حزم معقدة).
4. راجع معاينة الـ PDF التي يولّدها arXiv، املأ العنوان والملخص من بداية `main.tex`، واضغط **Submit**.

---

## 4) ماذا بعد المرحلة الأولى (خطة المرحلة الثانية لمجلة Q1)؟
بمجرد نزول رابط الـ Preprint ورابط الـ DOI:
- ضع الرابطين فوراً في سيرتك الذاتية وفي تقديم **OpenAI Foundation Fellowship**.
- للمرحلة الثانية (ترقية الورقة لمجلة Q1 مثل *Automation in Construction* أو *Advanced Engineering Informatics*):
  1. مراجعة يدوية مستقلة من مهندس إنشائي مرخّص لعينة من 20–25 حالة وتعديل أي بند لزم.
  2. توسيع حالات الـ 3D غير الآمنة من 17 إلى 50+ حالة لتضييق فترات الثقة (Wilson CI).
  3. تشغيل موديل تجاري رائد واحد على الأقل (Claude / GPT / Gemini Pro) ومقارنته مع `Qwen2.5-14B/32B` لقياس كم يُغلق من فجوة الـ 80% Orchestration Gap، وإعادة قياس التكرارية `M5` عند `temperature = 0.7`.
