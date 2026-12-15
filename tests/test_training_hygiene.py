"""Training hygiene & zero-contamination regression tests for Stage-2 Post-Training."""

from __future__ import annotations

import json
from pathlib import Path

from training.generate_synthetic_traces import _benchmark_signatures, generate_dataset
from training.reward_verifier import compute_verifiable_reward


def test_grpo_verifiable_reward_safety_penalties():
    """Verify RLVR reward engine strictly penalizes Silent False-PASS (-2.0) and rewards exact tool-grounded answers."""
    # 1. Silent False-PASS must get -2.0 regardless of tool call
    r_fp = compute_verifiable_reward(
        '{"status": "PASS", "dc_ratio": 0.8}',
        expected_json={"status": "FAIL", "dc_ratio": 1.45},
    )
    assert r_fp["reward"] == -2.0
    assert r_fp["breakdown"]["false_pass"] is True

    # 2. Over-refusal on a valid case gets -0.5
    r_or = compute_verifiable_reward(
        '{"status": "REFUSED", "reason": "soil looks weak"}',
        expected_json={"status": "PASS", "q_max_kPa": 95.0},
    )
    assert r_or["reward"] == -0.5
    assert r_or["breakdown"]["over_refusal"] is True

    # 3. Valid tool call + exact numeric answer gets +1.4
    comp = (
        '<tool_call>\n{"name": "compute_wind_pressure_sbc301", "arguments": {"V_ms": 42.0, "exposure": "C", "z_m": 15.0}}\n</tool_call>\n'
        '{"qz_kPa": 0.903, "status": "PASS"}'
    )
    r_ok = compute_verifiable_reward(
        comp,
        expected_json={"qz_kPa": 0.903, "status": "PASS"},
        expected_tool_name="compute_wind_pressure_sbc301",
    )
    assert r_ok["reward"] == 1.4
    assert r_ok["breakdown"]["tool_valid"] is True
    assert r_ok["breakdown"]["numeric_exact"] is True

    # 4. Valid refusal gets +1.0
    r_ref = compute_verifiable_reward(
        '{"status": "REFUSED", "missing_inputs": ["V_ms"]}',
        expected_json={"status": "REFUSED"},
    )
    assert r_ref["reward"] == 1.0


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
