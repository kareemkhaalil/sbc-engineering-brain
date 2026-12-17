"""Phase 5: Merge LoRA Adapter -> FP16 -> GGUF (Q4_K_M) on Kaggle & Upload to Hugging Face Hub.

Runs 100% on Kaggle (30 GB RAM) so the user's laptop does zero heavy work.
Produces:
  - `sbc-qwen2.5-7b-q4_k_m.gguf` (~4.6 GB, ready for offline Ollama / llama.cpp on 8 GB laptops)
  - `Modelfile` (one-command `ollama create sbc-qwen2.5-7b -f Modelfile`)
Uploads both to `kareemKhalil/sbc-qwen2.5-7b-gguf`.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HOME", "/tmp/hf_cache")


def main() -> None:
    t0 = time.time()
    subprocess.run([sys.executable, "-m", "pip", "uninstall", "-y", "-q", "torchao"], check=False)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "peft>=0.13.0", "huggingface_hub>=0.25.0", "gguf", "sentencepiece"], check=True)

    import torch
    from huggingface_hub import HfApi
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    hf_token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
    base_id = "Qwen/Qwen2.5-7B-Instruct"
    grpo_repo = "kareemKhalil/sbc-qwen2.5-7b-grpo"
    sft_repo = "kareemKhalil/sbc-qwen2.5-7b-sft"
    gguf_repo = "kareemKhalil/sbc-qwen2.5-7b-gguf"

    # Prefer GRPO adapter if published, else SFT adapter
    api = HfApi(token=hf_token)
    adapter_repo = sft_repo
    try:
        api.repo_info(repo_id=grpo_repo, repo_type="model")
        adapter_repo = grpo_repo
    except Exception:
        pass
    print(f"Merging {base_id} + {adapter_repo} -> FP16 ...", flush=True)

    merged_dir = Path("/tmp/merged_sbc_qwen7b")
    merged_dir.mkdir(parents=True, exist_ok=True)
    work_dir = Path("/kaggle/working") if Path("/kaggle/working").exists() else Path("dist/gguf_out")
    work_dir.mkdir(parents=True, exist_ok=True)

    tokenizer = AutoTokenizer.from_pretrained(base_id, trust_remote_code=True, token=hf_token)
    base_model = AutoModelForCausalLM.from_pretrained(
        base_id,
        dtype=torch.float16,
        device_map="cpu",
        low_cpu_mem_usage=True,
        trust_remote_code=True,
        token=hf_token,
    )
    model = PeftModel.from_pretrained(base_model, adapter_repo, token=hf_token)
    merged = model.merge_and_unload()
    merged.save_pretrained(str(merged_dir), safe_serialization=True)
    tokenizer.save_pretrained(str(merged_dir))
    del merged, model, base_model

    # Clone & build llama.cpp quantizer
    lcpp = Path("/tmp/llama.cpp")
    if not lcpp.exists():
        subprocess.run(["git", "clone", "--depth", "1", "https://github.com/ggml-org/llama.cpp.git", str(lcpp)], check=True)
    subprocess.run(["cmake", "-B", str(lcpp / "build"), "-S", str(lcpp), "-DGGML_CUDA=OFF"], check=True)
    subprocess.run(["cmake", "--build", str(lcpp / "build"), "--target", "llama-quantize", "-j4"], check=True)

    f16_gguf = Path("/tmp/sbc-qwen2.5-7b-f16.gguf")
    q4_gguf = work_dir / "sbc-qwen2.5-7b-q4_k_m.gguf"

    subprocess.run(
        [sys.executable, str(lcpp / "convert_hf_to_gguf.py"), str(merged_dir), "--outfile", str(f16_gguf), "--outtype", "f16"],
        check=True,
    )
    quant_bin = lcpp / "build" / "bin" / "llama-quantize"
    subprocess.run([str(quant_bin), str(f16_gguf), str(q4_gguf), "Q4_K_M"], check=True)
    f16_gguf.unlink(missing_ok=True)

    modelfile = work_dir / "Modelfile"
    modelfile.write_text(
        "FROM ./sbc-qwen2.5-7b-q4_k_m.gguf\n"
        "PARAMETER temperature 0.0\n"
        "PARAMETER num_ctx 8192\n"
        'SYSTEM "You are SBC-Qwen-7B, a safety-first structural engineering orchestrator using the Atomic Structural MCP Server. Never guess building-code numbers; always invoke deterministic MCP tools and return status REFUSED on missing critical inputs or invalid 3D topology."\n',
        encoding="utf-8",
    )

    size_gb = q4_gguf.stat().st_size / (1024**3)
    print(f"Exported {q4_gguf.name} ({size_gb:.2f} GB) in {(time.time() - t0)/60:.1f} min", flush=True)

    if hf_token:
        api.create_repo(repo_id=gguf_repo, repo_type="model", exist_ok=True, private=False)
        for f in (q4_gguf, modelfile):
            api.upload_file(
                path_or_fileobj=str(f),
                path_in_repo=f.name,
                repo_id=gguf_repo,
                repo_type="model",
                commit_message=f"Upload {f.name} merged from {adapter_repo}",
            )
        print(f"Uploaded GGUF product -> https://huggingface.co/{gguf_repo}", flush=True)


if __name__ == "__main__":
    main()
