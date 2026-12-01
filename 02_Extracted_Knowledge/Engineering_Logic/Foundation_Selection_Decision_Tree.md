---
type: decision_tree
domain: "foundations"
tags: [logic, optimization, safe, foundations]
---

# 🌳 شجرة قرار اختيار نظام الأساسات (Deterministic Logic)

بدلاً من التخمين، يطبق المحرك الهندسي القواعد التالية بعد سحب ردود الأفعال (`Reactions: P, Mx, My, Vx, Vy`) من `SAP2000`:

1. **حساب المساحة المبدئية المطلوبة لكل قاعدة منفصلة:**
   $$A_{	ext{req}, i} = rac{P_{	ext{service}, i}}{q_{	ext{all}}} 	imes 1.25 	ext{ (عامل مبدئي للعزوم)}$$
2. **حساب نسبة تغطية القواعد لمسطح المبنى ($ho_f$):**
   $$ho_f = rac{\sum A_{	ext{req}, i}}{A_{	ext{footprint}}}$$
3. **اتخاذ القرار الهندسي:**
   - **إذا كانت $ho_f \ge 0.50$** (أو حدث تداخل هندسي بين القواعد، أو كان الهبوط المتفاوت `Differential Settlement` أكبر من المسموح) $\leftarrow$ **لبشة مسلحة (`Mat / Raft Foundation`)**.
   - **إذا كانت $ho_f < 0.50$ وكانت هناك عزوم أفقية معتبرة (رياح/زلازل) أو تربة ساحلية ردم** $\leftarrow$ **قواعد منفصلة مربوطة بشدادات (`Isolated Footings with Tie/Strap Beams`)** لامتصاص العزوم وتقليل الهبوط المتفاوت وتثبيت الأعمدة ضد الحركة الأفقية.
   - **إذا كانت التربة ضعيفة جداً ($q_{	ext{all}} < 75	ext{ kPa}$)** $\leftarrow$ يرفع المحرك تحذير فوري للمهندس لدراسة **إحلال التربة (Soil Replacement)** أو **الخوازيق (Piles)**.

## الروابط المرتبطة
- [[SBC_303_Soils_And_Foundations]]
- [[LL-003_Marina_High_Water_Table_Foundations]]
