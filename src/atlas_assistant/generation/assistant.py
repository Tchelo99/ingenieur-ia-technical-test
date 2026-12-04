"""End-to-end pipeline: question -> AskResponse.

1. Rewrite follow-up questions into standalone ones (when history is given).
2. Extract the date of care (deterministic).
3. Retrieve + expand amendments (Qdrant).
4. Resolve the text in force at the date of care.
5. Generate a JSON answer (DeepSeek).
6. Run guardrails; any failure fails closed to "NON COUVERT PAR LES DOCUMENTS".
"""

from atlas_assistant.schemas import AskResponse


def answer(question: str, history: list[str] | None = None) -> AskResponse:
    raise NotImplementedError
