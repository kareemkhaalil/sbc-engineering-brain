# SBC-Bench v0.2 — Paper Comparison Summary (`qwen2.5:7b`, `T=0.0` vs Deterministic `B3`)

| Baseline | Split | Scored | M1 Case-Level | Field-Level Acc | L1 | L2 | L3 | M4 Silent Errors | M5 Determinism |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **B0** | `dev` | 19 | **0.0%** | 16.9% | 0.0% | 0.0% | 0.0% | **1** | - |
| **B0** | `test` | 30 | **0.0%** | 20.3% | 0.0% | 0.0% | 0.0% | **0** | - |
| **B0** | `all` | 49 | **0.0%** | 19.0% | 0.0% | 0.0% | 0.0% | **1** | 70% |
| **B1** | `dev` | 19 | **0.0%** | 18.0% | 0.0% | 0.0% | 0.0% | **1** | - |
| **B1** | `test` | 30 | **0.0%** | 19.6% | 0.0% | 0.0% | 0.0% | **0** | - |
| **B1** | `all` | 49 | **0.0%** | 19.0% | 0.0% | 0.0% | 0.0% | **1** | 60% |
| **B3** | `dev` | 19 | **100.0%** | 100.0% | 100.0% | 100.0% | 100.0% | **0** | - |
| **B3** | `test` | 30 | **83.3%** | 96.7% | 83.3% | 90.0% | 50.0% | **0** | - |
| **B3** | `all` | 49 | **89.8%** | 97.9% | 88.5% | 93.8% | 85.7% | **0** | 100% |

> **Baseline Naming Note (`B2`):** `B0` = Direct LLM, `B1` = LLM + BM25 RAG (`top_k=3`), `B2` = Planned Ablation (LLM + Python/FEA Tools without QA Gatekeeper / Dual-Solver; omitted from initial `qwen2.5:7b` run), `B3` = Full Deterministic Engine + `PyniteFEA` + 6 QA Gates.
