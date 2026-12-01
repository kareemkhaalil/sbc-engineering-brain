# How It Was Built & Engineering Audit Trail: PRJ-001

> [!NOTE] Document Purpose & Philosophy
> This document provides a transparent, step-by-step engineering audit trail explaining every design variable, 
> code citation, analytical derivation, FEA optimization iteration, static equilibrium proof, and exact software import steps 
> for the autonomous design of the Jeddah Marina Equipment Room under **SBC 2024**.

---

## 1. Project Input Geometry & Boundary Conditions
- **Facility**: Single-story electrical & mechanical equipment room.
- **Footprint**: $W = 6.00\text{ m}$ (Width along X) $\times L = 8.00\text{ m}$ (Length along Y).
- **Clear Height**: $H = 5.00\text{ m}$ from top of concrete pedestal (+0.40m) to top of steel beams (+5.40m).
- **Structural Framing System**: Ordinary Steel Moment-Resisting Frame (OMF, R = 3.5) with fixed column bases to govern 5.0m lateral wind drift.
- **Location & Environment**: Jeddah Marina (Coastal Shoreline, ISO 12944 **Category C5-M** Very High Marine Corrosivity).

---

## 2. Analytical Verification of Roof Plate & Purlin Spacing
The project brief specifies a **6 mm flat steel plate (S275)** supporting a **100 mm in-situ concrete slab**.

### Governing Wet Concrete Casting Load:
- Self-weight of 100mm plain concrete ($24\text{ kN/m}^3$): $w_{conc} = 2.40\text{ kN/m}^2$
- Self-weight of 6mm steel plate: $w_{plate} = 0.471\text{ kN/m}^2$
- Construction live load during pouring: $w_{const} = 1.050\text{ kN/m}^2$
- **Total Wet Service Load**: $w_{wet} = 3.921\text{ kN/m}^2 = 0.003921\text{ N/mm}^2$

### Continuous Plate Flexural Deflection Derivation:
- Flexural Rigidity: $D = \frac{E t^3}{12 (1 - \nu^2)} = \frac{205,000 \times 6.0^3}{12 (1 - 0.3^2)} = 4.055 \times 10^6\text{{ N}}\cdot\text{{mm}}$
- Deflection Formula for Continuous Span: $\Delta = \frac{1}{384} \frac{w s^4}{D}$
- For **Purlin Spacing $s = 1.0\text{ m}$ ($1000\text{ mm}$)**:
  $$\Delta = \frac{1}{384} \times \frac{0.003921 \times 1000^4}{4.055 \times 10^6} = 2.58\text{ mm}$$
- **Allowable Deflection Limit ($L/360$)**: $\Delta_{allow} = \frac{1000}{360} = 2.78\text{ mm}$
- **Outcome**: $2.58\text{ mm} \le 2.78\text{ mm}$ (Utilization $92.8\%$). **PASS** without any temporary shoring props!

---

## 3. SBC 2024 Environmental Loads Breakdown

### A. SBC 301 Wind Pressure (Exposure D):
- Basic Wind Speed & LRFD Factor: $V = 152\text{ km/h}$ ($42.2\text{ m/s}$) per SBC 301 Section 6.4.1 / Figure 6.4-1 with $1.6W$ LRFD load combination factor.
- Exposure Category: **D** (Coastal Shoreline, $K_z = 1.03$ at $z = 5.0\text{ m}$).
- Directionality Factor: $K_d = 0.85$ | Topographic Factor: $K_{zt} = 1.0$ | Gust Factor: $G = 0.85$.
- Velocity Pressure: $q_z = 0.613 \times K_z \times K_{zt} \times K_d \times V^2 = 0.956\text{ kPa}$.
- Net Lateral Wall Pressure: $p_{net} = q_z \times G \times (C_p^{windward} - C_p^{leeward}) = 1.056\text{ kPa}$.
- Roof Uplift Suction: $p_{uplift} = -0.569\text{ kPa}$.

### B. SBC 301 Seismic Equivalent Lateral Force (ELF):
- Spectral Accelerations (Jeddah Marina): $S_s = 0.18g$, $S_1 = 0.06g$.
- Site Class D Factors: $F_a = 1.6$, $F_v = 2.4$.
- Design Accelerations: $S_{DS} = 0.192g$, $S_{D1} = 0.096g$.
- Seismic Response Coefficient: $C_s = 0.0549$.
- Seismic Effective Weight: $W_{seismic} = 185.76\text{ kN}$ | **Base Shear**: $V_{base} = 10.19\text{ kN}$.

---

## 4. FEA Optimization Convergence & Section Selection Audit
The deterministic optimizer systematically iterated through standard European hot-rolled profiles (HEA, HEB, IPE).

### Why Lighter Iterations Failed:
1. **Iteration 01-16 (Columns HEA180)**: *FAILED* on coastal durability rule ([LL-001](file:///f:/canopy%20rebrand/ai/system/SBC_Engineering_Brain/SBC_Engineering_Brain/03_Lessons_Learned/LL-001_Jeddah_Coastal_Corrosion.md)). Flange thickness $t_f = 9.5\text{ mm} < 10.0\text{ mm}$.
2. **Iteration 17-20 (Columns HEA200 / Beams IPE240)**: *FAILED* on 8m girder total deflection ($\Delta = 51.9\text{ mm} > 33.3\text{ mm}$).
3. **Iteration 21-28 (Columns HEA200 / Beams IPE270)**: *FAILED* on 8m girder total deflection ($\Delta = 34.8\text{ mm} > 33.3\text{ mm}$).
4. **Iteration 29-31 (Columns HEA200 / Beams IPE300 / Purlins IPE140..180)**: *FAILED* on purlin total deflection under strict $W/240 = 25.0\text{ mm}$ (IPE180 had $\Delta = 28.0\text{ mm} > 25.0\text{ mm}$).
5. **Iteration 32 (Columns HEA200 / Beams IPE300 / Purlins IPE200)**: **PASSED ALL CHECKS!**
   - Total Steel Weight: **3.27 Tonnes**.
   - Max Column Stress Ratio: $D/C = 0.683 \le 0.85$.
   - Max Beam Stress Ratio: $D/C = 0.678 \le 0.85$.
   - Purlin Total Deflection: $\Delta = 18.98\text{ mm} \le 25.00\text{ mm}$ ($W/240$).
   - Girder Total Deflection: $\Delta = 30.41\text{ mm} \le 33.33\text{ mm}$ ($L/240$).
   - Lateral Wind Story Drift: $\Delta_{drift} = 8.36\text{ mm} \le 12.50\text{ mm}$ ($H/400$).

---

## 5. Law of Conservation of Force: Equilibrium Proof
- **Sum of Applied Vertical Loads (LRFD_2)**: $270.91\text{ kN}$
- **Sum of Base Support Reactions**: $270.91\text{ kN}$
- **Equilibrium Error**: **0.0000%** (Error $< 0.001\%$ confirms 100% mathematical closure).

---

## 6. Foundation & Connection Engineering Specifications

### A. Foundation System (SBC 303 & LL-003):
- **System**: 4 Isolated Square Footings (1.40m x 1.40m x 0.45m).
- **Soil Bearing**: $q_{max} = 42.3\text{ kPa} \le q_{all} = 100.0\text{ kPa}$ (Safety Factor $\ge 3.0$).
- **Reinforcement**: T16 @ 150 mm c/c Bottom Mesh, Both Ways (Concrete Cover = 75 mm).
- **Pedestals**: 500x500 mm, Total Height 900 mm (+150 mm above FFL per LL-001).
- **Continuous Tie Beams**: 300x500 mm closed perimeter ring (4 T16 Top + 4 T16 Bottom, T8 @ 150mm stirrups per LL-003).

### B. Steel Connections:
- **CONN-01 (Base Plate)**: 390x400x20 mm S275JR plate, 4x M24 HDG anchors (350mm embedment), 50mm non-shrink grout.
- **CONN-02 (Beam Moment End-Plate)**: Extended End Plate 420x200x20 mm S275JR, 8x M22 Grade 10.9 pre-tensioned bolts, 8mm flange welds, 6mm web welds (Governing $M = 30.32\text{ kN}\cdot\text{m}$, $V = 59.26\text{ kN}$, $N = 9.02\text{ kN}$).
- **CONN-03 (Purlin Shear Cleat)**: L100x100x8 mm angle (L=120mm) with 2x M16 bolts in slotted holes ($V_{Ed} = 18.2\text{ kN}, V_{Rd} = 65.4\text{ kN}, D/C = 0.28\text{ PASS}$).

---

## 7. Software Import & Verification Instructions for the Engineer

### 1-Click SAP2000 Verification (`sap2000_model.s2k`):
1. Open **CSI SAP2000** (v20 or newer).
2. Go to **File -> Import -> SAP2000 .s2k Text File**.
3. Select `04_Projects/PRJ-001_Jeddah_Marina_Room_6x8/outputs/sap2000_model.s2k`.
4. Click **Run Analysis** (F5). All linear static load cases (`DEAD`, `LIVE`, `WIND_X`, `WIND_Y`, `SEISMIC_X`, `SEISMIC_Y`) and 12 combinations will run without errors or warnings.

### 1-Click CSI SAFE Verification (`safe_foundation_model.f2k`):
1. Open **CSI SAFE** (v20 / v21).
2. Go to **File -> Import -> SAFE .f2k Text File**.
3. Select `04_Projects/PRJ-001_Jeddah_Marina_Room_6x8/outputs/safe_foundation_model.f2k`.
4. Notice the unfactored point loads applied to the 4 corner points with positive sign for uplift and negative for downward gravity.
5. Run Analysis & Design to inspect soil bearing pressures and punching shear ratios.

### IDEA StatiCa Verification (`ideastatica_connections_input.json`):
1. Open **IDEA StatiCa Connection**.
2. Use the open JSON import tool to populate `CONN-01` and `CONN-02` geometry, sections, bolt configurations, and exact FEA nodal forces.
3. Run stress-strain and buckling verification to confirm bolt and weld safety margins.

---

## 8. Summary of Deliverable Package
| File Name | Format | Description |
| :--- | :--- | :--- |
| `Calculation_Note.docx` | MS Word | Formal Engineering Calculation Note with embedded plots and SBC citations |
| `03_How_It_Was_Built_And_Audit_Trail.md` | Markdown | Technical audit trail and Obsidian knowledge node |
| `01_Axes_And_Columns.dxf` | AutoCAD | Grid layout, column marks C1..C4, pedestal dimensions |
| `02_Foundations_And_TieBeams.dxf` | AutoCAD | Foundation plan F1, continuous tie beams TB1, rebar sections |
| `03_Roof_Framing_Plan.dxf` | AutoCAD | Main girders IPE300, purlins IPE200 @ 1.0m, sag rods, 6mm plate note |
| `04_Vertical_Section.dxf` | AutoCAD | Structural elevation with datums, -1.20m footing, +0.40m pedestal, 5.0m height |
| `05_Steel_Connection_Details.dxf` | AutoCAD | Connection details CONN-01 (base plate), CONN-02 (moment), CONN-03 (cleat) |
| `sap2000_model.s2k` | CSI S2K | 1-click importable structural model for SAP2000 |
| `safe_foundation_model.f2k` | CSI F2K | 1-click importable foundation model for CSI SAFE |
| `ideastatica_connections_input.json` | JSON | Connection geometry & governing forces for IDEA StatiCa |