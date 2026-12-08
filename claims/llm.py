"""The one place the zero-trust checks call a model (Anthropic Messages API).

Used by scripts/support_check.py (judge) and scripts/regression_agent.py (answerer).
The key comes from ANTHROPIC_API_KEY (a GitHub Actions secret in CI). Without it the
calling script reports its check as SKIPPED: never as passed.
"""
from __future__ import annotations

import json
import os

DEFAULT_MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class NoKey(Exception):
    pass


class ModelError(Exception):
    pass


def model_from_env(var: str) -> str:
    return os.environ.get(var) or DEFAULT_MODEL


def client():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise NoKey("ANTHROPIC_API_KEY is not set")
    import anthropic
    return anthropic.Anthropic()


def create(cl, **kw):
    """messages.create with server-side refusal fallbacks; the serving model is in .model."""
    resp = cl.beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **kw)
    if resp.stop_reason == "refusal":
        raise ModelError(f"model refused (stop_details: {getattr(resp, 'stop_details', None)})")
    if resp.stop_reason == "max_tokens":
        raise ModelError("response hit max_tokens")
    return resp


def call_json(cl, model: str, system: str, user: str, schema: dict,
              effort: str = "high", max_tokens: int = 16000) -> tuple[dict, str]:
    """One structured-output call: (parsed JSON, model that served it)."""
    resp = create(cl, model=model, max_tokens=max_tokens, system=system,
                  messages=[{"role": "user", "content": user}],
                  output_config={"effort": effort,
                                 "format": {"type": "json_schema", "schema": schema}})
    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        return json.loads(text), resp.model
    except json.JSONDecodeError as e:
        raise ModelError(f"model did not return JSON: {e}") from e
