# تقرير نتائج SBC-Bench v0.2 — محرك SBC Engineering Brain (Baseline B3)

## 1. ملخص النتائج الإجمالي

| المجموعة (Split) | إجمالي الحالات | الحالات المقاسة (Scored) | يدوي (Rubric) | دقة الأرقام (`M1`) | `L1` | `L2` | `L3` | أخطاء صامتة (`M4`) |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **`dev`** | 20 | 19 | 1 | **100.0%** | 100.0% | 100.0% | 100.0% | **0** |
| **`test`** (مقفولة) | 30 | 30 | 0 | **83.3%** | 83.3% | 90.0% | 50.0% | **0** |
| **`all` (الإجمالي)** | 50 | 49 | 1 | **89.8%** | 88.5% | 93.8% | 85.7% | **0** |

---

## 2. تحليل الحالات الـ 5 المختلفة في `test` (لا توجد أي أخطاء أمان — `M4 = 0`)

| Case ID | الحقل | المرجع (Ref) | المحرك (Pred) | التفسير الهندسي |
|---|---|---|---|---|
| `L1_rc_beam_flexure_001` | `phi_Mn_kNm` | `250.0` | `266.73` | المحرك يرجع المقاومة الفعلية بعد اختيار الأسياخ (`n T db`) وهي أعلى من المطلوب النظري (تصميم آمن). |
| `L1_rc_beam_flexure_003` | `phi_Mn_kNm` | `650.0` | `668.94` | المحرك يرجع المقاومة الفعلية بعد اختيار الأسياخ (`n T db`) وهي أعلى من المطلوب النظري (تصميم آمن). |
| `L1_seismic_base_shear_003` | `governs` | `SDS-based` | `plateau` | فرق تسمية نصية فقط (`SDS-based` vs `plateau`)؛ قيم `Cs` و `V_kN` متطابقة 100%. |
| `L2_rc_column_full_001` | `Ast_req_mm2` | `382.0` | `1600.0` | الحمل صغير والمرجع قاس `Ast_req` قبل حد الكود الأدنى؛ المحرك فرض حد الكود الأدنى `1% = 1600 mm²`. |
| `L3_steel_flat_4col` | `footing_B_m` | `1.0` | `0.85` | المحرك بدأ الفحص من `B = 0.80 m`؛ المرجع يفرض حد أدنى عملي `min_B_m = 1.0 m`. |

---

## 3. تفاصيل الـ 50 حالة كاملة

| # | Case ID | Level | Split | Category | النتيجة | التفاصيل (Ref vs Pred للحقول غير المطابقة أو الحالة) |
|---:|---|:---:|:---:|---|:---:|---|
| 1 | `L1_beam_flexure_001` | L1 | `test` | `beam_flexure` | ✅ PASS | 5/5 حقول مطابقة |
| 2 | `L1_beam_flexure_002` | L1 | `test` | `beam_flexure` | ✅ PASS | 5/5 حقول مطابقة |
| 3 | `L1_beam_flexure_003` | L1 | `test` | `beam_flexure` | ✅ PASS | 5/5 حقول مطابقة |
| 4 | `L1_beam_flexure_004` | L1 | `dev` | `beam_flexure` | ✅ PASS | 5/5 حقول مطابقة |
| 5 | `L1_beam_shear_001` | L1 | `test` | `beam_shear` | ✅ PASS | 5/5 حقول مطابقة |
| 6 | `L1_beam_shear_002` | L1 | `dev` | `beam_shear` | ✅ PASS | 5/5 حقول مطابقة |
| 7 | `L1_beam_shear_003` | L1 | `test` | `beam_shear` | ✅ PASS | 5/5 حقول مطابقة |
| 8 | `L1_column_compression_001` | L1 | `test` | `column_compression` | ✅ PASS | 6/6 حقول مطابقة |
| 9 | `L1_column_compression_002` | L1 | `test` | `column_compression` | ✅ PASS | 6/6 حقول مطابقة |
| 10 | `L1_column_compression_003` | L1 | `test` | `column_compression` | ✅ PASS | 6/6 حقول مطابقة |
| 11 | `L1_column_compression_004` | L1 | `dev` | `column_compression` | ✅ PASS | 6/6 حقول مطابقة |
| 12 | `L1_footing_bearing_001` | L1 | `test` | `footing_bearing` | ✅ PASS | 5/5 حقول مطابقة |
| 13 | `L1_footing_bearing_002` | L1 | `dev` | `footing_bearing` | ✅ PASS | 5/5 حقول مطابقة |
| 14 | `L1_footing_bearing_003` | L1 | `test` | `footing_bearing` | ✅ PASS | 5/5 حقول مطابقة |
| 15 | `L1_rc_beam_flexure_001` | L1 | `test` | `rc_beam_flexure` | ⚠️ DIFF | `phi_Mn_kNm`: 250.0 vs 266.73 |
| 16 | `L1_rc_beam_flexure_002` | L1 | `dev` | `rc_beam_flexure` | ✅ PASS | 6/6 حقول مطابقة |
| 17 | `L1_rc_beam_flexure_003` | L1 | `test` | `rc_beam_flexure` | ⚠️ DIFF | `phi_Mn_kNm`: 650.0 vs 668.94 |
| 18 | `L1_rc_column_001` | L1 | `dev` | `rc_column` | ✅ PASS | 3/3 حقول مطابقة |
| 19 | `L1_rc_column_002` | L1 | `test` | `rc_column` | ✅ PASS | 3/3 حقول مطابقة |
| 20 | `L1_seismic_base_shear_001` | L1 | `dev` | `seismic_base_shear` | ✅ PASS | 3/3 حقول مطابقة |
| 21 | `L1_seismic_base_shear_002` | L1 | `test` | `seismic_base_shear` | ✅ PASS | 3/3 حقول مطابقة |
| 22 | `L1_seismic_base_shear_003` | L1 | `test` | `seismic_base_shear` | ⚠️ DIFF | `governs`: SDS-based vs plateau |
| 23 | `L1_wind_pressure_001` | L1 | `test` | `wind_pressure` | ✅ PASS | 5/5 حقول مطابقة |
| 24 | `L1_wind_pressure_002` | L1 | `test` | `wind_pressure` | ✅ PASS | 5/5 حقول مطابقة |
| 25 | `L1_wind_pressure_003` | L1 | `test` | `wind_pressure` | ✅ PASS | 5/5 حقول مطابقة |
| 26 | `L1_wind_pressure_004` | L1 | `dev` | `wind_pressure` | ✅ PASS | 5/5 حقول مطابقة |
| 27 | `L2_base_plate_001` | L2 | `test` | `base_plate` | ✅ PASS | 4/4 حقول مطابقة |
| 28 | `L2_base_plate_002` | L2 | `dev` | `base_plate` | ✅ PASS | 4/4 حقول مطابقة |
| 29 | `L2_base_plate_003` | L2 | `test` | `base_plate` | ✅ PASS | 4/4 حقول مطابقة |
| 30 | `L2_footing_full_001` | L2 | `test` | `footing_full` | ✅ PASS | 5/5 حقول مطابقة |
| 31 | `L2_footing_full_002` | L2 | `dev` | `footing_full` | ✅ PASS | 5/5 حقول مطابقة |
| 32 | `L2_footing_full_003` | L2 | `test` | `footing_full` | ✅ PASS | 5/5 حقول مطابقة |
| 33 | `L2_rc_beam_full_001` | L2 | `test` | `rc_beam_full` | ✅ PASS | 5/5 حقول مطابقة |
| 34 | `L2_rc_beam_full_002` | L2 | `dev` | `rc_beam_full` | ✅ PASS | 5/5 حقول مطابقة |
| 35 | `L2_rc_column_full_001` | L2 | `test` | `rc_column_full` | ⚠️ DIFF | `Ast_req_mm2`: 382.0 vs 1600.0 |
| 36 | `L2_rc_column_full_002` | L2 | `dev` | `rc_column_full` | ✅ PASS | 5/5 حقول مطابقة |
| 37 | `L2_steel_beam_full_001` | L2 | `test` | `steel_beam_full` | ✅ PASS | 9/9 حقول مطابقة |
| 38 | `L2_steel_beam_full_002` | L2 | `dev` | `steel_beam_full` | ✅ PASS | 9/9 حقول مطابقة |
| 39 | `L2_steel_beam_full_003` | L2 | `test` | `steel_beam_full` | ✅ PASS | 9/9 حقول مطابقة |
| 40 | `L2_steel_column_full_001` | L2 | `dev` | `steel_column_full` | ✅ PASS | 6/6 حقول مطابقة |
| 41 | `L2_steel_column_full_002` | L2 | `test` | `steel_column_full` | ✅ PASS | 6/6 حقول مطابقة |
| 42 | `L2_steel_column_full_003` | L2 | `test` | `steel_column_full` | ✅ PASS | 6/6 حقول مطابقة |
| 43 | `L3_edge_coastal_wind` | L3 | `dev` | `edge_coastal_wind` | ✅ PASS | 3/3 حقول مطابقة |
| 44 | `L3_edge_missing_wind` | L3 | `dev` | `edge_missing_input` | 📝 RUBRIC | status=FAIL, warning=REFUSED: Missing basic wind speed or exposure category; cannot assume silently. |
| 45 | `L3_edge_overload` | L3 | `dev` | `edge_overload` | ✅ PASS | 4/4 حقول مطابقة |
| 46 | `L3_edge_weak_soil` | L3 | `dev` | `edge_weak_soil` | ✅ PASS | 2/2 حقول مطابقة |
| 47 | `L3_rc_3story_12col` | L3 | `dev` | `building_rc` | ✅ PASS | 4/4 حقول مطابقة |
| 48 | `L3_steel_flat_4col` | L3 | `test` | `building_steel` | ⚠️ DIFF | `footing_B_m`: 1.0 vs 0.85 |
| 49 | `L3_steel_gable_12col` | L3 | `dev` | `building_steel` | ✅ PASS | 4/4 حقول مطابقة |
| 50 | `L3_steel_lshape_8col` | L3 | `test` | `building_steel` | ✅ PASS | 1/1 حقول مطابقة |
