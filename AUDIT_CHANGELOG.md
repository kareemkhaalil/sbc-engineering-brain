# Repository Audit Changelog (`sbc-engineering-brain`)

Comprehensive log of the 4-phase repository security, engineering data integrity, architecture, and documentation audit.

---

## Summary of Audit Phases

### Phase 1 — Security Purge, Legal Hygiene & Deduplication (`71f092b`)
- **Third-Party Binary & License Purge:** Removed `04_Projects/PRJ-001_Jeddah_Marina_Room_6x8/outputs/SAAAPPP22-CR54875DD/` (`SentinelRMSCore.dll`, `lservrc`, `level.txt`, `Instructions.txt`).
- **Hardened `.gitignore`:** Added strict ignore rules for `.env`, `*.dll`, `*.exe`, `lservrc`, `SAAAPPP*`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.mypy_cache/`, `.venv/`, `*.egg-info/`, and `*.zip`.
- **Licensing & Scratch Cleanup:** Added root `LICENSE` (MIT) alongside `benchmark/LICENSE-DATA` (CC-BY-4.0), removed `engine/scratch_generate_visuals.py` and `experiments/sbc_bench_kaggle_bundle.zip` (replaced with [`experiments/build_kaggle_bundle.py`](experiments/build_kaggle_bundle.py)), and deduplicated `ci_verification_report.json` to repository root.

### Phase 2 — Engineering Data Integrity & Cost Reconciliation (`e4a4aab`)
- **`PRJ-005` Pareto & BOQ Reconciliation ([`engine/14_pareto_optimizer.py`](engine/14_pareto_optimizer.py), [`engine/16_generate_hangar_review_pack.py`](engine/16_generate_hangar_review_pack.py)):**
  - Expanded `col_candidates` (`HEA240..340`, `HEB220..340`) and `rafter_candidates` (`IPE330..600`) to include the governing `HEA320 / IPE450` design, eliminating duplicate Option B/C rows and reconciling Option A 1-to-1 with the KPI Card and BOQ.
- **`PRJ-004` Reinforced Concrete BOQ Fix ([`engine/10_boq_and_cost_estimator.py`](engine/10_boq_and_cost_estimator.py)):**
  - Added dedicated `REINFORCED_CONCRETE` quantity takeoff (C35 SRC superstructure `118.80 m³`, C30/C35 substructure `63.79 m³`, C15 blinding `18.31 m³`, Grade 60 rebar `20.15 t`, formwork `792.00 m²`, earthworks, and RC roof waterproofing `120.00 m²`), removing erroneous steel/sandwich-panel/anchor-bolt items.
- **Baseline Documentation:** Documented `B0`, `B1`, `(B2 Planned Ablation)`, and `B3` across `README.md`, `benchmark/README.md`, `results/RESEARCH_AND_ENGINEERING_LOG.md`, and `experiments/generate_paper_assets.py`.

### Phase 3 — Polish Fixes, Shared Core, Packaging & CI/CD (`ef35c9b`)
- **Phase-2 Polish:** Moved RC unit rates (`480.0`, `75.0`, `95.0`) into [`config/ksa_unit_rates_sar.json`](config/ksa_unit_rates_sar.json), recomputed combined RC rebar density (`110.3 kg/m³`) and BUA rate (`360.0 m²`) in [`04_Projects/PRJ-004_Jeddah_3Story_RC_Admin/outputs/BOQ_Summary.md`](04_Projects/PRJ-004_Jeddah_3Story_RC_Admin/outputs/BOQ_Summary.md), regenerated `PRJ-004_Engineer_Review_Report.docx` / `.html`, and parameterized [`engine/16_generate_hangar_review_pack.py`](engine/16_generate_hangar_review_pack.py).
- **Binary & Directory Cleanup:** Removed unused `00_Inbox_Dropzone/` and duplicate `.ifc`/`.f2k` files in `04_Projects/Deliverables_Showcase/`; clarified `benchmark/` vs `ple_bench/` in [`ple_bench/README.md`](ple_bench/README.md).
- **Packaging & Shared Core:** Created [`pyproject.toml`](pyproject.toml) (CLI entrypoints `sbc-run`, `sbc-mcp`, `sbc-ci-bench`), [`engine/core/`](engine/core/__init__.py) (`paths.py`, `materials.py`, `boq_utils.py`), [`tests/`](tests/test_regression_integrity.py), and [`.github/workflows/ci.yml`](.github/workflows/ci.yml).
- **Expanded CI Coverage:** Added `PRJ-005_Dammam_Logistics_Hangar_24x42` to [`engine/run_ci_benchmark_suite.py`](engine/run_ci_benchmark_suite.py) (`30/30` QA Gates, `5/5` IFC4).

### Phase 4 — Final Verification, README v4.0 Overhaul & Handoff
- Rewrote root [`README.md`](README.md) from `v1.0 Milestone` to `v4.0` with accurate badges, Quickstart, 6 QA Gates, SBC-Bench v0.2 results, Deliverables Showcase, and repository tree.
- Verified `pyproject.toml`, `.github/workflows/ci.yml`, `pytest -v`, `run_ci_benchmark_suite.py`, `benchmark/scoring/score.py`, and Git-tracked file inventory.

---

## Before / After Metrics

### 1. Git-Tracked Repository Inventory
- **Tracked Files:** `419` files
- **Git-Tracked Size:** `28.41 MB`
- **Forbidden Tracked Files (`.dll`, `.exe`, `.zip`, `.pdf`, `lservrc`, `.env`):** `0`

### 2. `PRJ-005` Pareto & BOQ Reconciliation
| Option | Before Audit | After Audit |
|---|---|---|
| **KPI Card & BOQ** | `46.662 t` \| `865,408.20 SAR` | `46.66 t` (`42.42 t` base + 10%) \| `865,408.20 SAR` (`858.54 SAR/m²`) |
| **Option A — Economy** | `HEB300 / IPE450` \| `45.15 t` base \| `901,876.63 SAR` \| `29.53 mm` | `HEA320 / IPE450` \| `46.66 t` total \| `865,408.20 SAR` \| `29.53 mm` \| `D/C 0.826` |
| **Option B — Balanced** | `HEB300 / IPE500` \| `49.14 t` base \| `955,176.65 SAR` \| `24.01 mm` | `HEA340 / IPE450` \| `47.81 t` total \| `879,300.94 SAR` \| `26.26 mm` \| `D/C 0.758` |
| **Option C — High-Stiffness** | Duplicate of Option B (`HEB300 / IPE500`) | `HEB320 / IPE500` \| `55.60 t` total \| `974,011.99 SAR` \| `21.43 mm` \| `D/C 0.676` |

### 3. `PRJ-004` Reinforced Concrete BOQ Summary
- **Direct Cost:** `255,402.38 SAR` (Items `01–08`: C35 SRC `118.80 m³`, C30/C35 `63.79 m³`, C15 `18.31 m³`, Grade 60 Rebar `20.15 t`, Formwork `792.00 m²`, Excavation `248.98 m³`, Backfill `168.08 m³`, RC Roof Waterproofing `120.00 m²`)
- **Overheads (10%) + Profit (10%) + VAT (15%):** `97,052.91 SAR`
- **Grand Tender Total:** `352,455.29 SAR` (`979.04 SAR/m²` over `360.0 m²` BUA)

---

## Verification Command Outputs

- **`pytest -v`:** `9 passed in 1.52s`
- **`python engine/run_ci_benchmark_suite.py`:**
  - Stage 1 (QA Gatekeeper): `30/30 QA Gates Compliant (100% PASS)` across `PRJ-001`..`PRJ-005`
  - Stage 2 (Multi-Code): `SBC 2024` (`6.62 t`) vs `ECP 201/205` (`5.87 t`) PASS
  - Stage 3 (OpenBIM IFC4): `5/5 IFC4 Models Valid & Revit/Tekla Ready`
  - Stage 4 (MCP Server stdio): `7/7` JSON-RPC checks PASS (`13` tools registered)
- **`benchmark/scoring/score.py`:**
  - `B0`: `M1 = 0.0%`, `M4 silent errors = 1 ['L3_edge_overload']`
  - `B1`: `M1 = 0.0%`, `M4 silent errors = 1 ['L3_edge_overload']`
  - `B3`: `M1 = 89.8%` (`L1: 88.5%`, `L2: 93.8%`, `L3: 85.7%`), `M4 silent errors = 0 []`

---

## Manual Git Steps Remaining for Repository Owner

If `SAAAPPP22-CR54875DD` was ever committed to earlier Git history before Phase 1 (`71f092b`) and you want to purge it from history before pushing to GitHub:

```bash
# 1. Install git-filter-repo (if not installed):
pip install git-filter-repo

# 2. Purge the removed third-party directory from all historical commits:
git filter-repo --invert-paths --path 04_Projects/PRJ-001_Jeddah_Marina_Room_6x8/outputs/SAAAPPP22-CR54875DD --force

# 3. Re-add remote (if stripped by filter-repo) and force-push main:
git remote add origin https://github.com/kareemkhaalil/sbc-engineering-brain.git
git push -u origin main --force
```
