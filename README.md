# Atomic Structural MCP Kernel (`SBC_Engineering_Brain`)

[![Preprint DOI](https://img.shields.io/badge/Preprint%20DOI-10.6084%2Fm9.figshare.35320138-blue)](https://doi.org/10.6084/m9.figshare.35320138)

**Versioned Canonical IR, Topology & Mechanism Validators, Dual-Solver 3D FEA (`PyniteFEA` + `OpenSeesPy`), Deterministic Code Compliance (`SBC 301/303/304/306`, `AISC 360-16`, `ACI 318-14`), and CSI Round-Trip Interoperability (`.s2k` / `.f2k`)**

> **Stage-1 Preprint:** *From Silent False-PASS to Deterministic Refusal: An Atomic Structural MCP Kernel and Safety-First Benchmark for LLM-Orchestrated Structural Engineering* — [https://doi.org/10.6084/m9.figshare.35320138](https://doi.org/10.6084/m9.figshare.35320138)

---

## Overview

`SBC_Engineering_Brain` (`feat/atomic-mcp-kernel`) provides a **general-purpose, deterministic structural engineering kernel** exposed over **Model Context Protocol (MCP / JSON-RPC 2.0)**. Instead of letting an LLM hallucinate engineering math or write brittle single-solver FEA scripts, the LLM acts strictly as an orchestrator over 20 atomic, versioned, physics-verified tools:

1. **Canonical Structural IR (`kernel/ir/schema.py`, `store.py`):** Pydantic v2 `StructModel` with immutable versioned snapshots, rollback, token-efficient summaries, and strict separation of **physical members (`DesignGroup`)** from **analytical FEA segments (`Member1D`)**. Zero `if project_type` hacks.
2. **Pre-Solve Topology, Stability & No-Silent-Assumptions Gates (`kernel/ir/validators.py`):** Graph BFS connectivity (catches floating sub-structures), 3D T-junction unsplit-member detection, torsion spin, collinear pinned-support mechanisms, duplicate members, coplanar overlapping foundation/slab shells, and mandatory refusal on missing site inputs (`V_ms`, `exposure_category`, `SDS/SD1`, `soil_bearing_kpa`).
3. **Generalized 3D Dual-Solver (`kernel/solver/dual_solver.py`, `opensees_worker.py`):** Builds and solves every `StructModel` independently in **PyniteFEA** and **OpenSeesPy** (`LINEAR` and `P_DELTA` + AISC Ch. C notional loads + `MemberPointLoad` + `Shell2D` subgrade springs), enforcing:
   - **6-DOF Global Equilibrium Gate:** `<= 0.1%` (`LINEAR`) / `<= 0.25%` (`P_DELTA`).
   - **Dual-Solver Parity Gate:** `<= 1.0%` (`LINEAR`) / `<= 2.0%` (`P_DELTA`).
4. **Deterministic Code-Checking Engine (`kernel/design/`):** Fully decoupled from `benchmark/`:
   - **Steel (`aisc360.py`, `base_plate.py`):** AISC 360-16 / SBC 306 Ch. D/E/E7/F/G/H biaxial interaction, LTB over physical `DesignGroup`s, serviceability deflection, and AISC DG1 base plates (`max(m, n, λ·n')`).
   - **Reinforced Concrete (`aci318.py`):** SBC 304-18 / ACI 318-14 beam flexure/shear/torsion threshold + column biaxial `P-Mx-My` Bresler interaction.
   - **Foundations (`foundations.py`):** SBC 303-18 / 304-18 bearing, partial contact (`e > B/6`), high water-table buoyancy, uplift & overturning (`FS >= 1.5`), punching with unbalanced moment (`γv·Mu`), and automatic Mat/Raft promotion (`> 55%` footprint).
   - Every compliance output enforces `review_status: "PENDING_LICENSED_ENGINEER_REVIEW"`.
5. **Single-Source-of-Truth Commercial Exporters (`kernel/exporters/`):** Pure IR-driven **CSI SAP2000 (`.s2k`)** and **CSI SAFE (`.f2k`)** exporters with automated round-trip syntax/re-solve verification.
6. **65-Case Research Benchmark & Real Ablation Harness (`benchmark/eval_harness.py`):**
   - `50` audited **SBC-Bench v0.4** cases (L1/L2/L3 + edge cases with verified SBC 301/303/304/306 clauses).
   - `12` **Blind-Adversarial-3D** non-templated scenarios (`P-Δ`, split-rafter `DesignGroup`, net uplift/overturning, 12m cantilever space truss, combined footing, biaxial RC `P-Mx-My`, torsional spandrel, buoyancy, slender angle, and 3 missing-input refusal traps).
   - `3` **Topology-Trap-3D** models (floating purlins, unsplit T-junction, overlapping foundation shells).

---

## Quickstart

```powershell
# 1. Run full test suite (IR, Dual-Solver, Code Checkers, Unseen 3D Generality, MCP, Decoupling, CSI Round-Trip)
& "engine\.venv\Scripts\python.exe" -m pytest -v

# 2. Launch 20-tool Atomic Structural MCP Server (stdio JSON-RPC 2.0)
& "engine\.venv\Scripts\python.exe" -m kernel.mcp_server

# 3. Replay 100% Real (Non-Mocked) 65-Case Ablation Study
& "engine\.venv\Scripts\python.exe" -m benchmark.eval_harness --tier B3-Oracle --runs 1 --out-dir benchmark/results/real_ablation
```

See [REPRODUCIBILITY.md](REPRODUCIBILITY.md) for environment setup, Kaggle 2×T4 free GPU instructions (`experiments/kaggle_run_b0_b3.ipynb`), and explicit scope/limitations.
