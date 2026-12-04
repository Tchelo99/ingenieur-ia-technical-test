"""End-to-end pipeline: question -> AskResponse.

1. Rewrite follow-up questions into standalone ones (only when history is given).
2. Extract the dates of care (deterministic).
3. Retrieve: vector search + amendment expansion + cross-cutting rules (Qdrant).
4. Resolve the text in force at the dates of care (deterministic).
5. Generate a JSON answer (DeepSeek).
6. Run guardrails. Any failure fails closed to "NON COUVERT PAR LES DOCUMENTS".
"""

import logging
from datetime import date

from atlas_assistant.config import get_settings
from atlas_assistant.generation import llm, prompts
from atlas_assistant.guardrails.validators import check_statut, validate
from atlas_assistant.retrieval import retriever
from atlas_assistant.schemas import Answer, AskResponse, Statut
from atlas_assistant.temporal.versioning import (
    extract_care_dates,
    find_seniority_cue,
    resolve,
)

logger = logging.getLogger(__name__)

REFUSAL_TECHNICAL = (
    "Je ne peux pas répondre de façon fiable pour le moment (erreur technique). "
    "Merci de consulter directement les conditions générales et l'avenant."
)


def condense(question: str, history: list[str]) -> str:
    """Standalone version of a follow-up question; the question itself if rewriting fails."""
    if not history:
        return question
    try:
        rewritten = llm.complete_text(
            prompts.CONDENSE_SYSTEM_PROMPT,
            prompts.build_condense_prompt(question, history),
            effort=get_settings().condense_reasoning_effort,
        )
    except llm.LLMError:
        logger.warning("Follow-up rewriting failed, using the raw question")
        return question
    return rewritten.strip().strip('"«» ') or question


def _parse(raw: dict) -> tuple[Answer, str | None, list[str]]:
    statut, flags = check_statut(raw.get("statut", ""))
    sources = raw.get("sources") or []
    if isinstance(sources, str):
        sources = [s for s in sources.replace("|", ",").split(",") if s.strip()]
    answer = Answer(
        reponse=str(raw.get("reponse", "")).strip(),
        sources=[str(s).strip() for s in sources],
        statut=statut,
    )
    raisonnement = raw.get("raisonnement")
    return answer, (str(raisonnement) if raisonnement else None), flags


def _first_effective(retrieved) -> date:
    return min(r.chunk.effective_from for r in retrieved)


def answer(question: str, history: list[str] | None = None) -> AskResponse:
    standalone = condense(question, history or [])
    care_dates = extract_care_dates(standalone)
    retrieved = retriever.retrieve(standalone)
    retrieved_labels = [r.chunk.source_label for r in retrieved]
    context = resolve(retrieved, care_dates)

    base = {
        "question_reformulee": standalone if standalone != question else None,
        "date_soins": care_dates[0] if care_dates else None,
        "dates_detectees": care_dates,
        "regime": context.regime,
        "retrieved": retrieved_labels,
    }

    if context.out_of_range:
        return AskResponse(
            reponse=(
                "Les documents fournis (conditions générales v2026-01 et avenant n° 1) "
                f"s'appliquent aux soins à compter du {_first_effective(retrieved):%d/%m/%Y}. "
                "Pour des soins antérieurs, la version applicable du contrat n'est pas fournie."
            ),
            sources=[],
            statut=Statut.NON_COUVERT,
            guardrail_flags=["date_hors_periode_couverte"],
            **base,
        )

    user_prompt = prompts.build_user_prompt(standalone, context, find_seniority_cue(standalone))
    try:
        raw = llm.complete_json(prompts.SYSTEM_PROMPT, user_prompt)
    except llm.LLMError as exc:
        logger.error("Generation failed: %s", exc)
        return AskResponse(
            reponse=REFUSAL_TECHNICAL,
            sources=[],
            statut=Statut.NON_COUVERT,
            guardrail_flags=["erreur_llm"],
            **base,
        )

    parsed, raisonnement, flags = _parse(raw)
    checked, guard_flags = validate(
        parsed, [r.chunk for r in context.chunks], standalone, raisonnement
    )
    if context.both_regimes and not any(s.startswith("Avenant") for s in checked.sources):
        base["regime"] = "CG v2026-01 (dispositions non modifiées par l'avenant)"
    return AskResponse(
        **checked.model_dump(),
        raisonnement=raisonnement,
        guardrail_flags=flags + guard_flags,
        **base,
    )
