"""Evaluation metrics: DeepEval GEval (LLM-as-judge) + deterministic checks.

Judge model: DeepSeek, wrapped as a DeepEval custom model.
Known bias: judge (deepseek-v4-pro) and generator (deepseek-flash) share a model family (residual
self-preference). Mitigated by a stronger judge,
strict criteria, deterministic metrics alongside, and manual review of every judge verdict.
"""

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
    "correctness_score",
    "correctness_pass",
    "correctness_reason",
    "sources_exact",
    "sources_precision",
    "sources_recall",
    "refusal_correct",
    "invented_guarantee",
    "retrieval_hit",
]

SUMMARY_COLUMNS = ["metric", "value", "n"]

CORRECTNESS_THRESHOLD = 0.7


def build_judge_model():
    """Return a DeepEval model backed by DeepSeek (JUDGE_MODEL).

    Check the current DeepEval API first: native DeepSeek support, else a DeepEvalBaseLLM subclass.
    """
    raise NotImplementedError


def build_correctness_metric(judge):
    """GEval comparing the actual answer with the expected one.

    Criteria: same facts, amounts, conditions and conclusion; any asserted cover absent from the
    expected answer is a failure, whatever the rest.
    """
    raise NotImplementedError


def normalise_sources(raw: str) -> set[str]:
    """'CG art. 4.4 | Avenant art. 1' -> {'CG art. 4.4', 'Avenant art. 1'}.

    Whitespace- and case-tolerant.
    """
    raise NotImplementedError


def source_scores(expected: set[str], actual: set[str]) -> tuple[bool, float, float]:
    """Return (exact match, precision, recall)."""
    raise NotImplementedError


def is_refusal_correct(expected: Statut, actual: Statut) -> bool:
    return expected == actual


def is_invented_guarantee(expected: Statut, actual: Statut, judge_flag: bool) -> bool:
    """Highest-severity error: answered while the documents do not cover it, or judge flag."""
    return (expected == Statut.NON_COUVERT and actual == Statut.REPONDU) or judge_flag
