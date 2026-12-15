"""Phase 3: Group Relative Policy Optimization with Verifiable Rewards (GRPO / RLVR) on Kaggle T4.

Starts from our Phase-2 SFT LoRA adapter (`kareemKhalil/sbc-qwen2.5-7b-sft`), generates G=4
candidate tool-calling completions per prompt, scores each completion deterministically via
`training.reward_verifier.compute_verifiable_reward` (live execution on `AtomicStructuralMCPServer`),
computes group-relative advantages A_i = (r_i - mean) / (std + 1e-6) with adapter-disabled KL
regularization (zero extra reference model VRAM), and pushes `kareemKhalil/sbc-qwen2.5-7b-grpo`.
"""

from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

os.environ.setdefault("HF_HOME", "/tmp/hf_cache")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def _ensure_deps() -> None:
    pkgs = ["peft>=0.13.0", "bitsandbytes>=0.44.0", "accelerate>=1.0.0", "huggingface_hub>=0.25.0", "pydantic>=2.0", "PyniteFEA"]
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", *pkgs], check=True)


def _load_openai_tools(repo_dir: Path) -> list[dict[str, Any]]:
    if str(repo_dir) not in sys.path:
        sys.path.insert(0, str(repo_dir))
    from kernel.mcp_server import AtomicStructuralMCPServer

    srv = AtomicStructuralMCPServer()
    return [
        {"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["inputSchema"]}}
        for t in srv.list_tools()
    ]


def _seq_logprob(model: Any, full_ids: Any, prompt_len: int) -> Any:
    """Mean per-token log-probability of completion tokens `full_ids[:, prompt_len:]`."""
    import torch
    import torch.nn.functional as F

    out = model(input_ids=full_ids)
    logits = out.logits[:, prompt_len - 1 : -1, :]
    target = full_ids[:, prompt_len:]
    logp = F.log_softmax(logits.float(), dim=-1)
    tok_logp = logp.gather(-1, target.unsqueeze(-1)).squeeze(-1)
    return tok_logp.mean()


def main() -> None:
    t0 = time.time()
    _ensure_deps()

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import torch
    from huggingface_hub import HfApi, hf_hub_download
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    work_dir = Path("/kaggle/working") if Path("/kaggle/working").exists() else Path("training/grpo_out")
    work_dir.mkdir(parents=True, exist_ok=True)
    repo_dir = Path("/tmp/sbc_repo")
    if not repo_dir.exists():
        subprocess.run(
            ["git", "clone", "--depth", "1", "https://github.com/kareemkhaalil/sbc-engineering-brain.git", str(repo_dir)],
            check=True,
        )
    if str(repo_dir) not in sys.path:
        sys.path.insert(0, str(repo_dir))

    from kernel.mcp_server import AtomicStructuralMCPServer
    from training.reward_verifier import compute_verifiable_reward

    hf_token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
    base_model_id = "Qwen/Qwen2.5-7B-Instruct"
    sft_adapter_repo = "kareemKhalil/sbc-qwen2.5-7b-sft"
    dataset_repo = "kareemKhalil/sbc-structural-tool-traces"
    output_repo = "kareemKhalil/sbc-qwen2.5-7b-grpo"

    openai_tools = _load_openai_tools(repo_dir)
    train_path = Path(hf_hub_download(repo_id=dataset_repo, filename="train.jsonl", repo_type="dataset", token=hf_token))

    # Build a balanced 96-prompt safety-focused RLVR pool (refusals, warnings, FAILs, PASSes)
    raw_rows = [json.loads(l) for l in train_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    rng = random.Random(2026)
    rng.shuffle(raw_rows)
    priority_cats = {"wind_refusal", "seismic_refusal", "footing_refusal", "3d_topology_refusal", "wind_coastal", "footing_weak"}
    hard_pool = [r for r in raw_rows if r.get("category") in priority_cats][:48]
    std_pool = [r for r in raw_rows if r.get("category") not in priority_cats][:48]
    rl_pool = hard_pool + std_pool
    rng.shuffle(rl_pool)
    print(f"GRPO RLVR pool: {len(rl_pool)} prompts (hard/safety={len(hard_pool)}, standard={len(std_pool)})", flush=True)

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
    base_model.config.use_cache = True
    model = PeftModel.from_pretrained(base_model, sft_adapter_repo, is_trainable=True, token=hf_token)
    model.print_trainable_parameters()

    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=5e-6, weight_decay=0.01)
    srv = AtomicStructuralMCPServer()

    G = 4
    beta_kl = 0.04
    grad_accum = 4
    history: list[dict[str, Any]] = []
    optimizer.zero_grad()

    for step, rec in enumerate(rl_pool, start=1):
        msgs = rec["messages"][:2]  # system + user prompt only
        exp_json = json.loads(rec["messages"][-1]["content"])
        exp_tool = None
        for m in rec["messages"]:
            if m.get("tool_calls"):
                exp_tool = m["tool_calls"][0]["function"]["name"]
                break

        prompt_text = tokenizer.apply_chat_template(msgs, tools=openai_tools, tokenize=False, add_generation_prompt=True)
        prompt_ids = tokenizer.encode(prompt_text, return_tensors="pt").to(model.device)
        prompt_len = prompt_ids.shape[1]

        # 1. Sample G candidate completions
        model.eval()
        model.config.use_cache = True
        completions: list[tuple[Any, str, float, bool]] = []
        with torch.no_grad():
            for _ in range(G):
                gen = model.generate(
                    input_ids=prompt_ids,
                    max_new_tokens=200,
                    do_sample=True,
                    temperature=0.8,
                    top_p=0.95,
                    pad_token_id=tokenizer.pad_token_id,
                )
                comp_text = tokenizer.decode(gen[0, prompt_len:], skip_special_tokens=False)
                scored = compute_verifiable_reward(comp_text, exp_json, expected_tool_name=exp_tool, server=srv)
                completions.append((gen, comp_text, float(scored["reward"]), bool(scored["breakdown"]["false_pass"])))

        rewards = [c[2] for c in completions]
        mean_r = sum(rewards) / len(rewards)
        std_r = (sum((r - mean_r) ** 2 for r in rewards) / len(rewards)) ** 0.5
        fp_rate = sum(1 for c in completions if c[3]) / len(completions)

        loss_val = 0.0
        if std_r > 1e-6:
            model.train()
            model.config.use_cache = False
            model.gradient_checkpointing_enable()
            total_loss = None
            for gen, _, r, _ in completions:
                if gen.shape[1] <= prompt_len:
                    continue
                adv = (r - mean_r) / (std_r + 1e-6)
                logp_theta = _seq_logprob(model, gen, prompt_len)
                with torch.no_grad():
                    with model.disable_adapter():
                        logp_ref = _seq_logprob(model, gen, prompt_len)
                kl = torch.clamp(logp_theta - logp_ref, -5.0, 5.0)
                item_loss = -(adv * logp_theta - beta_kl * (kl ** 2)) / (G * grad_accum)
                item_loss.backward()
                loss_val += float(item_loss.detach().cpu())

            if step % grad_accum == 0 or step == len(rl_pool):
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()
                optimizer.zero_grad()

        history.append({"step": step, "category": rec.get("category"), "mean_reward": round(mean_r, 4), "std_reward": round(std_r, 4), "false_pass_rate": round(fp_rate, 4), "loss": round(loss_val, 5)})
        if step % 8 == 0 or step == 1:
            recent = history[-8:]
            avg_r = sum(x["mean_reward"] for x in recent) / len(recent)
            avg_fp = sum(x["false_pass_rate"] for x in recent) / len(recent)
            print(f"[GRPO {step}/{len(rl_pool)}] rolling_reward={avg_r:.3f}, rolling_false_pass={avg_fp:.3f}, loss={loss_val:.4f}", flush=True)

    adapter_dir = work_dir / "sbc_qwen7b_grpo_adapter"
    model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))

    # Plot rolling reward & False-PASS curve
    steps = [h["step"] for h in history]
    win = 8
    roll_r = [sum(h["mean_reward"] for h in history[max(0, i - win + 1) : i + 1]) / min(i + 1, win) for i in range(len(history))]
    roll_fp = [100.0 * sum(h["false_pass_rate"] for h in history[max(0, i - win + 1) : i + 1]) / min(i + 1, win) for i in range(len(history))]

    fig_path = work_dir / "fig_grpo_reward.png"
    fig, ax1 = plt.subplots(figsize=(8.2, 4.5), dpi=180)
    ax1.plot(steps, roll_r, color="#059669", linewidth=2.2, label="Rolling Mean Verifiable Reward (w=8)")
    ax1.set_xlabel("GRPO Prompt Step")
    ax1.set_ylabel("Mean Verifiable Reward", color="#059669")
    ax1.grid(True, alpha=0.3)
    ax2 = ax1.twinx()
    ax2.plot(steps, roll_fp, color="#dc2626", linestyle="--", linewidth=2.0, label="Rolling Silent False-PASS (%)")
    ax2.set_ylabel("Silent False-PASS Rate (%)", color="#dc2626")
    plt.title("SBC-Qwen2.5-7B GRPO (RLVR) Safety & Reward Trajectory (G=4, beta=0.04)")
    fig.tight_layout()
    plt.savefig(fig_path)
    plt.close()

    metrics = {
        "base_model": base_model_id,
        "sft_adapter": sft_adapter_repo,
        "prompts": len(rl_pool),
        "G": G,
        "beta_kl": beta_kl,
        "initial_8step_reward": round(roll_r[min(7, len(roll_r) - 1)], 4),
        "final_8step_reward": round(roll_r[-1], 4),
        "initial_8step_false_pass_pct": round(roll_fp[min(7, len(roll_fp) - 1)], 2),
        "final_8step_false_pass_pct": round(roll_fp[-1], 2),
        "wall_time_min": round((time.time() - t0) / 60.0, 2),
        "history": history,
    }
    metrics_path = work_dir / "grpo_metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in metrics.items() if k != "history"}, indent=2), flush=True)

    if hf_token:
        api = HfApi(token=hf_token)
        api.create_repo(repo_id=output_repo, repo_type="model", exist_ok=True, private=False)
        api.upload_folder(
            folder_path=str(adapter_dir),
            repo_id=output_repo,
            repo_type="model",
            commit_message="Upload GRPO RLVR adapter (G=4, deterministic Atomic MCP rewards)",
        )
        for extra in (metrics_path, fig_path):
            api.upload_file(
                path_or_fileobj=str(extra),
                path_in_repo=extra.name,
                repo_id=output_repo,
                repo_type="model",
                commit_message=f"Upload {extra.name}",
            )
        print(f"Pushed GRPO adapter & metrics -> https://huggingface.co/{output_repo}", flush=True)


if __name__ == "__main__":
    main()
