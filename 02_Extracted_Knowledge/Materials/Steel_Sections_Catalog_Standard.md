---
type: material_catalog
status: "verified_standard_catalog"
tags: [materials, steel, catalog, optimization, properties]
source: "ArcelorMittal / Euronorm Standard Sections Database (steel_sections_db.json)"
---

# 🏗️ قاعدة بيانات القطاعات الفولاذية القياسية (European Standard Steel Sections)

تم توثيق وتضمين كافة الخصائص الميكانيكية والهندسية الكاملة (`A, Ix, Iy, Wx_el, Wx_pl, Wy_el, Wy_pl, rx, ry, h, b, tw, tf, J`) في الملف المرجعي الحتمي:
`02_Extracted_Knowledge/Materials/steel_sections_db.json`

## ملخص القطاعات المتاحة لمحرك التحسين (Optimization Candidates)

### 1. قطاعات الأعمدة القياسية (HEA / HEB Columns)
- **HEA Series:** `HEA160`, `HEA180`, `HEA200`, `HEA220`, `HEA240`, `HEA260`, `HEA280`, `HEA300`
- **HEB Series:** `HEB160`, `HEB180`, `HEB200`, `HEB220`, `HEB240`, `HEB260`, `HEB280`, `HEB300`
- تُفضل قطاعات HEA/HEB للأعمدة لمقاومتها العالية لعزوم الانبعاج ثنائية المحور (`rx, ry متقاربة نسبياً`).

### 2. قطاعات الكمرات الرئيسية والمدادات (IPE Beams & Purlins)
- **IPE Series:** `IPE120`, `IPE140`, `IPE160`, `IPE180`, `IPE200`, `IPE220`, `IPE240`, `IPE270`, `IPE300`, `IPE330`, `IPE360`, `IPE400`
- تُستخدم قطاعات `IPE` بكفاءة اقتصادية عالية في الكمرات المعرضة للانحناء حول المحور القوي ($I_x / \text{Weight}$).

## القواعد الحاكمة لاختيار القطاعات
- **الحد الأقصى لنسبة الإجهاد:** $D/C \le 0.85$ لهامش التآكل الساحلي.
- **حد الترخيم تحت الحمل الحي:** $L/360$ لمنع تشريخ السقف الخرساني.
- **حد الترخيم الكلي:** $L/240$.
- **حد الإزاحة الجانبية:** $H/400$.
