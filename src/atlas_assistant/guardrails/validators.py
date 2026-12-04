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
- Source repair: when ungrounded amounts all appear in excerpts that were sent to the model (so
  in force at the date of care) but not cited, and ONE excerpt choice explains them without
  ambiguity, that citation is added (flag ``source_ajoutee``) instead of refusing: the figure is
  contractual, only its citation was missing. Any ambiguity (several excerpts hold the same
  figure) still fails closed.
- A quoted contract term that contains a figure (« 100 % santé ») is a name, not a rate: when
  the excerpts quote it, it is removed from the answer before the amount check.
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
# A name such as « 100 % santé »: a rate followed by words, nothing else, inside quotes.
QUOTED_TERM_RE = re.compile(r"«\s*(\d+\s*%\s+[^\d»€]{1,20}?)\s*»")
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


def priced_in(text: str) -> set[tuple[float, str]]:
    """(value, unit) pairs for amounts in € and rates in %, unit kept to tell 100 € from 100 %."""
    found: set[tuple[float, str]] = set()
    for raw, unit in QUANTITY_RE.findall(text):
        if unit == "%":
            found.add((_to_float(raw), "%"))
        elif unit == "€" or unit.lower().startswith("euro"):
            found.add((_to_float(raw), "€"))
    return found


def without_quoted_terms(text: str, context: list[Chunk]) -> str:
    """Remove the contract's quoted terms that contain a figure (« 100 % santé ») from text."""
    terms = {t for c in context for t in QUOTED_TERM_RE.findall(c.text)}
    for term in sorted(terms, key=len, reverse=True):
        text = re.sub(rf"«?\s*{re.escape(term)}\s*»?", " ", text, flags=re.IGNORECASE)
    return text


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


def repair_sources(
    missing: set[tuple[float, str]], answer: Answer, context: list[Chunk]
) -> list[str] | None:
    """Uncited excerpts that hold every missing amount, picked greedily (most amounts first).
    None when an amount is in no excerpt or when two excerpts tie (ambiguous: fail closed)."""
    cited = set(answer.sources)
    candidates = {
        c.source_label: priced_in(without_quoted_terms(c.text, context))
        for c in context
        if c.source_label not in cited
    }
    remaining = set(missing)
    added: list[str] = []
    while remaining:
        cover = {label: len(remaining & q) for label, q in candidates.items() if label not in added}
        best = max(cover.values(), default=0)
        winners = [label for label, n in cover.items() if n == best]
        if best == 0 or len(winners) != 1:
            return None
        added.append(winners[0])
        remaining -= candidates[winners[0]]
    return added


def check_amounts(
    answer: Answer,
    context: list[Chunk],
    question: str,
    raisonnement: str | None = None,
    allow_repair: bool = True,
) -> tuple[Answer, list[str]]:
    if answer.statut != Statut.REPONDU:
        return answer, []
    cited = [c for c in context if c.source_label in set(answer.sources)]
    pool = numbers_in(question)
    for chunk in cited:
        pool |= numbers_in(without_quoted_terms(chunk.text, context))

    # Calculations may be written in the answer or in the model's reasoning trace: each one is
    # re-computed here and only counts if correct and built on grounded operands.
    allowed = pool | stated_results(f"{raisonnement or ''}\n{answer.reponse}", pool)

    flags: list[str] = []
    missing: set[tuple[float, str]] = set()
    for raw_number, unit in QUANTITY_RE.findall(without_quoted_terms(answer.reponse, context)):
        if _in(_to_float(raw_number), allowed):
            continue
        flags.append(f"chiffre_non_justifie:{raw_number} {unit}")
        missing |= priced_in(f"{raw_number} {unit}")

    if missing and allow_repair:
        added = repair_sources(missing, answer, context)
        if added:
            repaired = answer.model_copy(update={"sources": [*answer.sources, *added]})
            repaired, recheck = check_amounts(
                repaired, context, question, raisonnement, allow_repair=False
            )
            return repaired, [f"source_ajoutee:{label}" for label in added] + recheck

    if missing:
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
