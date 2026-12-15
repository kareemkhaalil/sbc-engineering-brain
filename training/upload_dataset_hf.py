"""Upload generated training dataset to Hugging Face Hub (`kareemKhalil/sbc-structural-tool-traces`)."""

from __future__ import annotations

from pathlib import Path
from huggingface_hub import HfApi


def main() -> None:
    repo_id = "kareemKhalil/sbc-structural-tool-traces"
    data_dir = Path(__file__).resolve().parent / "data"
    api = HfApi()
    api.create_repo(repo_id=repo_id, repo_type="dataset", exist_ok=True, private=False)
    for fname in ("train.jsonl", "val.jsonl", "dataset_stats.json"):
        fpath = data_dir / fname
        if not fpath.exists():
            raise FileNotFoundError(f"Missing {fpath}")
        api.upload_file(
            path_or_fileobj=str(fpath),
            path_in_repo=fname,
            repo_id=repo_id,
            repo_type="dataset",
            commit_message=f"Upload {fname} (1,600 zero-contamination SBC MCP traces)",
        )
        print(f"Uploaded {fname} -> https://huggingface.co/datasets/{repo_id}")


if __name__ == "__main__":
    main()
