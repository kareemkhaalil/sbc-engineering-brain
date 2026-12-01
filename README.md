# 🧠 SBC Engineering Brain (v1.0 Milestone)
**Autonomous Saudi Building Code Structural Steel Engineering, FEA Optimization & Multi-CAD Pipeline**

[![SBC Compliance](https://img.shields.io/badge/Code-SBC%20301%20%7C%20302%20%7C%20303%20%7C%20304%20%7C%20306-006C35.svg)](02_Extracted_Knowledge/)
[![Quality Gatekeeper](https://img.shields.io/badge/QA%20Gatekeeper-5%2F5%20PASS-brightgreen.svg)](engine/09_qa_gatekeeper.py)
[![Dual FEA Solver](https://img.shields.io/badge/Dual%20Solver-Pynite%20%2B%20OpenSeesPy%20(%3C0.5%25%20diff)-blue.svg)](engine/08_compare_opensees.py)
[![Pipeline Speed](https://img.shields.io/badge/Production%20Runtime-%3C%2060s%20End--to--End-orange.svg)](engine/run_project.py)

---

## 📌 Overview

**SBC Engineering Brain** is a production-grade, autonomous structural engineering and digital delivery system tailored specifically for the Kingdom of Saudi Arabia. It bridges the gap between raw architectural CAD drawings and final council-ready deliverables by automating:

1. **Arbitrary Geometry Parsing:** Ingests any arbitrary 2D/3D architectural CAD DXF (`ARCH_COLS`, `ARCH_BEAMS`, `ARCH_PURLINS`, `ARCH_SLAB`) into an interconnected structural topology graph (`geometry_graph.json`).
2. **Autonomous 3D FEA & Section Optimization:** Runs multi-iteration 3D frame analysis under full SBC load combinations (LRFD strength + Service drift/deflection limits) with automatic section pruning across standard European/AISC profiles.
3. **Substructure & Connection Design:** Computes reinforced concrete isolated footings, tie-beams, anchor bolts with concrete cone breakout checks (ACI 318-19 / SBC 304), and bolted steel moment/shear connections.
4. **CSI & Specialized Software Interoperability:** Generates native export models for **CSI SAP2000 (`.s2k`)**, **CSI SAFE (`.f2k`)**, and **IDEA StatiCa (`.json`)**.
5. **Full AutoCAD Drawing Production:** Automatically crafts 5 formal engineering drawing sheets in DXF format with localized Arabic/English title blocks, dimension callouts, and high-resolution PNG previews.
6. **Dual-Solver Cross-Verification:** Mathematically verifies internal forces, reactions, and deflections against independent solver **OpenSeesPy** with strict $\le 5.0\%$ error threshold.
7. **Saudi BOQ & Cost Estimation:** Generates detailed Bill of Quantities in Saudi Riyals (SAR) reflecting local regional market rates.
8. **Executive Deliverable Dashboard:** Synthesizes a standalone, interactive, and printable executive HTML dashboard.

---

## 🚀 1-Click Master Orchestrator

Execute the complete end-to-end production pipeline for any project using a single command:

```bash
# Run on Windows PowerShell / Terminal:
.\engine\.venv\Scripts\python.exe engine\run_project.py --project <folder_name>

# Example 1: Regular Grid Rectangular Project (Jeddah Marina)
.\engine\.venv\Scripts\python.exe engine\run_project.py --project PRJ-001_Jeddah_Marina_Room_6x8

# Example 2: Arbitrary Geometry L-Shaped Workshop (Qassim Buraidah)
.\engine\.venv\Scripts\python.exe engine\run_project.py --project PRJ-002_Qassim_LShape_Workshop
```

The orchestrator dynamically inspects the project directory:
- If `input_architectural_plan.dxf` exists $\rightarrow$ executes generic arbitrary geometry modules (`00`, `03b`, `06b`, `07b`, `08b`).
- If a regular parameterized grid is configured $\rightarrow$ executes high-speed rectangular modules (`03`, `06`, `07`, `08`).
- Strict Error Handling: If any single module fails, the pipeline aborts immediately (`Exit Code 1`).

---

## 🛡️ The 5 Quality Assurance Gates (`09_qa_gatekeeper.py`)

Every project must achieve a **100% PASS (5/5)** score across all automated quality gates before any deliverable is approved:

| Gate | Name | Engineering Rule & Compliance Criterion | Pass Condition |
| :---: | :--- | :--- | :---: |
| **Gate 1** | **Static Equilibrium Gate** | Total applied factored gravity loads must equal sum of base reactions ($\sum F_z = 0$). | Error $\le 0.50\%$ |
| **Gate 2** | **Pedestal Clearance Gate (LL-006)** | Concrete pedestal dimension must exceed steel base plate by $\ge 100\text{ mm}$ ($50\text{ mm}$ edge distance all around). | $C_p - B_p \ge 100\text{ mm}$ |
| **Gate 3** | **SAFE Completeness & Uplift Gate** | All column bases exported to CSI SAFE; anchor uplift governed by concrete breakout ($\phi T_n = 137.5\text{ kN}$). | All bases loaded & $D/C \le 1.0$ |
| **Gate 4** | **Cross-File Consistency Gate** | Sections, connection forces, and regional materials match across FEA, CAD, Notes, and BOQ without geographic contamination. | Zero mismatch |
| **Gate 5** | **Dual-Solver Verification Gate** | PyniteFEA results verified against OpenSeesPy for axial, shear, moments, and deflections. | Difference $\le 5.0\%$ |

---

## ⏱️ Production Performance & Runtimes

Measured production runtimes on standard workstation hardware (Intel Core i7, 16 GB RAM):

| Pipeline Stage | PRJ-001 (Jeddah 48 m²) | PRJ-002 (Qassim 132 m²) | Artifact Produced |
| :--- | :---: | :---: | :--- |
| **01. Architectural DXF Parser** | *(Skipped - Regular)* | 1.03 s | `geometry_graph.json` |
| **02. 3D FEA Structural Optimizer** | 44.25 s | 35.78 s | `structural_results.json` |
| **03. Foundation & Connections Engine** | 0.18 s | 0.14 s | `foundation_and_connections.json`, `ideastatica_connections_input.json` |
| **04. CSI SAP2000 Model Exporter** | 0.14 s | 0.12 s | `sap2000_model.s2k`, `safe_foundation_model.f2k` |
| **05. AutoCAD CAD Drawings & Previews** | 7.50 s | 7.77 s | 5x `.dxf` CAD drawings + 5x high-res `.png` previews |
| **06. Formal Calculation Note & Audit** | 0.51 s | 0.55 s | `Calculation_Note.docx`, `03_How_It_Was_Built_And_Audit_Trail.md` |
| **07. Dual-Solver OpenSeesPy Audit** | 0.37 s | 0.40 s | `opensees_comparison.json` |
| **08. BOQ & Cost Estimator (SAR)** | 0.14 s | 0.13 s | `boq_and_cost_estimation.json`, `BOQ_Summary.md` |
| **09. QA Gatekeeper Verification** | 0.15 s | 0.17 s | `qa_gatekeeper_report.json` (5/5 PASS) |
| **10. Executive Deliverable Dashboard** | 0.01 s | 0.00 s | `Executive_Dashboard.html` |
| **🏁 Total End-to-End Runtime** | **53.24 s** | **46.09 s** | **Complete Council-Ready Package** |

---

## 📈 Computational Scalability Benchmark (`11_scalability_benchmark.py`)

Verified scalability profile with zero equilibrium error across progressive building footprints:

| Tier | Building Classification | Footprint | Total Members | FEA Solve Time | Optimizer Time | Memory (RAM) | Equilibrium Error | Status |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **TIER-01** | Small Room / Pavilion | 100 m² | 29 | 0.027 s | 0.085 s | 91.5 MB | 0.000% | **PASS** |
| **TIER-02** | Single-Bay / L-Shape Workshop | 500 m² | 75 | 0.078 s | 0.229 s | 93.5 MB | 0.000% | **PASS** |
| **TIER-03** | Multi-Bay Industrial Warehouse | 1,500 m² | 150 | 0.141 s | 0.443 s | 96.5 MB | 0.000% | **PASS** |
| **TIER-04** | Complex Multi-Zone Steel Building | 3,000 m² | 300 | 0.311 s | 0.949 s | 101.8 MB | 0.000% | **PASS** |

---

## 📚 Institutional Knowledge & Lessons Learned

The system embeds past engineering failures and code lessons into active algorithmic constraints:

- [LL-001: Coastal Marine Corrosion (Jeddah)](03_Lessons_Learned/LL-001_Coastal_Corrosion_Jeddah.md) $\rightarrow$ Mandatory C5-M epoxy coating + SRC cement + 75mm clear cover within 5 km of sea.
- [LL-002: Concrete Over Steel Sheet Deflection](03_Lessons_Learned/LL-002_Concrete_Over_Steel_Sheet_Deflection.md) $\rightarrow$ Wet concrete ponding limit $\delta \le L/360$.
- [LL-003: Marina High Water Table Foundations](03_Lessons_Learned/LL-003_Marina_High_Water_Table_Foundations.md) $\rightarrow$ Buoyant uplift verification + continuous tie-beam grid.
- [LL-004: High Wind Uplift on Lightweight Roofs](03_Lessons_Learned/LL-004_High_Wind_Uplift_Lightweight_Roofs.md) $\rightarrow$ Strict $0.9D + 1.6W$ load combination check on purlins and anchors.
- [LL-005: Drift-Governed Frames Use X-Bracing](03_Lessons_Learned/LL-005_Drift_Governed_Frames_Use_XBracing.md) $\rightarrow$ Suggests perimeter vertical X-bracing when drift governs to reduce steel weight by 40–50%.
- [LL-006: Pedestal & Base Plate Clearance](03_Lessons_Learned/LL-006_Pedestal_BasePlate_Clearance.md) $\rightarrow$ Pedestals must be $\ge B_p + 100\text{ mm}$ to prevent concrete edge blowout.

---

## 📁 Repository Structure

```
SBC_Engineering_Brain/
├── 00_Inbox_Dropzone/          # Drop zone for architectural inputs and references
├── 01_Raw_References/          # Official SBC building codes, soil reports, and catalogs
├── 02_Extracted_Knowledge/      # Structured engineering knowledge base
├── 03_Lessons_Learned/         # Institutional engineering memory bank (LL-001 .. LL-006)
├── 04_Projects/                # Project directories
│   ├── PRJ-001_Jeddah_Marina_Room_6x8/
│   │   ├── outputs/            # DXF, PNG, docx, s2k, f2k, json, Executive_Dashboard.html
│   │   └── design_parameters.json
│   └── PRJ-002_Qassim_LShape_Workshop/
│       ├── input_architectural_plan.dxf
│       ├── geometry_graph.json
│       └── outputs/            # Full production deliverables + Executive_Dashboard.html
├── config/                     # Regional market rates and unit costs (SAR)
├── engine/                     # Production engines (00 through 11)
│   ├── run_project.py          # 1-Click Master Orchestrator
│   ├── 00_dxf_geometry_parser.py
│   ├── 03_steel_fea_optimizer.py
│   ├── 03b_general_fea_optimizer.py
│   ├── 04_foundation_and_connections.py
│   ├── 05_export_sap_s2k.py
│   ├── 06_generate_cad_dxf.py
│   ├── 06b_arbitrary_cad_dxf.py
│   ├── 07_generate_calc_note_and_audit.py
│   ├── 07b_arbitrary_calc_note_and_audit.py
│   ├── 08_compare_opensees.py
│   ├── 08b_arbitrary_opensees_compare.py
│   ├── 09_qa_gatekeeper.py
│   ├── 10_boq_and_cost_estimator.py
│   └── 11_scalability_benchmark.py
└── README.md                   # System documentation and execution guide
```

---

## 🧪 Benchmark & Baselines

Evaluation baselines in `benchmark/` and `results/` follow the progression `B0` (raw LLM, no retrieval) → `B1` (standard dense RAG + single FEA pass) → `B3` (full SBC Engineering Brain: deterministic graph parsing, institutional lessons `LL-001..LL-006`, dual-solver verification, and 6-gate QA). `B2` is reserved for an intermediate single-solver RAG+lessons ablation; see [benchmark/README.md](benchmark/README.md) for details.

---

## 📄 License

- **Codebase (`engine/`, `experiments/`):** Licensed under the [MIT License](LICENSE).
- **Benchmark Dataset (`benchmark/`):** Licensed under [CC-BY-4.0](benchmark/LICENSE-DATA).

---
*Developed with rigorous Saudi Building Code compliance by the Antigravity Structural AI Team.*
