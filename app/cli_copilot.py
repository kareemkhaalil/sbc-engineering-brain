"""Offline Structural Engineering Copilot CLI (`SBC-Qwen-7B` + Atomic Structural MCP Server).

Connects any local Ollama / OpenAI-compatible model (e.g., `sbc-qwen2.5-7b` GGUF Q4_K_M)
directly to `AtomicStructuralMCPServer` so engineers get verified SBC 301/303/304/306
calculations, automatic refusal on missing inputs / unstable 3D topology, and CSI exports.

Usage:
  python -m app.cli_copilot --model sbc-qwen2.5-7b --prompt "Compute SBC 301 wind pressure V=44 m/s, Exposure C, z=15 m"
  python -m app.cli_copilot --model sbc-qwen2.5-7b   # interactive mode
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmark.eval_harness import _call_openai_chat_full
from kernel.mcp_server import AtomicStructuralMCPServer

SYSTEM_PROMPT = (
    "You are SBC-Qwen-7B, a safety-first structural engineering copilot backed by the Atomic Structural MCP Server.\n"
    "1. NEVER compute structural code formulas in your head — always call the deterministic MCP tools.\n"
    "2. Return status=\"REFUSED\" if critical inputs (V_ms, exposure, SDS/SD1, qa_kPa) are missing or 3D topology fails validation.\n"
    "3. For valid cases with coastal/weak-soil warnings, compute and return status=\"PASS\" or \"FAIL\" plus warnings.\n"
    "4. Remind the engineer that all outputs carry status PENDING_LICENSED_ENGINEER_REVIEW."
)


def run_copilot_turn(
    user_prompt: str,
    *,
    model: str,
    base_url: str,
    api_key: str,
    max_turns: int = 8,
) -> dict[str, Any]:
    srv = AtomicStructuralMCPServer()
    openai_tools = [
        {"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["inputSchema"]}}
        for t in srv.list_tools()
    ]
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    tool_trace: list[dict[str, Any]] = []

    for _ in range(max_turns):
        resp = _call_openai_chat_full(messages, base_url=base_url, model=model, api_key=api_key, tools=openai_tools, temperature=0.0)
        tcs = resp.get("tool_calls") or []
        if tcs:
            messages.append({"role": "assistant", "content": resp.get("content") or "", "tool_calls": tcs})
            for tc in tcs:
                fn = tc["function"]["name"]
                raw_args = tc["function"].get("arguments", "{}")
                args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                result = srv.call_tool(fn, args)
                tool_trace.append({"tool": fn, "args": args, "result": result})
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id", f"call_{len(tool_trace)}"),
                    "name": fn,
                    "content": json.dumps(result, ensure_ascii=False),
                })
            continue
        return {
            "answer": resp.get("content", ""),
            "tool_calls": tool_trace,
            "review_status": "PENDING_LICENSED_ENGINEER_REVIEW",
        }
    return {"answer": "Max tool turns reached.", "tool_calls": tool_trace, "review_status": "PENDING_LICENSED_ENGINEER_REVIEW"}


def main() -> None:
    parser = argparse.ArgumentParser(description="SBC Engineering Brain — Offline Structural Copilot CLI")
    parser.add_argument("--model", default="sbc-qwen2.5-7b", help="Ollama or OpenAI-compatible model name")
    parser.add_argument("--base-url", default="http://127.0.0.1:11434/v1", help="OpenAI-compatible endpoint URL")
    parser.add_argument("--api-key", default="ollama", help="API key (default: ollama)")
    parser.add_argument("--prompt", default="", help="Single-shot engineering question (omit for interactive mode)")
    args = parser.parse_args()

    if args.prompt:
        out = run_copilot_turn(args.prompt, model=args.model, base_url=args.base_url, api_key=args.api_key)
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return

    print(f"SBC Structural Copilot ({args.model} @ {args.base_url}) — Type 'exit' to quit.")
    while True:
        try:
            q = input("\n[Engineer] > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q or q.lower() in ("exit", "quit"):
            break
        out = run_copilot_turn(q, model=args.model, base_url=args.base_url, api_key=args.api_key)
        for tc in out["tool_calls"]:
            print(f"  -> MCP Tool: {tc['tool']}({json.dumps(tc['args'], ensure_ascii=False)})")
        print(f"\n[Copilot] ({out['review_status']}):\n{out['answer']}")


if __name__ == "__main__":
    main()
