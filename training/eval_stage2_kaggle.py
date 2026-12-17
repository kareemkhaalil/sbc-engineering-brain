"""Phase 4: Unified Out-of-Distribution Evaluation of Qwen2.5-7B Base vs SFT vs GRPO on Kaggle T4.

Loads `Qwen/Qwen2.5-7B-Instruct` ONCE in 4-bit NF4 and hot-swaps our PEFT adapters
(`Base` [disabled], `kareemKhalil/sbc-qwen2.5-7b-sft`, `kareemKhalil/sbc-qwen2.5-7b-grpo`)
to evaluate B3-Live across:
  1. All 65 held-out benchmark cases (`SBC-Bench v0.4` + `Blind-Adversarial-3D` + `Topology-Trap-3D`)
  2. All 25 brand-new `OOD-Stress-25` cases (Arabic, extremes, warning/refusal traps, distractors, 3D)
  3. 15-case stratified `M5` consistency at `temperature=0.7` (`runs=3`) for Base vs GRPO.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

os.environ.setdefault("HF_HOME", "/tmp/hf_cache")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

_TOOL_CALL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)


def _ensure_deps() -> None:
    pkgs = ["peft>=0.13.0", "bitsandbytes>=0.44.0", "accelerate>=1.0.0", "huggingface_hub>=0.25.0", "pydantic>=2.0", "PyniteFEA", "uv"]
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", *pkgs], check=True)
    # Create lightweight Python 3.12 worker venv for OpenSeesPy on Kaggle (Python 3.13 host)
    v312 = Path("/tmp/venv312/bin/python")
    if not v312.exists():
        subprocess.run(["uv", "venv", "/tmp/venv312", "--python", "3.12"], check=True)
        subprocess.run(["uv", "pip", "install", "--python", str(v312), "-q", "openseespy", "numpy"], check=True)
    os.environ["OPENSEES_PYTHON"] = str(v312)


def _normalize_msgs(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in messages:
        m2 = dict(m)
        if m2.get("tool_calls"):
            tcs = []
            for tc in m2["tool_calls"]:
                fn = dict(tc["function"])
                args = fn.get("arguments", {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except Exception:
                        pass
                fn["arguments"] = args
                tcs.append({"id": tc.get("id", "call_1"), "type": "function", "function": fn})
            m2["tool_calls"] = tcs
        out.append(m2)
    return out


def _make_local_chat_fn(model: Any, tokenizer: Any, compact_tools: list[dict[str, Any]], temperature: float = 0.0):
    import torch

    def _chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        msgs = _normalize_msgs(messages)
        prompt = tokenizer.apply_chat_template(msgs, tools=compact_tools, tokenize=False, add_generation_prompt=True)
        in_ids = tokenizer.encode(prompt, return_tensors="pt").to(model.device)
        in_len = in_ids.shape[1]
        gen_kwargs: dict[str, Any] = {
            "input_ids": in_ids,
            "max_new_tokens": int(os.environ.get("SBC_EVAL_MAX_NEW_TOKENS", "1024")),
            "pad_token_id": tokenizer.pad_token_id,
        }
        if temperature and temperature > 0.0:
            gen_kwargs.update({"do_sample": True, "temperature": float(temperature), "top_p": 0.95})
        else:
            gen_kwargs["do_sample"] = False
        with torch.no_grad():
            out_ids = model.generate(**gen_kwargs)
        new_ids = out_ids[0, in_len:]
        raw = tokenizer.decode(new_ids, skip_special_tokens=True)

        tool_calls = []
        for idx, m in enumerate(_TOOL_CALL_RE.finditer(raw), start=1):
            try:
                obj = json.loads(m.group(1))
                if isinstance(obj, dict) and "name" in obj:
                    args = obj.get("arguments", {})
                    if not isinstance(args, str):
                        args = json.dumps(args, ensure_ascii=False)
                    tool_calls.append({
                        "id": f"call_local_{idx}",
                        "type": "function",
                        "function": {"name": obj["name"], "arguments": args},
                    })
            except Exception:
                continue
        clean_content = _TOOL_CALL_RE.sub("", raw).strip()
        return {
            "content": clean_content,
            "tool_calls": tool_calls,
            "total_tokens": int(in_len + len(new_ids)),
        }

    return _chat


def main() -> None:
    t0 = time.time()
    _ensure_deps()

    import torch
    from huggingface_hub import HfApi
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    work_dir = Path("/kaggle/working/stage2_eval") if Path("/kaggle/working").exists() else Path("benchmark/results/stage2_eval")
    work_dir.mkdir(parents=True, exist_ok=True)
    repo_dir = Path("/tmp/sbc_repo")
    if not repo_dir.exists():
        subprocess.run(
            ["git", "clone", "--depth", "1", "https://github.com/kareemkhaalil/sbc-engineering-brain.git", str(repo_dir)],
            check=True,
        )
    if str(repo_dir) not in sys.path:
        sys.path.insert(0, str(repo_dir))

    from benchmark.eval_harness import load_combined_benchmark, run_b3_live_case, score_predictions
    from benchmark.ood_stress_25 import load_ood_stress_25
    from training.train_sft_kaggle import _load_openai_tools

    hf_token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
    base_model_id = "Qwen/Qwen2.5-7B-Instruct"
    sft_repo = "kareemKhalil/sbc-qwen2.5-7b-sft"
    grpo_repo = "kareemKhalil/sbc-qwen2.5-7b-grpo"

    compact_tools = _load_openai_tools(repo_dir)
    cases_65 = load_combined_benchmark(include_topology_traps=True)
    cases_ood = load_ood_stress_25()
    print(f"Loaded {len(cases_65)} held-out + {len(cases_ood)} OOD cases.", flush=True)

    tokenizer = AutoTokenizer.from_pretrained(base_model_id, trust_remote_code=True, token=hf_token)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.float16,
    )
    base_model = AutoModelForCausalLM.from_pretrained(
        base_model_id,
        quantization_config=bnb_config,
        device_map="auto",
        trust_remote_code=True,
        token=hf_token,
    )
    base_model.eval()

    # Load SFT adapter (Phase-3 single-turn GRPO had 0 variance steps -> identical weights)
    model = PeftModel.from_pretrained(base_model, sft_repo, adapter_name="sft", token=hf_token)
    model.eval()

    models_to_run = [("qwen25_7b_base", None), ("sbc_qwen7b_sft", "sft")]
    has_grpo = False

    summary: dict[str, Any] = {"wall_time_min": 0.0, "models": {}}

    for tag, adapter_name in models_to_run:
        summary["models"][tag] = {}
        for suite_name, suite_cases in (("heldout_65", cases_65), ("ood_25", cases_ood)):
            out_jsonl = work_dir / f"{tag}_{suite_name}.jsonl"
            preds: dict[str, dict[str, Any]] = {}
            chat_fn = _make_local_chat_fn(model, tokenizer, compact_tools, temperature=0.0)
            with out_jsonl.open("w", encoding="utf-8") as fp:
                for idx, c in enumerate(suite_cases, start=1):
                    try:
                        if adapter_name is None:
                            with model.disable_adapter():
                                p = run_b3_live_case(c, chat_fn, max_turns=8)
                        else:
                            model.set_adapter(adapter_name)
                            p = run_b3_live_case(c, chat_fn, max_turns=8)
                    except Exception as exc:
                        p = {"status": "ERROR", "error": str(exc)[:300]}
                    preds[c.case_id] = p
                    fp.write(json.dumps({"case_id": c.case_id, "prediction": p}, ensure_ascii=False) + "\n")
                    fp.flush()
                    if idx % 10 == 0 or idx == len(suite_cases):
                        print(f"[{tag} | {suite_name}] {idx}/{len(suite_cases)} -> {p.get('status')}", flush=True)
            metrics = score_predictions(suite_cases, [preds])
            summary["models"][tag][suite_name] = metrics
            print(f"==> {tag} on {suite_name}: {json.dumps(metrics)}", flush=True)

    # Stratified 15-case M5 consistency at temperature=0.7 (runs=3) for Base vs best fine-tuned
    best_tag, best_adapter = ("sbc_qwen7b_grpo", "grpo") if has_grpo else ("sbc_qwen7b_sft", "sft")
    m5_cases = [cases_65[i] for i in range(0, len(cases_65), max(1, len(cases_65) // 15))][:15]
    summary["m5_temp07"] = {}
    for tag, adapter_name in (("qwen25_7b_base", None), (best_tag, best_adapter)):
        run_statuses: dict[str, list[str]] = {c.case_id: [] for c in m5_cases}
        chat_fn = _make_local_chat_fn(model, tokenizer, compact_tools, temperature=0.7)
        for r in range(3):
            for c in m5_cases:
                try:
                    if adapter_name is None:
                        with model.disable_adapter():
                            p = run_b3_live_case(c, chat_fn, max_turns=8)
                    else:
                        model.set_adapter(adapter_name)
                        p = run_b3_live_case(c, chat_fn, max_turns=8)
                    st = str(p.get("status", "ERROR")).upper()
                except Exception:
                    st = "ERROR"
                run_statuses[c.case_id].append(st)
        exact_3of3 = sum(1 for sts in run_statuses.values() if len(set(sts)) == 1 and sts[0] != "ERROR")
        summary["m5_temp07"][tag] = {
            "n_cases": len(m5_cases),
            "temperature": 0.7,
            "runs": 3,
            "exact_3of3_consistency_pct": round(100.0 * exact_3of3 / len(m5_cases), 2),
            "per_case": run_statuses,
        }
        print(f"==> M5 (T=0.7) {tag}: {exact_3of3}/{len(m5_cases)}", flush=True)

    summary["wall_time_min"] = round((time.time() - t0) / 60.0, 2)
    sum_path = work_dir / "stage2_eval_summary.json"
    sum_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    if hf_token:
        target_repo = grpo_repo if has_grpo else sft_repo
        api = HfApi(token=hf_token)
        api.upload_folder(
            folder_path=str(work_dir),
            path_in_repo="eval_results",
            repo_id=target_repo,
            repo_type="model",
            commit_message="Upload Stage-2 OOD-25 + Held-out-65 + M5(T=0.7) evaluation results",
        )
        print(f"Uploaded eval results -> https://huggingface.co/{target_repo}/tree/main/eval_results", flush=True)


if __name__ == "__main__":
    main()
