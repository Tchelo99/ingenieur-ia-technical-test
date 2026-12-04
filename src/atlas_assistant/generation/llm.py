"""DeepSeek client (OpenAI-compatible API): JSON completions with retries and timeouts.

DeepSeek V4 models are reasoning models: the reply carries a separate ``reasoning_content``
field, which is ignored here. Only ``content`` is used.
"""

import json
import logging
from functools import lru_cache
from typing import Any

from openai import OpenAI

from atlas_assistant.config import get_settings

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """The model did not return a usable answer: callers must fail closed."""


@lru_cache
def _client() -> OpenAI:
    s = get_settings()
    if not s.deepseek_api_key.get_secret_value():
        raise LLMError("DEEPSEEK_API_KEY is not set")
    return OpenAI(
        api_key=s.deepseek_api_key.get_secret_value(),
        base_url=s.deepseek_base_url,
        timeout=s.llm_timeout_s,
        max_retries=2,
    )


def _complete(
    system: str, user: str, model: str | None, effort: str | None, json_mode: bool
) -> str:
    s = get_settings()
    kwargs: dict[str, Any] = {
        "model": model or s.llm_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0,
    }
    if effort:
        kwargs["reasoning_effort"] = effort
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    response = _client().chat.completions.create(**kwargs)
    return (response.choices[0].message.content or "").strip()


def complete_json(
    system: str, user: str, model: str | None = None, effort: str | None = None
) -> dict[str, Any]:
    """JSON-mode completion at temperature 0.

    Retry once on empty or invalid JSON, then raise ``LLMError`` so the caller fails closed.
    """
    effort = effort if effort is not None else get_settings().llm_reasoning_effort
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            content = _complete(system, user, model, effort, json_mode=True)
            data = json.loads(content)
            if not isinstance(data, dict):
                raise ValueError("JSON root is not an object")
            return data
        except (json.JSONDecodeError, ValueError) as exc:
            last_error = exc
            logger.warning("Invalid JSON from model (attempt %s): %s", attempt + 1, exc)
        except Exception as exc:  # network, auth, rate limit: already retried by the SDK
            raise LLMError(f"LLM call failed: {exc}") from exc
    raise LLMError(f"No valid JSON after retry: {last_error}")


def complete_text(
    system: str, user: str, model: str | None = None, effort: str | None = None
) -> str:
    """Plain completion, used for follow-up question rewriting."""
    try:
        return _complete(system, user, model, effort, json_mode=False)
    except Exception as exc:
        raise LLMError(f"LLM call failed: {exc}") from exc
