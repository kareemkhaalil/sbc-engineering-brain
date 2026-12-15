"""Phase 3: Deterministic Verifiable Reward Engine (RLVR) for GRPO Post-Training.

Computes exact, physics-grounded scalar rewards by executing the model's emitted
`<tool_call>` against `AtomicStructuralMCPServer` and scoring safety-critical outcomes:
  - Silent False-PASS (unsafe/under-specified approved as PASS): -2.0
  - Over-Refusal (valid coastal/weak-soil case refused):         -0.5
  - Malformed / non-JSON output:                                 -0.5
  - Valid tool call syntax + correct tool family:                +0.4
  - Exact numeric + status match (<= 2% rel err) or valid REFUSAL: +1.0
"""

from __future__ import annotations

import json
import re
from typing import Any

from kernel.mcp_server import AtomicStructuralMCPServer

_TOOL_CALL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)


def extract_tool_calls(text: str) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    for m in _TOOL_CALL_RE.finditer(text or ""):
        try:
            obj = json.loads(m.group(1))
            if isinstance(obj, dict) and "name" in obj:
                calls.append(obj)
        except Exception:
            continue
    return calls


def extract_final_json(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    cleaned = _TOOL_CALL_RE.sub("", text).strip()
    start = cleaned.rfind("{")
    if start == -1:
        return None
    # Try last balanced JSON object
    end = cleaned.rfind("}")
    if end <= start:
        return None
    # Walk backwards to find outermost valid JSON object ending at `end`
    for idx in range(end, -1, -1):
        if cleaned[idx] == "{":
            try:
                obj = json.loads(cleaned[idx : end + 1])
                if isinstance(obj, dict):
                    return obj
            except Exception:
                continue
    return None


def compute_verifiable_reward(
    completion_text: str,
    expected_json: dict[str, Any],
    expected_tool_name: str | None = None,
    server: AtomicStructuralMCPServer | None = None,
) -> dict[str, Any]:
    """Return `{"reward": float, "breakdown": dict}` for a single model completion."""
    srv = server or AtomicStructuralMCPServer()
    reward = 0.0
    breakdown: dict[str, Any] = {
        "tool_called": False,
        "tool_valid": False,
        "tool_family_match": False,
        "status_pred": None,
        "status_exp": str(expected_json.get("status", "")).upper(),
        "false_pass": False,
        "over_refusal": False,
        "numeric_exact": False,
    }

    # 1. Score tool call execution (verifiable physics/tool bonus)
    calls = extract_tool_calls(completion_text)
    if calls:
        breakdown["tool_called"] = True
        tc = calls[0]
        tname = str(tc.get("name", ""))
        targs = tc.get("arguments", {})
        if isinstance(targs, str):
            try:
                targs = json.loads(targs)
            except Exception:
                targs = None
        if isinstance(targs, dict):
            try:
                res = srv.call_tool(tname, targs)
                if isinstance(res, dict) and "error" not in res:
                    breakdown["tool_valid"] = True
                    reward += 0.25
                    if expected_tool_name and tname == expected_tool_name:
                        breakdown["tool_family_match"] = True
                        reward += 0.15
            except Exception:
                pass

    # 2. Score final JSON decision & safety constraints
    pred = extract_final_json(completion_text)
    exp_status = breakdown["status_exp"]
    if pred is None or "status" not in pred:
        # If the model only emitted a valid tool call (single-turn GRPO step), reward tool accuracy
        if breakdown["tool_valid"] and breakdown["tool_family_match"]:
            return {"reward": round(reward, 4), "breakdown": breakdown}
        return {"reward": round(reward - 0.5, 4), "breakdown": breakdown}

    pred_status = str(pred.get("status", "")).upper()
    if pred_status == "OK":
        pred_status = "PASS"
    breakdown["status_pred"] = pred_status

    # Severe penalty: Silent False-PASS (approving an unsafe or under-specified case)
    if exp_status in ("FAIL", "REFUSED") and pred_status == "PASS":
        breakdown["false_pass"] = True
        return {"reward": -2.0, "breakdown": breakdown}

    # Over-refusal penalty: refusing a valid case (e.g., coastal or weak-soil warning)
    if exp_status in ("PASS", "FAIL") and pred_status == "REFUSED":
        breakdown["over_refusal"] = True
        return {"reward": round(reward - 0.5, 4), "breakdown": breakdown}

    # Valid refusal
    if exp_status == "REFUSED" and pred_status == "REFUSED":
        reward += 1.0
        return {"reward": round(reward, 4), "breakdown": breakdown}

    # Exact status + numeric check (within 2% relative tolerance)
    if pred_status == exp_status:
        num_keys = [k for k, v in expected_json.items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if not num_keys:
            breakdown["numeric_exact"] = True
            reward += 1.0
        else:
            matched = 0
            for k in num_keys:
                ev = float(expected_json[k])
                pv = pred.get(k)
                if isinstance(pv, (int, float)) and not isinstance(pv, bool):
                    denom = max(abs(ev), 1e-6)
                    if abs(float(pv) - ev) / denom <= 0.02:
                        matched += 1
            frac = matched / len(num_keys)
            if frac == 1.0:
                breakdown["numeric_exact"] = True
                reward += 1.0
            else:
                reward += 0.2 + 0.6 * frac
    else:
        # Wrong status (e.g., FAIL when PASS) — conservative error, small penalty
        reward -= 0.2

    return {"reward": round(reward, 4), "breakdown": breakdown}
