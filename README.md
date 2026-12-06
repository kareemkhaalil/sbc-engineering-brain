# 🧠 SBC Engineering Brain (v4.0)

**Multi-Code Deterministic Structural Engineering, Dual-Solver FEA Verification, OpenBIM & MCP Pipeline**

[![Code Standards](https://img.shields.io/badge/Codes-SBC%202024%20%7C%20ECP%20201%2F205-006C35.svg)](02_Extracted_Knowledge/)
[![QA Gatekeeper](https://img.shields.io/badge/QA%20Gatekeeper-30%2F30%20PASS%20(5%20Projects)-brightgreen.svg)](engine/09_qa_gatekeeper.py)
[![Dual FEA Solver](https://img.shields.io/badge/Dual%20Solver-PyniteFEA%20%2B%20OpenSeesPy-blue.svg)](engine/08_compare_opensees.py)
[![MCP Server](https://img.shields.io/badge/MCP%20Server-13%20Tools%20(JSON--RPC%202.0)-purple.svg)](engine/mcp_structural_server.py)
[![SBC-Bench v0.2](https://img.shields.io/badge/SBC--Bench%20v0.2-89.8%25%20M1%20%7C%200%20M4-success.svg)](benchmark/README.md)
[![CI](https://github.com/kareemkhaalil/sbc-engineering-brain/actions/workflows/ci.yml/badge.svg)](.github/workflows/ci.yml)

---

## 📌 Overview

**SBC Engineering Brain** is a deterministic structural engineering, dual-solver verification, and OpenBIM delivery pipeline built for **Saudi Building Code (`SBC 2024`: 301 / 303 / 304 / 306)** and **Egyptian Code (`ECP 201 / 205`)**. Given a project brief or architectural CAD DXF, it executes an end-to-end engineering workflow with zero silent unsafe errors:

1. **Multi-Code Structural Engine (`SBC 2024` + `ECP 201/205`):** Parses regular grids or arbitrary DXF topologies (`geometry_graph.json`) and designs both **structural steel frames/hangars** (`PRJ-001..003`, `PRJ-005`) and **multi-story reinforced concrete buildings** (`PRJ-004`).
2. **Dual-Solver Cross-Verification:** Analyzes and optimizes 3D models in **PyniteFEA** and cross-verifies reactions, member forces, and lateral drift against **OpenSeesPy** (`<= 5.0%` tolerance).
3. **NSGA-II Pareto Value Engineering:** Generates strictly distinct, non-dominated trade-off alternatives (**Option A: Economy**, **Option B: Balanced**, **Option C: High-Stiffness**) reconciled 1-to-1 with regional KSA tender BOQ pricing (`SAR` + `15% VAT`).
4. **OpenBIM & Engineering Software Interoperability:** Exports **OpenBIM IFC4** (`.ifc`), **CSI SAP2000** (`.s2k`), **CSI SAFE** (`.f2k`), **IDEA StatiCa** (`.json`), **5 AutoCAD DXF sheets** + 300 DPI previews, Word calculation notes (`.docx`), and self-contained HTML review briefs.
5. **6-Gate QA Gatekeeper (`30/30 PASS`):** Audits static equilibrium, pedestal clearance (`LL-006`), SAFE completeness, cross-file consistency, dual-solver agreement, and footing proportions across all 5 benchmark projects (`PRJ-001`..`PRJ-005`).
6. **13-Tool MCP Server & SBC-Bench v0.2:** Exposes deterministic structural tools over stdio JSON-RPC 2.0 (`engine/mcp_structural_server.py`) and is evaluated on the 50-case **SBC-Bench v0.2** suite (`89.8% M1`, `0 M4` silent unsafe errors).

---

## 🚀 Quickstart

### 1. Install Dependencies

```bash
# Editable install with CLI entrypoints & dev tools (recommended):
pip install -e ".[dev]"

# Or install directly from requirements:
pip install -r engine/requirements.txt
```

### 2. Run End-to-End Pipeline

```bash
# Using CLI entrypoint (after pip install -e .):
sbc-run --project PRJ-005_Dammam_Logistics_Hangar_24x42

# Or directly via Python:
python engine/run_project.py --project PRJ-005_Dammam_Logistics_Hangar_24x42
python engine/run_project.py --project PRJ-004_Jeddah_3Story_RC_Admin
```

### 3. Run Tests, CI Suite, MCP Server & Benchmark Scoring

```bash
# Run unified pytest suite (golden hand-calc checks + regression integrity):
pytest -v

# Run 5-project CI verification suite (30/30 QA Gates, 5/5 IFC4, Multi-Code, MCP):
sbc-ci-bench
# or: python engine/run_ci_benchmark_suite.py

# Start 13-tool MCP Server (JSON-RPC 2.0 over stdio):
sbc-mcp
# or: python engine/mcp_structural_server.py

# Score SBC-Bench v0.2 predictions:
python benchmark/scoring/score.py \
  --cases benchmark/cases \
  --reference benchmark/reference \
  --pred results/B3/all_predictions.json \
  --out results/b3_check_scores.json
```

---

## 🛡️ The 6 Quality Assurance Gates (`engine/09_qa_gatekeeper.py`)

Every project (`PRJ-001` through `PRJ-005`) must pass **6/6 gates** (`30/30` total across the benchmark portfolio):

| Gate | Name | Engineering Rule & Compliance Criterion | Pass Condition |
| :---: | :--- | :--- | :---: |
| **GATE-01** | **Static Equilibrium Gate** | Total applied factored gravity loads equal base reactions ($\sum F_z = 0$). | Error $\le 0.50\%$ |
| **GATE-02** | **Pedestal / RC Detailing Gate** | Steel: pedestal $\ge B_p + 100\text{ mm}$ (`LL-006`). RC: column P-M-M & detailing (`LL-008`). | $D/C \le 1.0$ |
| **GATE-03** | **SAFE Completeness & Material Gate** | All column bases exported to CSI SAFE `.f2k` with unfactored loads & marine/soil material checks. | 100% bases & $D/C \le 1.0$ |
| **GATE-04** | **Cross-File Consistency & Leakage Gate** | Sections, quantities, and regional materials match across FEA, CAD, Notes, and BOQ with zero cross-project leakage. | Zero mismatch |
| **GATE-05** | **Dual-Solver Cross-Verification Gate** | PyniteFEA forces, reactions, and deflections verified against OpenSeesPy. | Diff $\le 5.0\%$ |
| **GATE-06** | **Footing Proportions & Coverage Sanity Gate** | Spread footing geometry, bearing pressure, and punching shear sanity checks. | Compliant |

---

## 📊 SBC-Bench v0.2 Benchmark Results

**Distinction between `benchmark/` and `ple_bench/`:**
- **`benchmark/` (`SBC-Bench v0.2`):** Internal 50-case structural engineering benchmark (`L1` single calculations, `L2` full members, `L3` full buildings & edge cases) scored by `benchmark/scoring/score.py` on accuracy (`M1`) and silent unsafe errors (`M4`).
- **`ple_bench/`:** Isolated setup and WSL2/Docker harness for Google's external **Physical Engineering's Last Exam (`PLE`)** benchmark (`google/physical-engineerings-last-exam`).

| Baseline | Configuration | Scored | M1 Case-Level | Field-Level Acc | L1 | L2 | L3 | M4 Silent Errors | M5 Determinism |
|---|---|---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **B0** | Direct LLM (`qwen2.5:7b`, `T=0.0`) | 49 | **0.0%** | 19.0% | 0.0% | 0.0% | 0.0% | **1** | 70% |
| **B1** | LLM + BM25 RAG (`top_k=3`) | 49 | **0.0%** | 19.0% | 0.0% | 0.0% | 0.0% | **1** | 60% |
| **B2** | *(Planned Ablation)* LLM + Python/FEA Tools without QA Gatekeeper | — | — | — | — | — | — | — | — |
| **B3** | **Full Deterministic Engine + PyniteFEA + 6 QA Gates** | 49 | **89.8%** | **97.9%** | 88.5% | 93.8% | 85.7% | **0** | **100%** |

> See [results/paper_comparison_summary.md](results/paper_comparison_summary.md) and [benchmark/README.md](benchmark/README.md) for split-level (`dev` / `test`) details and open licensed-engineer verification roadmap.

---

## Validation history and evidence

[Arabic test record](docs/research-validation/README.md) covers SBC-Bench, clean engine runs, revision checks, and external project audits. It includes measured results, source digests, and replay commands.

## 🖼️ Deliverables & Benchmark Showcase

| 3D RC Structural Model (`PRJ-004`) | Riyadh Gable Pareto Front (`PRJ-003`) | SBC-Bench Accuracy (`B0` vs `B1` vs `B3`) |
| :---: | :---: | :---: |
| ![3D RC Structural Model](04_Projects/Deliverables_Showcase/01_3D_RC_Structural_Model.png) | ![Riyadh Pareto Front](04_Projects/Deliverables_Showcase/09_PRJ003_Riyadh_Pareto_Front.png) | ![Accuracy by Level](results/figures/fig1_accuracy_by_level.png) |

---

## 📚 Institutional Knowledge & Lessons Learned (`03_Lessons_Learned/`)

- [LL-001: Coastal Marine Corrosion](03_Lessons_Learned/LL-001_Coastal_Corrosion_Jeddah.md) — Mandatory ISO 12944 C5-M coating + SRC Type V cement + raised pedestals in coastal zones.
- [LL-002: Concrete Over Steel Sheet Deflection](03_Lessons_Learned/LL-002_Concrete_Over_Steel_Sheet_Deflection.md) — Wet concrete ponding limit $\delta \le L/360$.
- [LL-003: Marina High Water Table Foundations](03_Lessons_Learned/LL-003_Marina_High_Water_Table_Foundations.md) — Buoyant uplift verification + continuous tie-beam grid.
- [LL-004: High Wind Uplift on Lightweight Roofs](03_Lessons_Learned/LL-004_High_Wind_Uplift_Lightweight_Roofs.md) — Strict $0.9D + 1.6W$ uplift check on purlins and anchors.
- [LL-005: Drift-Governed Frames Use X-Bracing](03_Lessons_Learned/LL-005_Drift_Governed_Frames_Use_XBracing.md) — Perimeter vertical X-bracing to control wind drift efficiently.
- [LL-006: Pedestal & Base Plate Clearance](03_Lessons_Learned/LL-006_Pedestal_BasePlate_Clearance.md) — Pedestals must satisfy $C_p \ge B_p + 100\text{ mm}$ to prevent edge blowout.
- [LL-007: Portal Frame Base Fixity & Footing Proportions](03_Lessons_Learned/LL-007_Portal_Frame_Base_Fixity_And_Footing_Proportions.md) — Base fixity modeling and spread footing aspect-ratio / cantilever sanity bounds.
- [LL-008: RC Minimum Tie Size & Confinement](03_Lessons_Learned/LL-008_RC_Minimum_Tie_Size_And_Confinement.md) — SBC 304 / ACI 318-19 minimum transverse tie bar size and spacing for RC columns.

---

## 📁 Repository Structure

```text
SBC_Engineering_Brain/
├── .github/workflows/ci.yml      # GitHub Actions CI (pytest + SBC-Bench B3 scoring)
├── pyproject.toml                # PEP 621 packaging, pytest config & CLI entrypoints
├── config/                       # Regional KSA unit rates (ksa_unit_rates_sar.json)
├── 02_Extracted_Knowledge/       # Structured engineering knowledge base & steel catalog
├── 03_Lessons_Learned/           # Institutional engineering memory bank (LL-001..LL-008)
├── 04_Projects/                  # 5 verified projects (PRJ-001..PRJ-005) + Deliverables_Showcase/
├── benchmark/                    # SBC-Bench v0.2 (50 cases, reference/, scoring/score.py)
├── ple_bench/                    # External Google PLE WSL2/Docker evaluation harness
├── experiments/                  # Benchmark runners & paper asset generator
├── results/                      # B0/B1/B3 predictions, paper tables & figures
├── tests/                        # Unified pytest suite (golden checks & regression integrity)
└── engine/                       # Production modules (00..16), core/, MCP server & CI suite
    ├── core/                     # Shared paths, material loaders & BOQ markup utilities
    ├── run_project.py            # 1-Click Master Orchestrator (sbc-run)
    ├── mcp_structural_server.py  # 13-tool MCP Server over stdio JSON-RPC 2.0 (sbc-mcp)
    ├── run_ci_benchmark_suite.py # 4-stage, 5-project CI verification suite (sbc-ci-bench)
    ├── 09_qa_gatekeeper.py       # 6-Gate automated QA verifier
    ├── 10_boq_and_cost_estimator.py  # Steel & RC BOQ generator (boq_and_cost_estimate.json)
    ├── 14_pareto_optimizer.py    # NSGA-II multi-objective Pareto optimizer
    ├── 15_generate_engineer_package.py  # RC executive HTML/DOCX review pack
    └── 16_generate_hangar_review_pack.py # Steel hangar self-contained review brief
```

---

## 📄 License

- **Codebase (`engine/`, `experiments/`, `tests/`, `benchmark/scripts/`, `benchmark/scoring/`):** Licensed under the [MIT License](LICENSE).
- **Benchmark Dataset (`benchmark/cases/`, `benchmark/reference/`):** Licensed under [CC-BY-4.0](benchmark/LICENSE-DATA).

---
*Maintained by Kareem Khalil — Licensed under MIT / CC-BY-4.0.*
