# How It Was Built & Engineering Audit Trail: PRJ-005_Dammam_Logistics_Hangar_24x42

> [!NOTE] Document Purpose & Philosophy
> This document provides a transparent, step-by-step engineering audit trail explaining every design variable, 
> code citation, analytical derivation, FEA optimization iteration, static equilibrium proof, and exact software import steps 
> for the autonomous design of PRJ-005 Dammam Logistics Hangar 24x42 (24x42m - 1008 m²) in Dammam, KSA under **SBC 2024**.

---

## 1. Project Input Geometry & Boundary Conditions
- **Facility**: PRJ-005 Dammam Logistics Hangar 24x42 (24x42m - 1008 m²) (1008.0 m² footprint parsed directly from architectural DXF).
- **Framing System**: 16 columns, 30 main beams/rafters, 119 secondary purlins (Z200x2.0).
- **Clear Height**: $H = 8.00\text{ m}$ from pedestal top to roof steel.
- **Structural System**: Ordinary Moment-Resisting Steel Frame (OMF, $R = 3.5$) per SBC 301 / AISC 341.
- **Roof Covering**: 75 mm Polyurethane insulated sandwich panels ($D = 0.35\text{ kPa}$).

---

## 2. Environmental Load Derivation & Net Wind Uplift Analysis
- **Location**: Dammam, KSA.
- **Basic Wind Speed**: $V = 175\text{ km/h} = 48.61\text{ m/s}$ (SBC 301 Figure 6.4-1).
- **Exposure Category**: Exposure C.
- **Velocity Pressure**: $q_z = 1.176\text{ kPa}$.
- **Roof Wind Suction**: Nominal suction $p_{suction} = -0.911\text{ kPa}$.

### Net Wind Uplift Check under LRFD Equation 2.3.2-6 ($0.9D + 1.6W$):
- Factored upward suction: $1.6 \times (-0.911\text{ kPa}) = -1.458\text{ kPa}$
- Factored stabilizing dead load: $0.9 \times 0.35\text{ kPa} = +0.315\text{ kPa}$
- **Net upward pressure**: -1.458 + 0.315 = $\mathbf{-1.143\text{ kPa}}$ (Acting upwards)
- **Net Column Tensile Reactions (16 of 16 columns experience net uplift)**:
  * C13: $\mathbf{+130.18\text{ kN}}$ Tension (Governing)

---

## 3. 3D FEA Optimization Results
- **Selected Columns**: 16x **HEA320** ($D/C = 0.826 \le 0.85$ [PASS])
- **Selected Main Girders**: 30x **IPE450** ($D/C = 0.758 \le 0.85$ [PASS])
- **Selected Purlins**: 119x **Z200x2.0** ($D/C = 0.696 \le 0.85$ [PASS])
- **Total Frame Steel Weight**: $\mathbf{42.42\text{ Tonnes}}$
- **Lateral Wind Story Drift**: $\Delta_{drift} = 29.53\text{ mm} \le 40.00\text{ mm}$ ($H/200$ or $H/400$) [PASS]

---

## 4. Foundation Sizing Governed by Uplift Resistance
- **Soil Presumptive Capacity**: $q_{all} = 150.0\text{ kPa}$ (SBC 303).
- **Pedestal Dimensions**: 650 × 650 mm (extended +150 mm above FFL, OPC Type I concrete).
- **Footing Sizing Rationale**: Under downward bearing, standard sizing would suffice. However, to resist $130.18\text{ kN}$ net uplift tension at C13 with $FS \ge 1.50$, footings are sized to:
  * Dimensions: **1.85 m × 3.35 m × 0.45 m**
  * Embedment Depth: $D_f = 1.50\text{ m}$
  * Uplift Safety Factor: $\mathbf{FS = 2.15 \ge 1.50}$ [PASS]
- **Coverage Ratio**: 9.8% (< 50% -> Isolated footings verified).

---

## 5. Lessons Learned Status (Obsidian Knowledge Base)
| Lesson ID | Scope | Status | Notes |
|---|---|---|---|
| **LL-001** | Coastal Marine C5-M Coating | **SKIPPED / INACTIVE** | Dammam, KSA is inland dry environment (ISO 12944 C3). Standard coating used. |
| **LL-002** | Wet Concrete Deck Deflection | **SKIPPED / INACTIVE** | Lightweight sandwich panel roof; no wet concrete casting slurry loads. |
| **LL-003** | High Water Table Marine Soil | **SKIPPED / INACTIVE** | Dry gravelly sand, water table > 8m below grade. |
| **LL-004** | Lightweight Roof Wind Uplift | **TRIGGERED & ACTIVE** | Uplift tension governs footing size and anchor bolts. |
| **LL-005** | Drift-Governed OMF X-Bracing | **TRIGGERED / ACTIVE** | Column drift verified and satisfied. |
| **LL-006** | Pedestal-BasePlate Clearance | **TRIGGERED & SATISFIED** | Pedestal >= BasePlate + 100mm. Pedestal enlarged to 650x650mm for 510x500mm base plate. |

---

## 6. Software Interoperability & 1-Click Import Instructions

### A. SAP2000 (.s2k)
1. Open SAP2000 -> `File` -> `Import` -> `SAP2000 .s2k Text File`.
2. Select `outputs/sap2000_model.s2k`.
3. Run Analysis (`F5`). All 16 columns, 30 girders/rafters, and 119 purlins are fully defined with rigid base supports.

### B. CSI SAFE (.f2k)
1. Open CSI SAFE -> `File` -> `Import` -> `SAFE .f2k File`.
2. Select `outputs/safe_foundation_model.f2k`.
3. Run analysis to verify soil pressures and punching shear under un-factored load combinations.

### C. IDEA StatiCa (.json)
1. Open IDEA StatiCa Connection -> `File` -> `Import` -> `JSON Project`.
2. Select `outputs/ideastatica_connections_input.json` to load the Base Plate (CONN-01) and Moment Connection (CONN-02).
