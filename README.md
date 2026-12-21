# Atomic Structural MCP Kernel & `SBC-Qwen2.5-7B` (`SBC_Engineering_Brain`)

[![Preprint DOI](https://img.shields.io/badge/Figshare%20DOI-10.6084%2Fm9.figshare.35320138-blue)](https://doi.org/10.6084/m9.figshare.35320138)
[![HF GGUF](https://img.shields.io/badge/HuggingFace-GGUF%20Q4__K__M-yellow)](https://huggingface.co/kareemKhalil/sbc-qwen2.5-7b-gguf)
[![HF SFT](https://img.shields.io/badge/HuggingFace-SFT%20Adapter-orange)](https://huggingface.co/kareemKhalil/sbc-qwen2.5-7b-sft)
[![HF GRPO](https://img.shields.io/badge/HuggingFace-GRPO%20RLVR%20Audit-purple)](https://huggingface.co/kareemKhalil/sbc-qwen2.5-7b-grpo)
[![HF Dataset](https://img.shields.io/badge/HuggingFace-1.6k%20Traces%20Dataset-green)](https://huggingface.co/datasets/kareemKhalil/sbc-structural-tool-traces)

**Versioned Canonical IR • Pre-Solve Topology/Mechanism & No-Silent-Assumptions Gates • Dual-Solver 3D FEA (`PyniteFEA` + `OpenSeesPy`) • Deterministic Code Compliance (`SBC 301/303/304/306`, `AISC 360-16`, `ACI 318-14`) • CSI Round-Trip Exporters (`.s2k` / `.f2k`) • Fine-Tuned Offline `SBC-Qwen2.5-7B` Copilot**

> **Research Preprint (v1 & v2):** *From Silent False-PASS to Deterministic Refusal: An Atomic Structural MCP Kernel and Safety-First Benchmark for LLM-Orchestrated Structural Engineering* — [https://doi.org/10.6084/m9.figshare.35320138](https://doi.org/10.6084/m9.figshare.35320138)

---

## Key Empirical Findings (Stage 1 + Stage 2)

### Stage 1 — 65-Case Safety-First Benchmark (`B0`–`B3-Live`)
- **Unrestricted Python/FEA code-gen (`B2`) fails silently:** Only `1–5/65` runtime crashes, yet **44/65 (67.7%)** wrong building-code formulas at both 14B and 32B, yielding up to **58.8% Silent False-PASS**.
- **Atomic MCP Kernel (`B3-Live`):** Raises full-case pass **4.3–4.7×** (`p < 0.002`, exact McNemar), collapses median numeric error to **0.00%**, reaches **100.0% refusal recall**, and cuts unsafe Silent False-PASS to **11.8%** (14B, `p = 0.0078`) and **5.9%** (32B, `1/17`), while exposing an ~80% orchestration gap on off-the-shelf models.

### Stage 2 — Domain-Specialized Post-Training (`SBC-Qwen2.5-7B`)
Fine-tuned `Qwen/Qwen2.5-7B-Instruct` via 4-bit NF4 QLoRA SFT (`r=16, alpha=32`, `0.53%` trainable params, `6.90 GB` peak VRAM on Kaggle T4 using the 11 compacted single-turn orchestrator schemas out of the 20 kernel tools, `eval_loss = 0.00651`) on **1,600 zero-contamination verified traces** (SHA-256 verified `0%` overlap with all 65 eval cases). Single-turn verifiable-reward GRPO (`kareemKhalil/sbc-qwen2.5-7b-grpo`) yielded a diagnostic **null policy update** (`std(r) = 0`, `0.0%` Silent False-PASS across all 384 turn-1 rollouts, confirming single-turn invocation saturation), so `SBC-Qwen2.5-7B-SFT` is shipped as the quantized `GGUF` checkpoint:

| Suite | Model | Full-Case Pass | Numeric Field Acc | Mean Rel. Error (MRE) | Unsafe False-PASS | Refusal Prec / Rec | Exec/Trunc. Err |
|---|---|---:|---:|---:|---:|---:|---:|
| **`OOD-Stress-25`** (`N=25`, `N_unsafe=8`) | `Qwen2.5-7B-Base` | `48.0%` (`12/25`) | `48.48%` | `304.59%` | **`0.0%`** (`0/8`) | `60.0%` / `50.0%` | `5` |
| **`OOD-Stress-25`** (McNemar `p=0.0703`) | **`SBC-Qwen2.5-7B-SFT`** | **`72.0%`** (`18/25`) | **`93.94%`** | **`0.32%` (952× lower)** | `12.5%` (`1/8`)* | **`75.0%`** / `50.0%` | `5` |
| **`Heldout-65`** (`N=65`, `N_unsafe=17`) | `Qwen2.5-7B-Base` | **`15.38%`** | `30.41%` (`L1: 51.0%`) | **`33.45%`** (`L1: 22.4%`) | **`5.88%`** (`1/17`) | `23.53%` / **`57.14%`** | `20` |
| **`Heldout-65`** | **`SBC-Qwen2.5-7B-SFT`** | `12.31%` | **`43.30%`** (`L1: 72.5%`) | `90.29%` (`L1: 21.0%`) | `17.65%` (`3/17`) | **`37.50%`** / `42.86%` | **`16`** |

*\*Notes: (1) On `OOD-Stress-25`, the single unsafe False-PASS (`1/8`) occurs on borderline Arabic steel beam `OOD-AR-03` (reference `dc_ratio = 1.001 FAIL` vs. predicted `0.975 PASS`, within `3%` numeric tolerance), and all `5/5` `OOD-3D` failures stem from the `320`-token eval cap truncating `~650`-token 3D `build_struct_model` payloads. (2) On `Heldout-65`, single-turn SFT improves `L1` numeric accuracy (`+21.4 pp`) and lowers `L1` MRE (`22.44% → 20.99%`), while aggregate pass/MRE and 2 additional unsafe False-PASS cases reflect multi-step `L2/L3` and 3D chains requiring multi-turn RLVR.*

---

## Run Your Offline Structural Engineering Copilot (3 Commands)

Works 100% offline on any 8 GB+ laptop with zero API cost and full client data privacy:

```bash
# 1. Download quantized GGUF (Q4_K_M, ~4.6 GB) & Modelfile from Hugging Face
huggingface-cli download kareemKhalil/sbc-qwen2.5-7b-gguf --local-dir ./sbc_gguf

# 2. Register in Ollama
cd sbc_gguf && ollama create sbc-qwen2.5-7b -f Modelfile

# 3. Launch the Offline Structural Copilot backed by AtomicStructuralMCPServer
python -m app.cli_copilot --model sbc-qwen2.5-7b
```

---

## Architecture Highlights

1. **Canonical Structural IR (`kernel/ir/schema.py`, `store.py`):** Pydantic v2 `StructModel` with immutable versioned snapshots, rollback, and strict separation of physical members (`DesignGroup`) from analytical FEA segments (`Member1D`).
2. **Pre-Solve Topology, Mechanism & No-Silent-Assumptions Validators (`kernel/ir/validators.py`):** Graph BFS connectivity, 3D T-junction unsplit-member detection, torsion spin, collinear pinned mechanisms, duplicate members, coplanar overlapping shells, and mandatory refusal on missing hazard/soil inputs.
3. **Generalized 3D Dual-Solver (`kernel/solver/dual_solver.py`):** Independent **PyniteFEA** + **OpenSeesPy** (`LINEAR` & `P_DELTA` + AISC Ch. C notional loads) enforcing `<= 0.1%` 6-DOF equilibrium and `<= 1.0%` (`2.0%` P-Delta) parity.
4. **Deterministic Code Checkers (`kernel/design/`):** Fully decoupled from `benchmark/`; covers `SBC 301/303/304/306`, `AISC 360-16` (Ch. D/E/E7/F/G/H + DG1 base plates), and `ACI 318-14` beams & biaxial `P-Mx-My` columns. Every output carries `review_status: "PENDING_LICENSED_ENGINEER_REVIEW"`.
5. **Commercial CSI Exporters (`kernel/exporters/`):** Pure IR-driven **SAP2000 (`.s2k`)** and **CSI SAFE (`.f2k`)** with automated round-trip verification.

---

## Interactive Arabic AI Engineering Learning Track (`docs/ai_learning_track/`)

6 self-contained, browser-openable, PDF-printable Arabic RTL lessons documenting every step from LLM internals and raw traces to quantized offline deployment:
0. [`00_llm_internals_for_programmers.html`](docs/ai_learning_track/00_llm_internals_for_programmers.html) — LLM Internals & Transformers for Programmers
1. [`01_tool_calling_and_synthetic_data.html`](docs/ai_learning_track/01_tool_calling_and_synthetic_data.html) — Tool Calling & Zero-Contamination Synthetic Data
2. [`02_qlora_sft_under_the_hood.html`](docs/ai_learning_track/02_qlora_sft_under_the_hood.html) — QLoRA 4-bit SFT Under the Hood (Tesla T4, 6.9 GB VRAM)
3. [`03_grpo_verifiable_rewards.html`](docs/ai_learning_track/03_grpo_verifiable_rewards.html) — Verifiable-Reward GRPO (RLVR) & Zero-Advantage Variance
4. [`04_evaluation_ood_and_statistics.html`](docs/ai_learning_track/04_evaluation_ood_and_statistics.html) — OOD-25 Evaluation, Wilson 95% CI, Exact McNemar & M5
5. [`05_quantization_and_shipping_product.html`](docs/ai_learning_track/05_quantization_and_shipping_product.html) — LoRA Merge, GGUF Q4_K_M Quantization & Offline Product

---

## Developer Quickstart & Reproducibility

```powershell
# Run full test suite (IR, Dual-Solver, Code Checkers, Unseen 3D, MCP, Decoupling, Training Hygiene)
& "engine\.venv\Scripts\python.exe" -m pytest -v

# Launch 20-tool Atomic Structural MCP Server (stdio JSON-RPC 2.0)
& "engine\.venv\Scripts\python.exe" -m kernel.mcp_server
```

See [REPRODUCIBILITY.md](REPRODUCIBILITY.md) for full reproduction commands and hardware notes.

## License

Licensed under either of the Apache License, Version 2.0 (LICENSE-APACHE) or the MIT license (LICENSE-MIT), at your option.
