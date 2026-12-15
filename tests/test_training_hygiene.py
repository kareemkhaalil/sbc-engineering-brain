"""Training hygiene & zero-contamination regression tests for Stage-2 Post-Training."""

from __future__ import annotations

import json
from pathlib import Path

from training.generate_synthetic_traces import _benchmark_signatures, generate_dataset


def test_synthetic_generator_zero_contamination_and_valid_schema(tmp_path: Path):
    """Verify synthetic traces have 0% overlap with the 65 eval cases and valid multi-turn tool schema."""
    stats = generate_dataset(total=60, out_dir=tmp_path, seed=12345)
    assert stats["total"] == 60
    assert stats["eval_benchmark_overlap"] == 0
    eval_sigs = _benchmark_signatures()

    for split in ("train.jsonl", "val.jsonl"):
        lines = (tmp_path / split).read_text(encoding="utf-8").splitlines()
        assert len(lines) > 0
        for raw in lines:
            rec = json.loads(raw)
            assert rec["input_sig"] not in eval_sigs
            msgs = rec["messages"]
            assert msgs[0]["role"] == "system"
            assert msgs[1]["role"] == "user"
            assert msgs[-1]["role"] == "assistant"
            # Final assistant turn must be valid JSON with status in {PASS, FAIL, REFUSED}
            final_obj = json.loads(msgs[-1]["content"])
            assert final_obj.get("status") in ("PASS", "FAIL", "REFUSED")
            # At least one tool call + tool response turn
            assert any(m.get("role") == "tool" for m in msgs)
