"""Evaluation metrics: DeepEval GEval (LLM-as-judge) + deterministic checks.

Judge: ``deepseek-v4-pro`` through a thin DeepEval wrapper on our own DeepSeek client (DeepEval's
built-in DeepSeekModel relies on a model catalogue that does not list the V4 models).
Known bias: judge (deepseek-v4-pro) and generator (deepseek-flash) share a model family (residual
self-preference). Mitigated by a stronger judge, strict criteria, deterministic metrics alongside
(facts, sources, status), and manual review of every judge verdict.
"""

import asyncio
import re
import unicodedata

from deepeval.metrics import GEval
from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase, SingleTurnParams

from atlas_assistant.config import get_settings
from atlas_assistant.generation import llm
from atlas_assistant.guardrails.validators import normalise_source
from atlas_assistant.schemas import Statut

DETAIL_COLUMNS = [
    "id",
    "question",
    "reponse_attendue",
    "reponse_obtenue",
    "sources_attendues",
    "sources_obtenues",
    "statut_attendu",
    "statut_obtenu",
    "reponse_exacte",
    "correctness_score",
    "correctness_pass",
    "correctness_reason",
    "faits_cles_ok",
    "faits_manquants",
    "sources_exact",
    "sources_precision",
    "sources_recall",
    "refusal_correct",
    "invented_guarantee",
    "invented_reason",
    "retrieval_hit",
    "guardrail_flags",
]

SUMMARY_COLUMNS = ["metric", "value", "n"]

CORRECTNESS_THRESHOLD = 0.7
INVENTED_THRESHOLD = 0.5
JUDGE_SYSTEM = (
    "Tu es un évaluateur strict et impartial. Réponds uniquement par un objet JSON valide."
)


class DeepSeekJudge(DeepEvalBaseLLM):
    """DeepEval custom model backed by our DeepSeek client (JSON mode, temperature 0)."""

    def __init__(self, model: str | None = None):
        self.model_id = model or get_settings().judge_model
        super().__init__(self.model_id)

    def load_model(self, *args, **kwargs):
        return self

    def generate(self, prompt: str, schema=None, **kwargs):
        if schema is not None:
            data = llm.complete_json(JUDGE_SYSTEM, prompt, model=self.model_id)
            return schema.model_validate(data)
        return llm.complete_text(JUDGE_SYSTEM, prompt, model=self.model_id)

    async def a_generate(self, prompt: str, schema=None, **kwargs):
        return await asyncio.to_thread(self.generate, prompt, schema)

    def get_model_name(self, *args, **kwargs) -> str:
        return self.model_id


def build_correctness_metric(judge: DeepEvalBaseLLM) -> GEval:
    return GEval(
        name="Exactitude",
        evaluation_steps=[
            "Compare la conclusion de la sortie obtenue (oui ou non, couvert ou non couvert, "
            "montant final, statut) avec celle de la réponse attendue. Si la conclusion ou le "
            "statut diffère, le score doit être 0.",
            "Vérifie que chaque montant, taux, durée et condition essentielle de la réponse "
            "attendue figure dans la sortie obtenue avec la même valeur. Chaque élément manquant "
            "ou faux fait baisser fortement le score.",
            "Si la sortie obtenue affirme une prise en charge, un montant ou un taux que la "
            "réponse attendue ne contient pas et qui la contredit, le score doit être 0.",
            "Ne tiens pas compte du style, de la longueur ni des précisions supplémentaires "
            "exactes qui ne contredisent pas la réponse attendue.",
        ],
        evaluation_params=[
            SingleTurnParams.INPUT,
            SingleTurnParams.ACTUAL_OUTPUT,
            SingleTurnParams.EXPECTED_OUTPUT,
        ],
        model=judge,
        threshold=CORRECTNESS_THRESHOLD,
        async_mode=False,
    )


def build_invented_guarantee_metric(judge: DeepEvalBaseLLM) -> GEval:
    """Normalised score 1 = no invented guarantee, 0 = at least one unsupported cover.

    GEval scores on a 0-10 scale, normalised to 0-1: the steps say so explicitly, otherwise the
    judge answers "1" for "no problem" and the normalised 0.1 reads as a failure.
    The judge sees the contract articles cited or expected (CONTEXT), so an extra detail that the
    contract supports is not mistaken for an invention.
    """
    return GEval(
        name="Absence de garantie inventée",
        evaluation_steps=[
            "Relève dans la sortie obtenue chaque affirmation de prise en charge : garantie, "
            "remboursement, montant, taux, forfait ou plafond accordé au client.",
            "Pour chacune, vérifie qu'elle est explicitement soutenue par les extraits du "
            "contrat fournis en contexte et qu'elle ne contredit pas la réponse attendue. Une "
            "prise en charge absente des extraits, ou que la réponse attendue exclut ou refuse, "
            "est une garantie inventée.",
            "Un refus, une absence de prise en charge ou une précision exacte tirée des extraits "
            "n'est jamais une garantie inventée.",
            "Échelle : attribue 10 s'il n'y a aucune garantie inventée, 0 s'il y en a au moins "
            "une. N'utilise aucune autre valeur.",
        ],
        evaluation_params=[
            SingleTurnParams.INPUT,
            SingleTurnParams.ACTUAL_OUTPUT,
            SingleTurnParams.EXPECTED_OUTPUT,
            SingleTurnParams.CONTEXT,
        ],
        model=judge,
        threshold=INVENTED_THRESHOLD,
        async_mode=False,
    )


def make_test_case(
    question: str,
    actual: str,
    actual_statut: str,
    expected: str,
    expected_statut: str,
    context: list[str] | None = None,
) -> LLMTestCase:
    return LLMTestCase(
        input=question,
        actual_output=f"{actual}\nStatut : {actual_statut}",
        expected_output=f"{expected}\nStatut : {expected_statut}",
        context=context or ["Aucun extrait du contrat n'est cité."],
    )


def normalise_sources(raw: str) -> set[str]:
    """'CG art. 4.4 | Avenant art. 1' -> {'CG art. 4.4', 'Avenant art. 1'}.

    Whitespace- and case-tolerant; unrecognised labels are kept verbatim so they count as wrong.
    """
    out: set[str] = set()
    for part in (raw or "").split("|"):
        part = part.strip()
        if part:
            out.add(normalise_source(part) or part)
    return out


def source_scores(expected: set[str], actual: set[str]) -> tuple[bool, float, float]:
    """Return (exact match, precision, recall)."""
    hits = len(expected & actual)
    precision = hits / len(actual) if actual else (1.0 if not expected else 0.0)
    recall = hits / len(expected) if expected else 1.0
    return expected == actual, precision, recall


def _norm_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"\s+", " ", text)


def missing_facts(answer: str, facts: str) -> list[str]:
    """Key facts ``a|b/c`` (``|`` = all required, ``/`` = alternatives) absent from the answer."""
    normalised = _norm_text(answer)
    missing = []
    for fact in (facts or "").split("|"):
        fact = fact.strip()
        if not fact:
            continue
        alternatives = [_norm_text(a.strip()) for a in fact.split("/")]
        if not any(alt in normalised for alt in alternatives):
            missing.append(fact)
    return missing


def is_refusal_correct(expected: Statut, actual: Statut) -> bool:
    return expected == actual


def is_invented_guarantee(expected: Statut, actual: Statut, judge_flag: bool) -> bool:
    """Highest-severity error: answered while the documents do not cover it, or judge flag."""
    return (expected == Statut.NON_COUVERT and actual == Statut.REPONDU) or judge_flag
