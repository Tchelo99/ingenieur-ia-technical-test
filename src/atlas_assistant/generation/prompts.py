"""Prompts (in French). Few-shot examples must NOT reuse the 20 evaluation questions.

System prompt hard rules (to write):
1. Use only the provided excerpts, never general insurance knowledge.
2. Every amount, rate or duration must come from a cited excerpt.
3. False premise in the question -> correct it explicitly, do not compute on it.
4. Excerpts do not answer -> statut "NON COUVERT PAR LES DOCUMENTS".
5. Cite with the exact labels given, e.g. "CG art. 4.4", "Avenant art. 1".
6. Output strict JSON: {"reponse", "sources", "statut", "raisonnement"}.
"""

from atlas_assistant.temporal.versioning import ResolvedContext

SYSTEM_PROMPT = ""  # TODO


def build_user_prompt(question: str, context: ResolvedContext) -> str:
    """Render the question, the regime applied and the labelled excerpts."""
    raise NotImplementedError


def build_condense_prompt(question: str, history: list[str]) -> str:
    """Prompt that rewrites a follow-up question ('Et pour ... ?') into a standalone one."""
    raise NotImplementedError
