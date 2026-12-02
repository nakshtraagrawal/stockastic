"""Provider-agnostic LLM wrapper: ollama | groq | anthropic. Returns raw text + usage metadata."""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass

import httpx

from app.data import usage
from app.settings import get_settings

log = logging.getLogger(__name__)

GROQ_BASE = "https://api.groq.com/openai/v1"
GROQ_DEFAULTS = {"fast": "openai/gpt-oss-20b", "strong": "openai/gpt-oss-120b"}
ANTHROPIC_DEFAULT = "claude-haiku-5-5"


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    latency_ms: int
    tokens_in: int | None = None
    tokens_out: int | None = None


def model_for(tier: str) -> tuple[str, str]:
    s = get_settings()
    configured = s.llm_model_fast if tier == "fast" else s.llm_model_strong
    if s.llm_provider == "groq" and (":" in configured or not configured):
        return "groq", GROQ_DEFAULTS[tier]  # ollama-style tag configured -> use a Groq model
    if s.llm_provider == "anthropic" and not configured.startswith("claude"):
        return "anthropic", ANTHROPIC_DEFAULT
    return s.llm_provider, configured


def llm(system: str, user: str, *, tier: str = "fast", json_schema: dict | None = None,
        temperature: float = 0.2, max_tokens: int = 1200) -> LLMResult:
    provider, model = model_for(tier)
    t0 = time.perf_counter()
    if provider == "ollama":
        text, tin, tout = _ollama(model, system, user, json_schema, temperature)
    elif provider == "groq":
        text, tin, tout = _groq(model, system, user, temperature, max_tokens)
    elif provider == "anthropic":
        text, tin, tout = _anthropic(model, system, user, temperature, max_tokens)
    else:
        raise RuntimeError(f"Unknown LLM_PROVIDER {provider!r}")
    ms = int((time.perf_counter() - t0) * 1000)
    usage.record_tokens(model, (tin or 0) + (tout or 0))
    log.info("llm provider=%s model=%s latency_ms=%d tokens_in=%s tokens_out=%s", provider, model, ms, tin, tout)
    return LLMResult(text=text, provider=provider, model=model, latency_ms=ms, tokens_in=tin, tokens_out=tout)


def _ollama(model, system, user, schema, temperature):
    s = get_settings()
    body = {"model": model, "stream": False, "think": False, "format": schema or "json",
            "options": {"temperature": temperature},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    r = httpx.post(f"{s.ollama_base_url.rstrip('/')}/api/chat", json=body, timeout=180)
    r.raise_for_status()
    d = r.json()
    return d["message"]["content"], d.get("prompt_eval_count"), d.get("eval_count")


def _groq(model, system, user, temperature, max_tokens):
    key = get_settings().groq_api_key
    if not key:
        raise RuntimeError("GROQ_API_KEY missing")
    body = {"model": model, "temperature": temperature, "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    for attempt in range(3):
        r = httpx.post(f"{GROQ_BASE}/chat/completions", json=body, timeout=60,
                       headers={"Authorization": f"Bearer {key}"})
        if r.status_code == 429 and attempt < 2:  # free-tier rate limit: back off briefly
            time.sleep(float(r.headers.get("retry-after", 2)))
            continue
        break
    usage.record_rate_headers(model, dict(r.headers))
    if r.status_code != 200:
        raise RuntimeError(f"Groq HTTP {r.status_code}: {r.text[:300]}")
    d = r.json()
    u = d.get("usage") or {}
    return d["choices"][0]["message"]["content"], u.get("prompt_tokens"), u.get("completion_tokens")


def _anthropic(model, system, user, temperature, max_tokens):
    import anthropic
    key = get_settings().anthropic_api_key
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY missing")
    client = anthropic.Anthropic(api_key=key)
    msg = client.messages.create(model=model, max_tokens=max_tokens, temperature=temperature,
                                 system=system + "\nRespond with a single JSON object only.",
                                 messages=[{"role": "user", "content": user}])
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    return text, msg.usage.input_tokens, msg.usage.output_tokens


def extract_json(text: str) -> dict:
    t = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.M).strip()
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        a, b = t.find("{"), t.rfind("}")
        if a >= 0 and b > a:
            return json.loads(t[a:b + 1])
        raise
