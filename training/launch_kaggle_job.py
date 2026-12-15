"""Reusable launcher for private Kaggle GPU jobs (Stage 2 SFT / GRPO / Eval / GGUF).

Reads the Hugging Face token from `~/.cache/huggingface/token` at runtime and writes
the Kaggle bundle into gitignored `dist/kaggle_jobs/<slug>/` so secrets never enter git.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--slug", required=True, help="Kaggle kernel slug (e.g., sbc-qwen7b-qlora-sft)")
    parser.add_argument("--title", required=True, help="Kaggle kernel title")
    parser.add_argument("--entry-script", required=True, help="Repo-relative Python script (e.g., training/train_sft_kaggle.py)")
    parser.add_argument("--username", default="kareem2003khalil")
    parser.add_argument("--extra-args", default="", help="Optional CLI args passed to entry script")
    args = parser.parse_args()

    hf_token_path = Path.home() / ".cache" / "huggingface" / "token"
    if not hf_token_path.exists():
        raise FileNotFoundError(f"HF token not found at {hf_token_path}")
    hf_token = hf_token_path.read_text(encoding="utf-8").strip()

    job_dir = ROOT / "dist" / "kaggle_jobs" / args.slug
    job_dir.mkdir(parents=True, exist_ok=True)

    meta = {
        "id": f"{args.username}/{args.slug}",
        "title": args.title,
        "code_file": "run_job.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": "true",
        "enable_gpu": "true",
        "enable_tpu": "false",
        "enable_internet": "true",
        "dataset_sources": [],
        "competition_sources": [],
        "kernel_sources": [],
        "model_sources": [],
    }
    (job_dir / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    runner = f'''import os, shlex, subprocess, sys
from pathlib import Path

os.environ["HF_TOKEN"] = {hf_token!r}
os.environ["HF_HOME"] = "/tmp/hf_cache"

repo = Path("/tmp/sbc_repo")
if repo.exists():
    subprocess.run(["git", "-C", str(repo), "pull", "origin", "main"], check=True)
else:
    subprocess.run(["git", "clone", "--depth", "1", "https://github.com/kareemkhaalil/sbc-engineering-brain.git", str(repo)], check=True)

cmd = [sys.executable, str(repo / {args.entry_script!r})]
extra = {args.extra_args!r}.strip()
if extra:
    cmd.extend(shlex.split(extra))
print("Launching:", " ".join(cmd), flush=True)
subprocess.run(cmd, cwd=str(repo), check=True)
'''
    (job_dir / "run_job.py").write_text(runner, encoding="utf-8")

    kaggle_exe = ROOT / "engine" / ".venv" / "Scripts" / "kaggle.exe"
    subprocess.run([str(kaggle_exe), "kernels", "push", "-p", str(job_dir)], check=True)
    print(f"Pushed private Kaggle GPU kernel: https://www.kaggle.com/code/{args.username}/{args.slug}")


if __name__ == "__main__":
    main()
