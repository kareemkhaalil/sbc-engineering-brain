# Project Brief: PRJ-003 Riyadh Gable Hangar (20x30m)

## 1. Project Information
- **Project ID:** `PRJ-003_Riyadh_Gable_Hangar_20x30`
- **Project Name:** Single-Span Industrial Gable Hangar (600 m²)
- **Location:** 2nd Industrial City, Riyadh, Kingdom of Saudi Arabia (المدينة الصناعية الثانية بالرياض)
- **Facility Type:** Light Industrial Manufacturing & Logistics Warehouse
- **Design Standard:** SBC 2024 Edition (SBC 301, SBC 302, SBC 303, SBC 304, SBC 306)
- **Governing Code Layer:** `codes/sbc_2024.py` (Multi-Code Architecture)

---

## 2. Geometry & Architectural Configuration
- **Clear Transverse Span:** $20.00\text{ m}$ (Clear span without any interior columns)
- **Total Longitudinal Length:** $30.00\text{ m}$ (5 bays @ $6.00\text{ m}$ on-center)
- **Total Footprint Area:** $600.00\text{ m}^2$ ($20.0\text{ m} \times 30.0\text{ m}$)
- **Clear Eave Height ($H_{eave}$):** $7.00\text{ m}$
- **Roof Slope:** $1:10 = 10\%$ ($\theta = 5.71^\circ$)
- **Apex / Ridge Height ($H_{ridge}$):** $8.00\text{ m}$ (at centerline $X = 10.00\text{ m}$)
- **Primary Structural Framing:** Symmetrical Pitched Portal Frames @ $6.0\text{ m}$ spacing (6 portal frames total)
- **Secondary Framing:** Cold-formed Z/C purlins spaced @ $\le 1.45\text{ m}$ on sloped rafters
- **Lateral Stability System:** Rigid Portal Frames in transverse direction (X) + Perimeter Vertical Wall X-Bracing in longitudinal direction (Y) located in end bays (Bays 1 & 5).

---

## 3. Structural Loads & Environmental Conditions (SBC 301)
- **Dead Load ($D$):**
  - 75mm High-Density Polyurethane Insulated Sandwich Panel: $0.15\text{ kN/m}^2$
  - MEP, Lighting, Solar Cable Trays & Firefighting: $0.20\text{ kN/m}^2$
  - Total Superimposed Dead Load: $0.35\text{ kN/m}^2$ (Self-weight of steel members auto-calculated)
- **Roof Live Load ($L_r$):** $0.60\text{ kN/m}^2$ (SBC 301 Table 4-1 for sloped roofs $\le 10^\circ$)
- **Wind Parameters (SBC 301 Section 6.4):**
  - Region: Riyadh (الرياض)
  - Basic Wind Speed ($V$): $166\text{ km/h} = 46.11\text{ m/s}$ (3-second gust at 10m in Exposure C)
  - Exposure Category: **Exposure C** (Open industrial terrain)
  - Directionality Factor ($K_d$): $0.85$
  - Importance Factor ($I_w$): $1.0$ (Category II Standard Industrial)
  - Velocity Pressure ($q_h$): $\approx 1.058\text{ kPa}$
  - Net Horizontal Wall Pressure: $1.168\text{ kPa}$
  - Net Roof Suction Uplift (Governing): $-0.820\text{ kPa}$
- **Seismic Parameters (SBC 301 Chapter 9):**
  - Low seismic zone (Riyadh, $S_s = 0.12g, S_1 = 0.04g$, Seismic Design Category B)

---

## 4. Geotechnical & Foundations (SBC 303)
- **Soil Classification:** Class 2/3 Dense Sandy Gravel / Calcareous Rock (SBC 303 Table 4.1)
- **Net Allowable Bearing Capacity ($q_{all}$):** $200.0\text{ kPa}$ ($20.4\text{ ton/m}^2$)
- **Water Table Depth:** $> 15.0\text{ m}$ (Deep water table, zero hydrostatic uplift)
- **Foundation Type:** Reinforced Concrete Isolated Footings with bidirectional Tie-Beams (Strap/Ground Beams)
- **Concrete Grade:** C30 Ordinary Portland Cement (OPC, Type I) with $f'_c = 30\text{ MPa}$ (Inland dry ISO 12944 C3, coastal marine LL-001 not triggered).
- **Reinforcement:** Grade 60 ($f_y = 420\text{ MPa}$) with $75\text{ mm}$ clear cover to soil.
- **Pedestal Dimension Rule (LL-006):** Pedestal width must exceed base plate dimension by at least $100\text{ mm}$ ($50\text{ mm}$ all around).

---

## 5. Steel Materials & Connections (SBC 306)
- **Structural Steel Grade:** S275JR ($f_y = 275\text{ MPa}, f_u = 430\text{ MPa}, E = 200\text{ GPa}$)
- **Connections:**
  - Base Plates: 4x M24 Grade 8.8 anchor bolts with concrete cone breakout verification ($\phi T_n = 137.5\text{ kN}$).
  - Eave Moment Connection (Rafter-to-Column): Extended end-plate with 8x M24 Grade 10.9 high-strength bolts.
  - Apex Moment Connection (Rafter-to-Rafter): Flush/Extended end-plate with 6x M22 Grade 10.9 bolts.
  - Purlin Cleats: Bolted cold-formed cleats with 2x M16 Grade 8.8 bolts.
