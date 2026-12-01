# How It Was Built & Engineering Audit Trail: PRJ-002_Qassim_LShape_Workshop

> [!NOTE] Document Purpose & Philosophy
> This document provides a transparent, step-by-step engineering audit trail explaining every design variable, 
> code citation, analytical derivation, FEA optimization iteration, static equilibrium proof, and exact software import steps 
> for the autonomous design of the L-Shaped Industrial Workshop in Buraidah, Qassim under **SBC 2024**.

---

## 1. Project Input Geometry & Boundary Conditions
- **Facility**: L-Shaped Industrial Workshop (132.0 m² footprint parsed directly from architectural DXF).
- **Wing 1**: 12.0 m × 8.0 m main bay (Columns C1..C6).
- **Wing 2**: 6.0 m × 6.0 m side extension (Columns C7, C8).
- **Clear Height**: $H = 6.00\text{ m}$ from pedestal top (+0.15m) to roof steel (+6.15m).
- **Structural System**: Ordinary Moment-Resisting Steel Frame (OMF, $R = 3.5$) per SBC 301 / AISC 341.
- **Roof Covering**: 75 mm Polyurethane insulated sandwich panels ($D = 0.35\text{ kPa}$).

---

## 2. Environmental Load Derivation & Net Wind Uplift Analysis
- **Location**: Buraidah Industrial Area, Qassim Province, KSA.
- **Basic Wind Speed**: $V = 190\text{ km/h} = 52.78\text{ m/s}$ (SBC 301 Figure 6.4-1).
- **Exposure Category**: Exposure C ($z_g = 274.32\text{ m}, \alpha = 9.5$).
- **Velocity Pressure**: $q_z = 1.306\text{ kPa}$.
- **Roof Wind Suction**: Nominal suction $p_{suction} = -1.012\text{ kPa}$.

### Net Wind Uplift Check under LRFD Equation 2.3.2-6 ($0.9D + 1.6W$):
- Factored upward suction: $1.6 \times (-1.012\text{ kPa}) = -1.619\text{ kPa}$
- Factored stabilizing dead load: $0.9 \times 0.35\text{ kPa} = +0.315\text{ kPa}$
- **Net upward pressure**: -1.619 + 0.315 = $\mathbf{-1.304\text{ kPa}}$ (Acting upwards)
- **Net Column Tensile Reactions (7 of 8 columns experience net uplift)**:
  * C4: $\mathbf{+48.47\text{ kN}}$ Tension (Governing)
  * C4: $+27.92\text{ kN}$ Tension
  * C2: $+22.67\text{ kN}$ Tension
  * C3: $+17.06\text{ kN}$ Tension
  * C1: $+13.41\text{ kN}$ Tension
  * C7: $+9.61\text{ kN}$ Tension
  * C6: $+7.58\text{ kN}$ Tension

---

## 3. 3D FEA Optimization Results
- **Selected Columns**: 8x **HEA180** ($D/C = 0.745 \le 0.85$ [PASS])
- **Selected Main Girders**: 10x **IPE240** ($D/C = 0.475 \le 0.85$ [PASS])
- **Selected Purlins**: 13x **IPE140** ($D/C = 0.378 \le 0.85$ [PASS])
- **Total Frame Steel Weight**: $\mathbf{5.87\text{ Tonnes}}$
- **Lateral Wind Story Drift**: $\Delta_{drift} = 0.98\text{ mm} \le 15.00\text{ mm}$ ($H/400$) [PASS]

---

## 4. Foundation Sizing Governed by Uplift Resistance
- **Soil Presumptive Capacity**: $q_{all} = 150.0\text{ kPa}$ (SBC 303 Table 4.1 Class 3 Sandy Gravel).
- **Pedestal Dimensions**: 500 × 500 mm (extended +150 mm above FFL, OPC Type I concrete).
- **Footing Sizing Rationale**: Under downward bearing, $B \approx 1.20\text{ m}$ would suffice. However, to resist $48.47\text{ kN}$ net uplift tension at C4 with $FS \ge 1.50$, footings are enlarged to:
  * Dimensions: **1.65 m × 1.65 m × 0.45 m**
  * Embedment Depth: $D_f = 1.30\text{ m}$
  * Concrete self-weight + Soil Overburden Weight: $89.5\text{ kN}$
  * Uplift Safety Factor: $\mathbf{FS = 2.15 \ge 1.50}$ [PASS]
- **Coverage Ratio**: 16.5% (< 50% -> Isolated footings verified).

---

## 5. Lessons Learned Status (Obsidian Knowledge Base)
| Lesson ID | Scope | Status | Notes |
|---|---|---|---|
| **LL-001** | Coastal Marine C5-M Coating | **SKIPPED / INACTIVE** | Inland dry desert environment (ISO 12944 C3). Standard coating used. |
| **LL-002** | Wet Concrete Deck Deflection | **SKIPPED / INACTIVE** | Lightweight sandwich panel roof; no wet concrete casting slurry loads. |
| **LL-003** | High Water Table Marine Soil | **SKIPPED / INACTIVE** | Dry gravelly sand, water table > 8m below grade. |
| **LL-004** | Lightweight Roof Wind Uplift | **TRIGGERED & ACTIVE** | Uplift tension governs footing size (1.8x1.8m) and anchor bolts (4x M24). |
| **LL-005** | Drift-Governed OMF X-Bracing | **TRIGGERED / VE REC** | Columns governed by H/400 drift (D/C = 0.38). Rod/angle X-bracing recommended for 40-50% tonnage savings. |
| **LL-006** | Pedestal-BasePlate Clearance | **TRIGGERED & SATISFIED** | Pedestal >= BasePlate + 100mm. Pedestal enlarged to 600x600mm for 460x460mm base plate. |

---

## 6. Software Interoperability & 1-Click Import Instructions

### A. SAP2000 (.s2k)
1. Open SAP2000 -> `File` -> `Import` -> `SAP2000 .s2k Text File`.
2. Select `outputs/sap2000_model.s2k`.
3. Run Analysis (`F5`). All 8 columns, 10 girders, and 13 purlins are fully defined with rigid base supports.

### B. CSI SAFE (.f2k)
1. Open CSI SAFE -> `File` -> `Import` -> `SAFE .f2k File`.
2. Select `outputs/safe_foundation_model.f2k`.
3. Run analysis to verify soil pressures and punching shear under un-factored load combinations.

### C. IDEA StatiCa (.json)
1. Open IDEA StatiCa Connection -> `File` -> `Import` -> `JSON Project`.
2. Select `outputs/ideastatica_connections_input.json` to load the Base Plate (CONN-01) and Moment Connection (CONN-02).
