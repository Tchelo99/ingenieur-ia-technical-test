"""Deterministic post-generation checks. The anti "invented guarantee" layer.

- Status strings are normalised; anything unrecognised fails closed to a refusal.
- Cited sources are normalised to ``CG art. X.Y`` / ``Avenant art. N``; sources that are not
  among the excerpts sent to the model are dropped. RÉPONDU with no source left -> refusal.
- Every amount (€) and rate (%) in a RÉPONDU answer must either appear in a cited excerpt or in
  the question, or be the result of a calculation written in the answer (``2 × 200 € = 400 €``)
  that is arithmetically correct and whose operands are grounded (small integer counts such as "2
  enfants" are accepted as operands). Otherwise the answer is downgraded to a refusal. Implicit
  derivations are deliberately NOT accepted: even one free operation lets invented amounts through
  (80 € = 40 € + 40 €), so the prompt requires every calculation to be written out.
- Ungrounded durations (jours, mois, ans) and wrong stated calculations are flagged only.
Each check appends a flag to ``guardrail_flags`` so the bench and the UI can show it.
"""

import re
import unicodedata

from atlas_assistant.schemas import Answer, Chunk, DocType, Statut, make_source_label

NUMBER = r"\d{1,3}(?:[   ]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?"
NUMBER_RE = re.compile(NUMBER)
QUANTITY_RE = re.compile(rf"({NUMBER})\s*(€|euros?\b|%|jours?\b|mois\b|ans?\b)", re.IGNORECASE)
_UNIT = r"(?:\s*(?:€|%|jours?|séances?|mois|ans?))?"
EQUATION_RE = re.compile(
    rf"((?:(?:{NUMBER}){_UNIT}\s*[×x*+\-−]\s*)+(?:{NUMBER}){_UNIT})\s*=\s*({NUMBER})",
    re.IGNORECASE,
)
OPERATOR_RE = re.compile(r"[×x*+\-−]")
OPERATOR_MAP = {"×": "*", "x": "*", "X": "*", "*": "*", "+": "+", "-": "-", "−": "-"}
SOURCE_RE = re.compile(r"\b(CG|avenant)\b[\s,]*(?:art(?:icle)?\.?)?\s*(\d+(?:\.\d+)?)", re.I)
SMALL_INTS = {float(i) for i in range(1, 32)}
TOLERANCE = 0.01

REFUSAL_UNGROUNDED = (
    "Je ne peux pas confirmer de réponse fiable à partir des documents contractuels : un montant "
    "ou un taux de la réponse générée ne figure pas dans les articles cités. "
    "Merci de vérifier directement dans les articles mentionnés."
)
REFUSAL_NO_SOURCE = (
    "Je ne trouve pas d'article des documents contractuels qui permette de répondre à cette "
    "question."
)


def _to_float(raw: str) -> float:
    cleaned = re.sub(r"[   ]", "", raw).replace(",", ".")
    return float(cleaned)


def _strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn"
    )


def normalise_statut(raw: str) -> Statut | None:
    value = _strip_accents(str(raw)).upper().strip()
    if "NON COUVERT" in value:
        return Statut.NON_COUVERT
    if value in {"REPONDU", "REPONDUE"}:
        return Statut.REPONDU
    return None


def normalise_source(raw: str) -> str | None:
    """'CG article 4.4', 'cg art.4.4' -> 'CG art. 4.4'. None if unrecognised."""
    match = SOURCE_RE.search(str(raw))
    if not match:
        return None
    doc = DocType.CG if match.group(1).upper() == "CG" else DocType.AVENANT
    return make_source_label(doc, match.group(2))


def amounts_in(text: str) -> set[float]:
    """Numbers followed by € or % only (dates and article numbers excluded)."""
    return {
        _to_float(n)
        for n, unit in QUANTITY_RE.findall(text)
        if unit in {"€", "%"} or unit.lower().startswith("euro")
    }


def numbers_in(text: str) -> set[float]:
    return {_to_float(m) for m in NUMBER_RE.findall(text)}


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= TOLERANCE * max(1.0, abs(b))


def _in(value: float, pool: set[float]) -> bool:
    return any(_close(value, v) for v in pool)


def stated_results(text: str, grounded: set[float]) -> set[float]:
    """Results of calculations written in the answer (``6 × 50 € = 300 €``) that are correct and
    whose operands are grounded (or small integer counts). Results chain left to right."""
    known = set(grounded)
    results: set[float] = set()
    for expression, result in EQUATION_RE.findall(text):
        operands = [_to_float(n) for n in NUMBER_RE.findall(expression)]
        operators = OPERATOR_RE.findall(re.sub(NUMBER, " ", expression))
        if len(operators) != len(operands) - 1:
            continue
        value = operands[0]
        for op, operand in zip(operators, operands[1:], strict=True):
            value = {"+": value + operand, "-": value - operand, "*": value * operand}[
                OPERATOR_MAP[op]
            ]
        target = _to_float(result)
        operands_ok = all(_in(o, known) or o in SMALL_INTS for o in operands)
        if operands_ok and _close(value, target):
            results.add(target)
            known.add(target)
    return results


def check_statut(raw_statut: str) -> tuple[Statut, list[str]]:
    statut = normalise_statut(raw_statut)
    if statut is None:
        return Statut.NON_COUVERT, [f"statut_invalide:{raw_statut!r}"]
    return statut, []


def _drop_irrelevant_amendments(
    kept: list[str], reponse: str, context: list[Chunk]
) -> tuple[list[str], list[str]]:
    """An amendment citation is kept only if the answer also cites the article it amends, or
    uses one of the figures the amendment introduces (e.g. 55 € replacing 40 €)."""
    by_label = {c.source_label: c for c in context}
    answer_amounts = amounts_in(reponse)
    result: list[str] = []
    dropped: list[str] = []
    for label in kept:
        chunk = by_label[label]
        if not chunk.amends:
            result.append(label)
            continue
        targets_cited = any(t in kept for t in chunk.amends)
        old_amounts: set[float] = set()
        for target in chunk.amends:
            if target in by_label:
                old_amounts |= amounts_in(by_label[target].text)
        new_amounts = amounts_in(chunk.text) - old_amounts
        if targets_cited or answer_amounts & new_amounts:
            result.append(label)
        else:
            dropped.append(label)
    return result, dropped


def check_sources(answer: Answer, context: list[Chunk]) -> tuple[Answer, list[str]]:
    valid = {c.source_label for c in context}
    flags: list[str] = []
    kept: list[str] = []
    for raw in answer.sources:
        label = normalise_source(raw)
        if label is None or label not in valid:
            flags.append(f"source_rejetee:{raw}")
        elif label not in kept:
            kept.append(label)
    kept, dropped = _drop_irrelevant_amendments(kept, answer.reponse, context)
    flags += [f"avenant_non_pertinent:{label}" for label in dropped]
    answer = answer.model_copy(update={"sources": kept})
    if answer.statut == Statut.REPONDU and not kept:
        flags.append("repondu_sans_source")
        answer = Answer(reponse=REFUSAL_NO_SOURCE, sources=[], statut=Statut.NON_COUVERT)
    return answer, flags


def check_amounts(
    answer: Answer, context: list[Chunk], question: str, raisonnement: str | None = None
) -> tuple[Answer, list[str]]:
    if answer.statut != Statut.REPONDU:
        return answer, []
    cited = [c for c in context if c.source_label in set(answer.sources)]
    pool = numbers_in(question)
    for chunk in cited:
        pool |= numbers_in(chunk.text)

    # Calculations may be written in the answer or in the model's reasoning trace: each one is
    # re-computed here and only counts if correct and built on grounded operands.
    allowed = pool | stated_results(f"{raisonnement or ''}\n{answer.reponse}", pool)

    flags: list[str] = []
    downgrade = False
    for raw_number, unit in QUANTITY_RE.findall(answer.reponse):
        if _in(_to_float(raw_number), allowed):
            continue
        flags.append(f"chiffre_non_justifie:{raw_number} {unit}")
        if unit in {"€", "%"} or unit.lower().startswith("euro"):
            downgrade = True

    if downgrade:
        flags.append("reponse_retrogradee")
        answer = Answer(
            reponse=REFUSAL_UNGROUNDED, sources=answer.sources, statut=Statut.NON_COUVERT
        )
    return answer, flags


def validate(
    answer: Answer, context: list[Chunk], question: str, raisonnement: str | None = None
) -> tuple[Answer, list[str]]:
    """Run every check in order; return the (possibly downgraded) answer and the flags."""
    flags: list[str] = []
    if not answer.reponse.strip():
        return (
            Answer(reponse=REFUSAL_NO_SOURCE, sources=[], statut=Statut.NON_COUVERT),
            ["reponse_vide"],
        )
    answer, f = check_sources(answer, context)
    flags += f
    answer, f = check_amounts(answer, context, question, raisonnement)
    flags += f
    return answer, flags
