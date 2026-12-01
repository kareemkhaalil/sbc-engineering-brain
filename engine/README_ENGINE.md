# ⚙️ محرك العقل الهندسي (Local Agent-Native PDF Indexer & Constraint Engine)

تم تحويل هذا المحرك إلى **نظام محلي بالكامل 100% (Zero-API-Key / Agent-Native)**:
- لا حاجة لـ `GEMINI_API_KEY` أو ملفات `.env` أو مكتبات اتصال خارجية.
- وكيل الذكاء الاصطناعي (Antigravity Agent) هو أمين المكتبة والمحلل الإنشائي الحتمي مباشرة.
- يقوم السكريبت المحلي `01_ingest_references.py` بفهرسة واستخلاص نصوص ملفات PDF صفحة بصفحة بدقة عالية وسرعة فائقة باستخدام `PyMuPDF` (`fitz`).

---

## 📦 متطلبات التشغيل المحلي
المكتبات مثبتة ومجهزة داخل البيئة الافتراضية المحلية `engine/.venv`:
```bash
cd engine
.\.venv\Scripts\pip install -r requirements.txt
```
الحزم الأساسية:
- `pymupdf` (محرك القراءة وفهرسة النصوص)
- `pdfplumber` (استخراج الجداول المعقدة)
- `pyyaml` (معالجة Frontmatter والمخططات)
- `pydantic` (التحقق الصارم من صحة البيانات)

---

## 🚀 طريقة التشغيل

### الخطوة 1: فهرسة مراجع PDF محلياً
ضع أي ملفات PDF داخل `01_Raw_References/` ثم شغّل:
```powershell
.\engine\.venv\Scripts\python.exe engine\01_ingest_references.py "01_Raw_References\SBC_Codes"
```
**ماذا يفعل السكريبت؟**
- يستخرج نصوص الصفحات مع حفظ أرقام الصفحات الحقيقية بصيغة `[Page X]`.
- يولد ملف جدول المحتويات `toc.txt` لكل مستند.
- يحفظ الفهرس الكامل داخل مجلد كاش خفي: `engine/.pdf_cache/<pdf_name>/full_text.txt`.
- يسجل التجزئة (`sha256`) في `ingested_manifest.json` لمنع تكرار المعالجة إذا لم يتغير الملف.

### الخطوة 2: استخلاص المعرفة وتوليد معطيات المشروع
يقوم الوكيل الذكي (Antigravity) بالبحث اللحظي في الفهرس المحلي، ومطابقة متطلبات الكود السعودي (SBC 2024)، والربط مع ذاكرة الأخطاء (`03_Lessons_Learned/`) لتوليد:
1. `design_parameters.json`: ملف JSON حتمي دقيق لتغذية سكريبتات `SAP2000` و `SAFE` و `AutoCAD`.
2. `01_Extracted_Parameters_Pending_Approval.md`: وثيقة Obsidian للمهندس لمراجعة المصادر واعتماد الأرقام.
