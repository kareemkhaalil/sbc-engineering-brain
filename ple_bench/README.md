# PLE Competition Kit (`agy-gemini`) — Setup & Experiment Workspace

هذا المجلد مخصص لتجربة وتجهيز **PLE Competition Kit** باستخدام `agy-gemini` بشكل معزول تماماً عن باقي ملفات المشروع.

> **التمييز عن `benchmark/`:**
> - `benchmark/` (`SBC-Bench v0.2`): معيار التحقق الداخلي للمشروع المكوّن من **50 حالة هندسية** (L1/L2/L3) وفق أكواد SBC/AISC/ACI مع مقاييس M1–M6.
> - `ple_bench/`: بيئة تجهيز وتشغيل تحدي **Physical Engineering's Last Exam (PLE)** الخارجي من Google (`google/physical-engineerings-last-exam`) داخل WSL2 + Docker.

## حالة الجهاز الحالية (تم فحصها)
- **الرام (RAM):** 15.87 GB (مناسب لتشغيل Task واحدة في المرة `--tasks <id>`).
- **WSL2:** مفعّل (`Default Version: 2`)، لكن **لا يوجد أي توزيعة Linux مثبتة حتى الآن**.
- **Docker Desktop:** **غير مثبت** بعد.
- **المساحة المتاحة:**
  - قرص `C:`: **18.52 GB** فقط متاحة ⚠️ (غير كافية لـ WSL2 + Docker + صور الـ Containers).
  - قرص `F:`: **92.06 GB** متاحة ✅ (مناسب جداً لنقل بيانات Docker و WSL عليه).

> [!IMPORTANT]
> **لماذا لا يعمل `ple` مباشرة على Windows أو داخل `/mnt/f`؟**
> الـ Kit يتطلب Linux + Docker daemon محلي، ويفشل (`kit check` يرفض) إذا كان المستودع على `/mnt/c` أو `/mnt/f` بسبب `core.symlinks=false` واختلاف نهاية الأسطر (CRLF).
> لذلك، هذا المجلد يحتوي على ملفات التجهيز والسكربتات، بينما الـ clone والتشغيل الفعلي يكون داخل نظام ملفات WSL2 (`~/ple` و `~/agy-gemini`).

---

## الخطوة 1: تجهيز Windows (مرة واحدة)

### 1.1 ضبط ذاكرة WSL2 (`.wslconfig`)
أنشئ الملف `C:\Users\kareem khalil\.wslconfig` بالمحتوى التالي (لتخصيص 13 GB من الرام لـ WSL2):

```ini
[wsl2]
memory=13GB
processors=8
```

### 1.2 تثبيت Ubuntu على WSL2
افتح PowerShell كـ Administrator ونفّذ:

```powershell
wsl --install -d Ubuntu
```

بعد انتهاء التثبيت (قد يطلب إعادة تشغيل)، افتح **Ubuntu** من قائمة Start وأنشئ اسم المستخدم وكلمة المرور.

### 1.3 تثبيت Docker Desktop (مع حفظ البيانات على `F:`)
1. حمّل وثبّت **Docker Desktop for Windows** من الموقع الرسمي.
2. من الإعدادات:
   - **General:** فعّل `Use the WSL 2 based engine`.
   - **Resources → WSL Integration:** فعّل `Ubuntu`.
   - **Resources → Advanced → Disk image location:** غيّر المسار إلى مجلد على `F:` (مثلاً `F:\DockerData`) حتى لا يمتلئ قرص `C:`.

---

## الخطوة 2: تجهيز الـ Kit داخل Ubuntu (WSL2)

بعد فتح Ubuntu والتأكد من أن Docker يعمل (`docker run hello-world`)، انسخ ملف الإعداد وشغّله داخل WSL2:

```bash
cp "/mnt/f/canopy rebrand/ai/system/SBC_Engineering_Brain/SBC_Engineering_Brain/ple_bench/setup-wsl.sh" ~/setup-wsl.sh
sed -i 's/\r$//' ~/setup-wsl.sh
bash ~/setup-wsl.sh
```

---

## الخطوة 3: المفاتيح (Keys) والاختبار

1. اقبل شروط الـ dataset على Hugging Face:
   https://huggingface.co/datasets/google/physical-engineerings-last-exam
2. أنشئ Read Token من Hugging Face، ومفتاح Gemini API مجاني من Google AI Studio:
   https://aistudio.google.com/apikey
3. ضع المفاتيح في `~/ple/local.env` (انظر [local.env.example](file:///f:/canopy%20rebrand/ai/system/SBC_Engineering_Brain/SBC_Engineering_Brain/ple_bench/local.env.example)).
4. نفّذ الفحص وأول تجربة:

```bash
cd ~/ple
uv run python -m kit check ../agy-gemini --env-file local.env
uv run python eval/run.py ../agy-gemini --env-file local.env --tasks wind-diaphragm-shear
```
