#!/usr/bin/env python3
"""
Zero-dependency LLM client for SBC-Bench B0/B1 baselines.
Supports:
- Google Gemini REST API (GEMINI_API_KEY)
- OpenAI-compatible API (OPENAI_API_KEY / GROQ_API_KEY / OPENROUTER_API_KEY / Ollama localhost)
"""
import json
import os
import re
import urllib.request
import urllib.error


def extract_json(text: str) -> dict:
    """Extract first valid JSON object from LLM response text."""
    text = text.strip()
    # Strip markdown code fences if present
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if m:
        text = m.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start:end + 1]
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"raw_text": text[:500], "parse_error": True}


def call_llm(prompt: str, model: str, temperature: float = 0.0, seed: int = 42, base_url: str = None) -> str:
    # 1. Gemini REST API
    gemini_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if gemini_key and ("gemini" in model.lower() or "gemma" in model.lower()) and not base_url:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "seed": seed, "responseMimeType": "application/json"},
        }
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["candidates"][0]["content"]["parts"][0]["text"]

    # 2. OpenAI-compatible API (OpenAI / Groq / OpenRouter / Ollama)
    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("GROQ_API_KEY") or os.environ.get("OPENROUTER_API_KEY") or "ollama"
    if not base_url:
        if os.environ.get("GROQ_API_KEY"):
            base_url = "https://api.groq.com/openai/v1"
        elif os.environ.get("OPENROUTER_API_KEY"):
            base_url = "https://openrouter.ai/api/v1"
        elif os.environ.get("OPENAI_API_KEY"):
            base_url = "https://api.openai.com/v1"
        else:
            base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1")

    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "seed": seed,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]
