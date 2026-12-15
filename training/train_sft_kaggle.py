"""Phase 2: QLoRA SFT Fine-Tuning of Qwen2.5-7B-Instruct on Kaggle Tesla T4 (15 GB VRAM).

Trains a LoRA adapter (`r=16, alpha=32`) on 1,440 zero-contamination Atomic MCP tool-calling
traces (`kareemKhalil/sbc-structural-tool-traces`) with assistant-only cross-entropy loss,
logs train/eval loss curves, and pushes the adapter to `kareemKhalil/sbc-qwen2.5-7b-sft`.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

# Redirect large HF caches to /tmp on Kaggle so /kaggle/working stays clean (<20 GB limit)
os.environ.setdefault("HF_HOME", "/tmp/hf_cache")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")


def _ensure_deps() -> None:
    pkgs = ["peft>=0.13.0", "bitsandbytes>=0.44.0", "accelerate>=1.0.0", "huggingface_hub>=0.25.0", "pydantic>=2.0", "PyniteFEA"]
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", *pkgs], check=True)


_ACTIVE_TOOLS = {
    "build_struct_model",
    "add_supports",
    "validate_model",
    "solve_model",
    "check_code_compliance",
    "compute_wind_pressure_sbc301",
    "compute_seismic_base_shear_sbc301",
    "check_steel_member_aisc360",
    "check_rc_member_sbc304",
    "check_base_plate_aisc",
    "check_pad_footing_sbc303",
}


def _compact_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Keep property names, types, and required list while trimming verbose descriptions."""
    out: dict[str, Any] = {"type": schema.get("type", "object")}
    if "required" in schema:
        out["required"] = schema["required"]
    props = schema.get("properties")
    if isinstance(props, dict):
        cprops: dict[str, Any] = {}
        for k, v in props.items():
            if isinstance(v, dict):
                cprops[k] = {kk: vv for kk, vv in v.items() if kk in ("type", "enum")}
            else:
                cprops[k] = v
        out["properties"] = cprops
    return out


def _load_openai_tools(repo_dir: Path) -> list[dict[str, Any]]:
    if str(repo_dir) not in sys.path:
        sys.path.insert(0, str(repo_dir))
    from kernel.mcp_server import AtomicStructuralMCPServer

    srv = AtomicStructuralMCPServer()
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": str(t["description"]).split("\n")[0][:100],
                "parameters": _compact_schema(t["inputSchema"]),
            },
        }
        for t in srv.list_tools()
        if t["name"] in _ACTIVE_TOOLS
    ]


def _normalize_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert JSON-string tool_call arguments to dicts for Qwen2.5's Jinja chat template."""
    out: list[dict[str, Any]] = []
    for m in messages:
        m2 = dict(m)
        if "tool_calls" in m2 and m2["tool_calls"]:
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
                tcs.append({"id": tc.get("id", ""), "type": "function", "function": fn})
            m2["tool_calls"] = tcs
        out.append(m2)
    return out


def _mask_non_assistant_tokens(input_ids: list[int], start_seq: list[int], end_id: int) -> list[int]:
    """Keep loss ONLY on assistant spans (`<|im_start|>assistant\\n ... <|im_end|>`)."""
    labels = [-100] * len(input_ids)
    n, m = len(input_ids), len(start_seq)
    i = 0
    while i <= n - m:
        if input_ids[i : i + m] == start_seq:
            j = i + m
            while j < n:
                labels[j] = input_ids[j]
                if input_ids[j] == end_id:
                    j += 1
                    break
                j += 1
            i = j
        else:
            i += 1
    return labels


def main() -> None:
    t0 = time.time()
    _ensure_deps()

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import torch
    from huggingface_hub import HfApi, hf_hub_download
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from torch.utils.data import Dataset
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        Trainer,
        TrainingArguments,
    )

    work_dir = Path("/kaggle/working") if Path("/kaggle/working").exists() else Path("training/sft_out")
    work_dir.mkdir(parents=True, exist_ok=True)
    repo_dir = Path("/tmp/sbc_repo")
    if not repo_dir.exists():
        subprocess.run(
            ["git", "clone", "--depth", "1", "https://github.com/kareemkhaalil/sbc-engineering-brain.git", str(repo_dir)],
            check=True,
        )

    hf_token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
    dataset_repo = "kareemKhalil/sbc-structural-tool-traces"
    output_repo = "kareemKhalil/sbc-qwen2.5-7b-sft"
    base_model_id = "Qwen/Qwen2.5-7B-Instruct"

    train_path = Path(hf_hub_download(repo_id=dataset_repo, filename="train.jsonl", repo_type="dataset", token=hf_token))
    val_path = Path(hf_hub_download(repo_id=dataset_repo, filename="val.jsonl", repo_type="dataset", token=hf_token))
    openai_tools = _load_openai_tools(repo_dir)

    tokenizer = AutoTokenizer.from_pretrained(base_model_id, trust_remote_code=True, token=hf_token)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    start_seq = tokenizer.encode("<|im_start|>assistant\n", add_special_tokens=False)
    end_id = tokenizer.convert_tokens_to_ids("<|im_end|>")
    max_len = 2560
    print(f"Tokenizing with max_len={max_len}, n_tools={len(openai_tools)}, start_seq={start_seq}, end_id={end_id}", flush=True)

    def load_split(path: Path) -> list[dict[str, list[int]]]:
        rows: list[dict[str, list[int]]] = []
        skipped = 0
        lens: list[int] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            msgs = _normalize_messages(rec["messages"])
            text = tokenizer.apply_chat_template(msgs, tools=openai_tools, tokenize=False, add_generation_prompt=False)
            ids = tokenizer.encode(text, add_special_tokens=False, truncation=True, max_length=max_len)
            labels = _mask_non_assistant_tokens(ids, start_seq, end_id)
            if all(v == -100 for v in labels):
                skipped += 1
                continue
            lens.append(len(ids))
            rows.append({"input_ids": ids, "attention_mask": [1] * len(ids), "labels": labels})
        mean_l = sum(lens) / max(len(lens), 1)
        max_l_seen = max(lens) if lens else 0
        print(f"Loaded {path.name}: {len(rows)} examples (skipped {skipped}, mean_tok={mean_l:.0f}, max_tok={max_l_seen})", flush=True)
        return rows

    train_rows = load_split(train_path)
    val_rows = load_split(val_path)
    assert len(train_rows) > 1000, f"Too few train rows after masking: {len(train_rows)}"
    assert len(val_rows) > 100, f"Too few val rows after masking: {len(val_rows)}"

    class TraceDataset(Dataset):
        def __init__(self, items: list[dict[str, list[int]]]):
            self.items = items

        def __len__(self) -> int:
            return len(self.items)

        def __getitem__(self, idx: int) -> dict[str, list[int]]:
            return self.items[idx]

    pad_id = tokenizer.pad_token_id

    def collate_fn(batch: list[dict[str, list[int]]]) -> dict[str, torch.Tensor]:
        max_l = max(len(x["input_ids"]) for x in batch)
        input_ids, attn, labels = [], [], []
        for x in batch:
            pad_n = max_l - len(x["input_ids"])
            input_ids.append(x["input_ids"] + [pad_id] * pad_n)
            attn.append(x["attention_mask"] + [0] * pad_n)
            labels.append(x["labels"] + [-100] * pad_n)
        return {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "attention_mask": torch.tensor(attn, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
        }

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.float16,  # Tesla T4 (sm_75) uses fp16
    )
    model = AutoModelForCausalLM.from_pretrained(
        base_model_id,
        quantization_config=bnb_config,
        device_map="auto",
        trust_remote_code=True,
        token=hf_token,
    )
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)

    lora_cfg = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    )
    model = get_peft_model(model, lora_cfg)
    trainable, total = model.get_nb_trainable_parameters()
    print(f"Trainable params: {trainable:,} / {total:,} ({100 * trainable / total:.2f}%)", flush=True)

    ckpt_dir = Path("/tmp/sft_checkpoints")
    args = TrainingArguments(
        output_dir=str(ckpt_dir),
        num_train_epochs=1,
        per_device_train_batch_size=1,
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=8,
        eval_accumulation_steps=4,
        learning_rate=2e-4,
        lr_scheduler_type="cosine",
        warmup_steps=12,
        optim="paged_adamw_8bit",
        fp16=True,
        bf16=False,
        logging_steps=10,
        eval_strategy="steps",
        eval_steps=45,
        save_strategy="no",
        report_to="none",
        gradient_checkpointing=True,
        dataloader_num_workers=0,
        remove_unused_columns=False,
    )

    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=TraceDataset(train_rows),
        eval_dataset=TraceDataset(val_rows),
        data_collator=collate_fn,
    )

    train_result = trainer.train()
    eval_result = trainer.evaluate()

    adapter_dir = work_dir / "sbc_qwen7b_sft_adapter"
    model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))

    # Extract loss history & plot
    train_steps, train_losses, eval_steps, eval_losses = [], [], [], []
    for log in trainer.state.log_history:
        if "loss" in log and "step" in log:
            train_steps.append(log["step"])
            train_losses.append(log["loss"])
        if "eval_loss" in log and "step" in log:
            eval_steps.append(log["step"])
            eval_losses.append(log["eval_loss"])

    fig_path = work_dir / "fig_sft_loss.png"
    plt.figure(figsize=(8, 4.5), dpi=180)
    plt.plot(train_steps, train_losses, label="Train Loss (Assistant-only)", color="#0284c7", linewidth=2)
    if eval_steps:
        plt.plot(eval_steps, eval_losses, label="Validation Loss (160 held-out)", color="#dc2626", marker="o", linewidth=2)
    plt.xlabel("Optimizer Step")
    plt.ylabel("Cross-Entropy Loss")
    plt.title("SBC-Qwen2.5-7B QLoRA SFT Learning Curve (r=16, alpha=32, 4-bit NF4)")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(fig_path)
    plt.close()

    peak_vram_gb = round(torch.cuda.max_memory_allocated() / (1024**3), 2) if torch.cuda.is_available() else 0.0
    metrics = {
        "base_model": base_model_id,
        "dataset": dataset_repo,
        "train_examples": len(train_rows),
        "val_examples": len(val_rows),
        "trainable_params": trainable,
        "total_params": total,
        "trainable_pct": round(100 * trainable / total, 4),
        "final_train_loss": round(float(train_result.training_loss), 5),
        "final_eval_loss": round(float(eval_result["eval_loss"]), 5),
        "peak_vram_gb": peak_vram_gb,
        "wall_time_min": round((time.time() - t0) / 60.0, 2),
        "train_curve": [{"step": s, "loss": round(float(l), 5)} for s, l in zip(train_steps, train_losses)],
        "eval_curve": [{"step": s, "eval_loss": round(float(l), 5)} for s, l in zip(eval_steps, eval_losses)],
    }
    metrics_path = work_dir / "sft_metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2), flush=True)

    # Push adapter + metrics to Hugging Face Hub
    if hf_token:
        api = HfApi(token=hf_token)
        api.create_repo(repo_id=output_repo, repo_type="model", exist_ok=True, private=False)
        api.upload_folder(
            folder_path=str(adapter_dir),
            repo_id=output_repo,
            repo_type="model",
            commit_message="Upload QLoRA SFT adapter (r=16, 1,440 zero-contamination SBC MCP traces)",
        )
        for extra in (metrics_path, fig_path):
            api.upload_file(
                path_or_fileobj=str(extra),
                path_in_repo=extra.name,
                repo_id=output_repo,
                repo_type="model",
                commit_message=f"Upload {extra.name}",
            )
        print(f"Pushed adapter & metrics -> https://huggingface.co/{output_repo}", flush=True)


if __name__ == "__main__":
    main()
