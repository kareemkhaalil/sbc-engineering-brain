# Codex Evaluation Handoff Guide (`feat/atomic-mcp-kernel`)

Everything in the **Atomic Structural MCP Kernel** (`kernel/`) and **65-Case Research Evaluation & Ablation Harness** (`benchmark/eval_harness.py`) is verified (`40/40 pytest passed`).

## 1. Environment
- **Primary Python (PyniteFEA, Pydantic v2, MCP Server, Harness):** `engine\.venv\Scripts\python.exe`
- **OpenSeesPy Worker (auto-invoked by `dual_solver.py`):** `engine\.venv312\Scripts\python.exe`
- Verify health before running:
  ```powershell
  & "engine\.venv\Scripts\python.exe" -m pytest -v
  ```

## 2. Running Live LLM Experiments (`B0`, `B1`, `B2`, `B3-Live`)
Set your API key (never commit keys):
```powershell
$env:OPENAI_API_KEY = "<YOUR_API_KEY>"
```

### Step A — 5-Case Stratified Smoke Test (~1–2 min)
```powershell
& "engine\.venv\Scripts\python.exe" -m benchmark.eval_harness `
  --tier B2 B3-Live `
  --model <MODEL_NAME> `
  --base-url "https://api.openai.com/v1" `
  --limit 5 --runs 1 `
  --out-dir benchmark/results/smoke_codex
```

### Step B — Full 65-Case Run (`B0`–`B3-Live`, `temperature=0.0`, `runs=1`)
Includes automatic JSONL checkpoint/resume in `<out-dir>/live/<model_slug>/<tier>/run_1.jsonl` and automatic LaTeX + 300-DPI figure generation in `<out-dir>/paper_artifacts/`:
```powershell
& "engine\.venv\Scripts\python.exe" -m benchmark.eval_harness `
  --tier B0 B1 B2 B3-Live `
  --model <MODEL_NAME> `
  --base-url "https://api.openai.com/v1" `
  --runs 1 `
  --out-dir benchmark/results/full_codex
```

### Step C — M5 Repeatability Check (`runs=3` on 15 Stratified Cases)
```powershell
& "engine\.venv\Scripts\python.exe" -m benchmark.eval_harness `
  --tier B0 B1 B2 B3-Live `
  --model <MODEL_NAME> `
  --base-url "https://api.openai.com/v1" `
  --limit 15 --runs 3 `
  --out-dir benchmark/results/m5_codex
```

## 3. Key Paths
- **MCP Server (20 tools, JSON-RPC 2.0 stdio):** `kernel/mcp_server.py` (`python -m kernel.mcp_server`)
- **Evaluation & Ablation Harness:** `benchmark/eval_harness.py`
- **Baseline & Ablation Results (already generated):**
  - `benchmark/results/summary_tables.md` & `benchmark/results/paper_artifacts/` (Kaggle `qwen2.5:7b` B0/B1 + `B3-Oracle` + 65-case Ablation)
  - `benchmark/results/full_gemini_flash_lite/` (full 65-case `gemini-3.5-flash-lite` B0–B3-Live)
  - `benchmark/results/csi_verification/` (`PRJ-004` & `PRJ-005` verified `.s2k`/`.f2k` exports)
