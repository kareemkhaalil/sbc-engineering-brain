---
project_id: "PRJ-002_Qassim_LShape_Workshop"
project_title: "Industrial Workshop Building (L-Shaped 132 m²)"
location: "Buraidah Industrial Area, Al-Qassim Region, Kingdom of Saudi Arabia"
building_type: "Industrial Workshop / Equipment Maintenance Facility"
clear_height_m: 6.0
footprint_area_m2: 132.0
structural_system: "L-Shaped 3D Steel Frame with Isolated Reinforced Concrete Footings"
mode: "preliminary_sizing_pending_review"
engineer_approved: false
review_status: "PENDING_LICENSED_ENGINEER_REVIEW"
date: "2026-11-21"
governing_codes:
  - "SBC 301 (2024/2018) - Structural Loading and Wind Criteria"
  - "SBC 303 (2024/2018) - Soil Mechanics and Foundations"
  - "SBC 304 (2024/2018) - Concrete Structures"
  - "SBC 306 (2024/2018) - Structural Steel Design (AISC 360-16 / LRFD)"
---

# 🏭 مشروع ورشة صيانة صناعية على شكل L ببريدة - القصيم (PRJ-002)

## 1. توصيف المشروع (Project Overview)
إنشاء ورشة صناعية بمخطط أفقي غير منتظم على شكل حرف **L** بمدينة بريدة (المنطقة الصناعية)، منطقة القصيم.
يتألف المبنى من جناح رئيسي بأبعاد $12.0\text{ m} \times 8.0\text{ m}$ ($96\text{ m}^2$) ملحق به جناح جانبي بأبعاد $6.0\text{ m} \times 6.0\text{ m}$ ($36\text{ m}^2$)، بإجمالي مساحة مسقوفة تبلغ **$132.0\text{ m}^2$**، بارتفاع صافي $6.0\text{ m}$، يرتكز على **8 أعمدة فولاذية** وقواعد منفصلة.

---

## 2. البيانات الهندسية المعتمدة (Design Criteria)

### أ. الموقع والمناخ (Site & Environmental Criteria)
- **الموقع:** المنطقة الصناعية ببريدة، القصيم، المملكة العربية السعودية.
- **سرعة الرياح الأساسية ($V$):** **$190\text{ km/h}$** ($52.78\text{ m/s}$) طبقاً لـ `SBC 301 Section 6.4.1, Figure 6.4-1, Page 70`.
- **فئة التعرض للرياح (Exposure Category):** **Exposure C** (أراضي صناعية مفتوحة مستوية).
- **معامل اتجاهية الرياح ($K_d$):** $0.85$.
- **معامل أهمية المنشأ ($I$):** $1.0$ (Category II - Industrial Workshop).
- **البيئة والتآكل:** بيئة جافة داخلية صناعية (**ISO 12944 Category C3 - Medium**).
  - *تأكيد الدروس المستفادة:* لا ينطبق نظام الحماية البحري الشديد C5-M الخاص بجدة (`LL-001` مُلغى لعدم وجود بيئة ساحلية).
  - التشطيب: دهان إيبوكسي صناعي (Epoxy primer + Polyurethane topcoat) بسماكة كلية $160\ \mu\text{m}$.

### ب. التربة والأساسات (Geotechnical & Foundations)
- **تصنيف التربة:** رمل بحصى / حصى رملي (Sandy Gravel - GW/GP).
- **قدرة التحمل الافتراضية المسموحة ($q_{all}$):** **$150.0\text{ kPa}$** طبقاً لـ `SBC 303 Table 4.1 Class 3`.
- **دراسة الحساسية:** $175.0\text{ kPa}$.
- **منسوب التأسيس ($D_f$):** $-1.30\text{ m}$ تحت الصفر المعماري.
- **المياه الجوفية:** جافة وعميقة جداً (> 6.0 م)، ولا توجد مياه جوفية مرتفعة أو أملاح بحرية (`LL-003` مُلغى).
- **نوع الإسمنت للقواعد:** إسمنت بورتلاندي عادي (Type I OPC) مع خرسانة $f'_c = 30\text{ MPa}$.

### ج. الأحمال الإنشائية (Structural Gravity Loads)
- **تغطية السقف (Roof Covering):** ألواح ساندوتش بانل عازلة 75 مم خفيفة الوزن ($0.15\text{ kN/m}^2$).
- **التجهيزات والإنارة (MEP & Lighting):** $0.20\text{ kN/m}^2$.
- **إجمالي الحمل الميت للسقف ($D$):** **$0.35\text{ kN/m}^2$** (حمولة ميتة خفيفة جداً تزيد من حساسية الرفع بالرياح).
- **الحمل الحي للسطح غير المستغل ($L_r$):** **$0.60\text{ kN/m}^2$** طبقاً لـ `SBC 301 Table 4.1`.

---

## 3. التحدي الإنشائي الحاكم: قوى الشد والرفع بالرياح (Net Wind Uplift)
نظراً للجمع بين سرعة الرياح العالية جداً في القصيم ($190\text{ km/h}$) والوزن الذاتي الخفيف جداً للسقف الساندوتش بانل ($0.35\text{ kN/m}^2$):
- سينشأ ضغط شفط ورفع رأسي صافٍ (**Net Uplift Suction**) على السقف والأعمدة والقواعد تحت تركيبة الرفع الحاكمة:
  $$0.9 D + 1.6 W$$
- يجب التحقق الصارم من:
  1. استقرار القواعد ضد الانقلاب والرفع بمعامل أمان $FS_{uplift} \ge 1.50$ من الوزن الذاتي للقاعدة وردم التربة.
  2. تصميم مسامير التثبيت (Anchor Bolts) وصفائح القواعد (Base Plates) على تحمل الشد المباشر وقوى القص المشتركة.
  3. استقرار المدادات والكمرات ضد الانبعاج الجانبي الالتوائي (LTB) في حالة الشفط العكسي.

---

## 4. شبكة الربط بالمعرفة والدروس المستفادة (Obsidian Knowledge Links)
- [[SBC_301_Loads_And_Wind_Seismic]]
- [[SBC_303_Soils_And_Foundations]]
- [[SBC_306_Steel_Structures]]
- [[LL-001_Coastal_Corrosion_Jeddah]] -> **INACTIVE (Skipped - Non-marine inland C3 environment)**
- [[LL-002_Concrete_Over_Steel_Sheet_Deflection]] -> **INACTIVE (Skipped - Lightweight sandwich panel roof, no heavy concrete topping)**
- [[LL-003_Marina_High_Water_Table_Foundations]] -> **INACTIVE (Skipped - Deep dry sandy gravel soil, no marine water table)**
- [[LL-004_High_Wind_Uplift_Lightweight_Roofs]] -> **TRIGGERED & ACTIVE (Qassim 190 km/h wind vs 0.35 kPa dead load causes Net Tension)**
