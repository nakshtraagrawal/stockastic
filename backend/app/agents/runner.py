"""Run an agent: versioned prompt + JSON input -> validated Pydantic output, with one retry, fail closed."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError

from app.agents.llm import extract_json, llm
from app.settings import PROMPTS_DIR


class AgentOutputInvalid(Exception):
    """Second validation failure -> pipeline decides NO_TRADE (AGENT_OUTPUT_INVALID)."""

    def __init__(self, msg: str, result: "AgentResult | None" = None):
        super().__init__(msg)
        self.result = result


@dataclass
class AgentResult:
    agent: str
    output: BaseModel | None
    provider: str
    model: str
    prompt_version: str
    input: dict
    latency_ms: int = 0
    tokens_in: int | None = None
    tokens_out: int | None = None
    error: str | None = None
    attempts: list[str] = field(default_factory=list)


def load_prompt(agent: str) -> tuple[str, str]:
    text = (PROMPTS_DIR / f"{agent}.md").read_text(encoding="utf-8")
    m = re.search(r"^version:\s*(\S+)", text, flags=re.M)
    return text, m.group(1) if m else f"{agent}@0"


def run_agent(agent: str, schema: type[BaseModel], payload: dict, *, tier: str,
              temperature: float = 0.2, cached: dict | None = None) -> AgentResult:
    system, version = load_prompt(agent)
    if cached is not None:  # replay: serve the recorded LLM output, still schema-validated
        return AgentResult(agent, schema.model_validate(cached), "replay-cache", "recorded", version, payload)

    schema_json = json.dumps(schema.model_json_schema())
    user = (f"INPUT JSON:\n{json.dumps(payload, default=str, indent=1)}\n\n"
            f"Return ONLY a JSON object matching this JSON schema:\n{schema_json}")
    res = AgentResult(agent, None, "", "", version, payload)
    last_err = ""
    for attempt in range(2):
        prompt = user if attempt == 0 else (
            f"{user}\n\nYour previous answer was invalid:\n{last_err[:800]}\nFix it and return valid JSON only.")
        try:
            out = llm(system, prompt, tier=tier, json_schema=schema.model_json_schema(), temperature=temperature)
        except Exception as exc:  # provider errors (e.g. JSON validation 400s) also get the one retry
            last_err = f"LLM call failed: {exc}"
            if attempt == 0:
                continue
            res.error = f"LLM_CALL_FAILED: {exc}"
            raise AgentOutputInvalid(res.error, res) from exc
        res.provider, res.model = out.provider, out.model
        res.latency_ms += out.latency_ms
        res.tokens_in = (res.tokens_in or 0) + (out.tokens_in or 0)
        res.tokens_out = (res.tokens_out or 0) + (out.tokens_out or 0)
        res.attempts.append(out.text)
        try:
            res.output = schema.model_validate(extract_json(out.text))
            return res
        except (ValidationError, ValueError) as exc:
            last_err = str(exc)
    res.error = f"AGENT_OUTPUT_INVALID: {last_err[:500]}"
    raise AgentOutputInvalid(res.error, res)
