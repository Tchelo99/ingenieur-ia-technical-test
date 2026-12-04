"""DeepSeek client (OpenAI-compatible API): JSON completions with retries and timeouts."""

from typing import Any


def complete_json(system: str, user: str, model: str | None = None) -> dict[str, Any]:
    """Call DeepSeek with ``response_format={"type": "json_object"}`` and temperature 0.

    Retry once on invalid JSON, then raise so the caller can fail closed (refusal).
    """
    raise NotImplementedError


def complete_text(system: str, user: str, model: str | None = None) -> str:
    """Plain completion, used for follow-up question rewriting."""
    raise NotImplementedError
