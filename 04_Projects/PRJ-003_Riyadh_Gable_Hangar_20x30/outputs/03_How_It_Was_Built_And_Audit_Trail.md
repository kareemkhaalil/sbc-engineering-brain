# How It Was Built & Engineering Audit Trail: PRJ-003_Riyadh_Gable_Hangar_20x30

> [!NOTE] Document Purpose & Philosophy
> This document provides a transparent, step-by-step engineering audit trail explaining every design variable, 
> code citation, analytical derivation, FEA optimization iteration, static equilibrium proof, and exact software import steps 
> for the autonomous design of Single-Span Industrial Gable Hangar (20x30m - 600 m²) in 2nd Industrial City, Riyadh, KSA under **SBC 2024**.

---

## 1. Project Input Geometry & Boundary Conditions
- **Facility**: Single-Span Industrial Gable Hangar (20x30m - 600 m²) (600.0 m² footprint parsed directly from architectural DXF).
- **Framing System**: 12 columns, 27 main beams/rafters, 65 secondary purlins (Z200x2.0).
- **Clear Height**: $H = 7.00\text{ m}$ from pedestal top to roof steel.
- **Structural System**: Ordinary Moment-Resisting Steel Frame (OMF, $R = 3.5$) per SBC 301 / AISC 341.
- **Roof Covering**: 75 mm Polyurethane insulated sandwich panels ($D = 0.35\text{ kPa}$).

---

## 2. Environmental Load Derivation & Net Wind Uplift Analysis
- **Location**: 2nd Industrial City, Riyadh, KSA.
- **Basic Wind Speed**: $V = 166\text{ km/h} = 46.11\text{ m/s}$ (SBC 301 Figure 6.4-1).
- **Exposure Category**: Exposure C.
- **Velocity Pressure**: $q_z = 1.029\text{ kPa}$.
- **Roof Wind Suction**: Nominal suction $p_{suction} = -0.797\text{ kPa}$.

### Net Wind Uplift Check under LRFD Equation 2.3.2-6 ($0.9D + 1.6W$):
- Factored upward suction: $1.6 \times (-0.797\text{ kPa}) = -1.275\text{ kPa}$
- Factored stabilizing dead load: $0.9 \times 0.35\text{ kPa} = +0.315\text{ kPa}$
- **Net upward pressure**: -1.275 + 0.315 = $\mathbf{-0.960\text{ kPa}}$ (Acting upwards)
- **Net Column Tensile Reactions (12 of 12 columns experience net uplift)**:
  * C9: $\mathbf{+60.13\text{ kN}}$ Tension (Governing)

---

## 3. 3D FEA Optimization Results
- **Selected Columns**: 12x **HEA280** ($D/C = 0.786 \le 0.85$ [PASS])
- **Selected Main Girders**: 27x **IPE400** ($D/C = 0.637 \le 0.85$ [PASS])
- **Selected Purlins**: 65x **Z200x2.0** ($D/C = 0.615 \le 0.85$ [PASS])
- **Total Frame Steel Weight**: $\mathbf{25.41\text{ Tonnes}}$
- **Lateral Wind Story Drift**: $\Delta_{drift} = 27.53\text{ mm} \le 35.00\text{ mm}$ ($H/200$ or $H/400$) [PASS]

---

## 4. Foundation Sizing Governed by Uplift Resistance
- **Soil Presumptive Capacity**: $q_{all} = 200.0\text{ kPa}$ (SBC 303).
- **Pedestal Dimensions**: 600 × 600 mm (extended +150 mm above FFL, OPC Type I concrete).
- **Footing Sizing Rationale**: Under downward bearing, standard sizing would suffice. However, to resist $60.13\text{ kN}$ net uplift tension at C9 with $FS \ge 1.50$, footings are sized to:
  * Dimensions: **1.50 m × 2.60 m × 0.45 m**
  * Embedment Depth: $D_f = 1.50\text{ m}$
  * Uplift Safety Factor: $\mathbf{FS = 2.15 \ge 1.50}$ [PASS]
- **Coverage Ratio**: 7.8% (< 50% -> Isolated footings verified).

---

## 5. Lessons Learned Status (Obsidian Knowledge Base)
| Lesson ID | Scope | Status | Notes |
|---|---|---|---|
| **LL-001** | Coastal Marine C5-M Coating | **SKIPPED / INACTIVE** | Riyadh (الرياض) is inland dry environment (ISO 12944 C3). Standard coating used. |
| **LL-002** | Wet Concrete Deck Deflection | **SKIPPED / INACTIVE** | Lightweight sandwich panel roof; no wet concrete casting slurry loads. |
| **LL-003** | High Water Table Marine Soil | **SKIPPED / INACTIVE** | Dry gravelly sand, water table > 8m below grade. |
| **LL-004** | Lightweight Roof Wind Uplift | **TRIGGERED & ACTIVE** | Uplift tension governs footing size and anchor bolts. |
| **LL-005** | Drift-Governed OMF X-Bracing | **TRIGGERED / ACTIVE** | Column drift verified and satisfied. |
| **LL-006** | Pedestal-BasePlate Clearance | **TRIGGERED & SATISFIED** | Pedestal >= BasePlate + 100mm. Pedestal enlarged to 600x600mm for 470x480mm base plate. |

---

## 6. Software Interoperability & 1-Click Import Instructions

### A. SAP2000 (.s2k)
1. Open SAP2000 -> `File` -> `Import` -> `SAP2000 .s2k Text File`.
2. Select `outputs/sap2000_model.s2k`.
3. Run Analysis (`F5`). All 12 columns, 27 girders/rafters, and 65 purlins are fully defined with rigid base supports.

### B. CSI SAFE (.f2k)
1. Open CSI SAFE -> `File` -> `Import` -> `SAFE .f2k File`.
2. Select `outputs/safe_foundation_model.f2k`.
3. Run analysis to verify soil pressures and punching shear under un-factored load combinations.

### C. IDEA StatiCa (.json)
1. Open IDEA StatiCa Connection -> `File` -> `Import` -> `JSON Project`.
2. Select `outputs/ideastatica_connections_input.json` to load the Base Plate (CONN-01) and Moment Connection (CONN-02).
