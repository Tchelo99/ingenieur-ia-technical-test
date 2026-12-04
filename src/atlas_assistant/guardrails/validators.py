"""Deterministic post-generation checks. The anti "invented guarantee" layer.

- Cited sources must exist among the retrieved chunks; unknown ones are dropped.
- RÉPONDU with no remaining source -> forced refusal.
- Every amount / percentage / duration in the answer must appear in a cited chunk or be
  derivable by the arithmetic the answer states (e.g. 15 x 55 = 825).
Each check appends a flag to ``guardrail_flags`` so the bench and the UI can show it.
"""

from atlas_assistant.schemas import Answer, RetrievedChunk


def check_sources(answer: Answer, retrieved: list[RetrievedChunk]) -> tuple[Answer, list[str]]:
    raise NotImplementedError


def check_amounts(answer: Answer, retrieved: list[RetrievedChunk]) -> tuple[Answer, list[str]]:
    raise NotImplementedError


def validate(answer: Answer, retrieved: list[RetrievedChunk]) -> tuple[Answer, list[str]]:
    """Run every check in order; return the (possibly downgraded) answer and the flags."""
    raise NotImplementedError
