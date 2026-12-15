# Reproducibility & Scope Guide

This document describes how to reproduce all automated tests, real 65-case ablation tables, CSI `.s2k`/`.f2k` round-trip checks, and free Kaggle 2×T4 live LLM evaluations (`B0`–`B3-Live`) reported for the **Atomic Structural MCP Kernel**.

---

## 1. Software Environment

- **Primary Kernel & PyniteFEA Environment:** Python `>=3.11` (`engine/.venv`) with `PyniteFEA`, `pydantic>=2`, `shapely`, `matplotlib`, `pytest`.
- **OpenSeesPy Verification Worker:** Python `3.12` (`engine/.venv312`) with `openseespy` (automatically invoked via subprocess by `kernel/solver/dual_solver.py` if `openseespy` is not natively installed in the host interpreter; on Linux/Kaggle Python 3.11/3.12, both `PyniteFEA` and `openseespy` run in-process).

---

## 2. One-Command Verification Suite

```powershell
# Full pytest verification (IR, Phase 1.5, Phase 2 Adversarial, Unseen 3D Generality, MCP, Decoupling, Round-Trip)
& "engine\.venv\Scripts\python.exe" -m pytest -v

# Zero benchmark-to-kernel coupling audit (must return 0 matches)
Select-String -Path kernel\*.py,kernel\*\*.py -Pattern "benchmark\."

# 100% Real (Non-Mocked) 65-Case Controlled Ablation Study
& "engine\.venv\Scripts\python.exe" -m benchmark.eval_harness --tier B3-Oracle --runs 1 --out-dir benchmark/results/real_ablation
```

---

## 3. Free Live Multi-Model Evaluation on Kaggle (2×T4 30 GB VRAM)

No paid API keys are required to reproduce the live `B0`–`B3-Live` experiments:
1. Open [experiments/kaggle_run_b0_b3.ipynb](experiments/kaggle_run_b0_b3.ipynb) in Kaggle with **Accelerator: GPU T4 x2** and **Internet: On**.
2. The notebook installs `PyniteFEA`, `openseespy`, and `Ollama`, pulls open-weights tool-calling models (`qwen2.5:32b-instruct-q4_K_M` and `qwen2.5:14b-instruct`), and executes:
   - Full 65-case evaluation (`--tier B0 B1 B2 B3-Live --runs 1`, `temperature=0.0`).
   - Stratified 15-case repeatability study (`--limit 15 --runs 3`) for metric **M5**.
   - Automatic JSONL checkpoint/resume so interrupted sessions never lose progress.
   - Publication-ready LaTeX tables (`results_b0_b3.tex`, `ablation.tex`, `b2_taxonomy.tex`) and 300-DPI plots in `paper_artifacts/`.

---

## 4. Explicit Scope & Limitations (Aligned with Paper Section 6)

**Covered (General-Purpose across arbitrary 3D geometries):**
- 3D static linear and second-order `P-Δ` + AISC Ch. C notional-load analysis of steel frames, space trusses, portal hangars, and multi-story RC frames.
- Member releases, local-axis beta angles, physical `DesignGroup` vs. analytical `Member1D` separation, `MemberPointLoad`, `MemberDistributedLoad`, `NodalLoad`, `AreaLoad`, and `Shell2D` subgrade springs.
- SBC 301-18 / ASCE 7-16 static wind & ELF seismic loads; SBC 306 / AISC 360-16 Ch. D/E/E7/F/G/H + DG1 base plates; SBC 304-18 / ACI 318-14 RC beams (flexure/shear/torsion threshold) & columns (biaxial `P-Mx-My`); SBC 303-18 shallow/combined/mat foundation bearing, buoyancy, overturning (`FS >= 1.5`), and punching shear (`γv·Mu`).

**Out of Scope (Explicitly Deferred to Future Work):**
- Nonlinear time-history and modal response spectrum dynamic analysis (ASCE 7-16 Sec. 12.9 / Ch. 16).
- Detailed steel bolted/welded connection design (AISC 360 Ch. J / CBFEM) and RC special seismic joint detailing (`Strong Column–Weak Beam`, ACI 318 Ch. 18).
- Full 2D finite-element slab flexural/rebar meshing (currently `Shell2D` transfers gravity loads and subgrade reactions cleanly; foundation punching is checked analytically per column).
- Final engineering sign-off remains strictly human-in-the-loop (`PENDING_LICENSED_ENGINEER_REVIEW`).
