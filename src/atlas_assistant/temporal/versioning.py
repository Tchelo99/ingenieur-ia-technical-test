"""Date of care extraction and resolution of the text in force. Deterministic, no LLM.

- ``en septembre 2026``, ``le 12/03/2026``, ``mars 2026`` -> date of care.
- ``entre septembre et novembre 2026`` -> both months, the year is carried back.
- ``en 2026`` (year only) -> the whole year: 1 January and 31 December.
- ``il y a 2 mois``, ``depuis 18 mois`` -> seniority, NOT a date of care (no date extracted).
- ``facturé 2000 €`` -> an amount, not a year.

Resolution against the retrieved chunks:
- every care date before the first CG version -> no provided text applies (deterministic refusal);
- every care date on/after an amendment's effective date -> amendment kept;
- every care date before it -> amendment dropped;
- no date, or dates on both sides -> both regimes kept, the answer must state both.
"""

import re
from dataclasses import dataclass, field
from datetime import date

from atlas_assistant.ingestion.parser import MONTHS_FR
from atlas_assistant.schemas import DocType, RetrievedChunk

_MONTHS = "|".join(sorted(MONTHS_FR, key=len, reverse=True))
ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
NUMERIC_RE = re.compile(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b")
MONTH_RE = re.compile(rf"\b(?:(\d{{1,2}})(?:er)?\s+)?({_MONTHS})\b(?:\s+(\d{{4}}))?", re.IGNORECASE)
YEAR_RE = re.compile(r"\b(20[1-3]\d)\b(?!\s*(?:€|eur|euros?|%))", re.IGNORECASE)
YEAR_LOOKAHEAD_CHARS = 40

# Seniority cues: waiting periods (carence) only matter when the question gives the CONTRACT's age
# or start, or asks about waiting periods. A bare "il y a 13 mois" can date something else (the last
# pair of glasses in Q9), so durations count only next to a membership word.
_DURATION = r"(?:\d+|un|une|deux|trois|six|douze)\s*(?:jours?|semaines?|mois|ans?)"
_MEMBERSHIP = r"(?:contrat|adhésion|adhéré|adhérente?|inscrite?|souscrit|affiliée?|assurée?|membre)"
SENIORITY_RE = re.compile(
    rf"\b{_MEMBERSHIP}\b[^.?!]{{0,40}}?\b(?:depuis|il y a)\s+{_DURATION}\b"
    r"|\bpris effet\b|\bprise d'effet\b|\bdate d'adhésion\b|\bsignature du bulletin\b"
    r"|\bvien[st] d'adhérer\b|\bnouvel(?:le)? adhérente?\b|\brécemment adhéré\b"
    r"|\bcarences?\b|\bdélai d'attente\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ResolvedContext:
    chunks: list[RetrievedChunk]
    regime: str
    instruction: str
    care_dates: list[date] = field(default_factory=list)
    both_regimes: bool = False
    out_of_range: bool = False


def find_seniority_cue(question: str) -> str | None:
    """The phrase that gives the contract's age or start, or asks about waiting periods."""
    match = SENIORITY_RE.search(question)
    return match.group(0) if match else None


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def extract_care_dates(question: str) -> list[date]:
    """All dates of care stated in the question, sorted. Month-only dates -> first of month."""
    text = question.lower()
    found: set[date] = set()
    consumed: list[tuple[int, int]] = []

    for m in ISO_RE.finditer(text):
        if d := _safe_date(int(m[1]), int(m[2]), int(m[3])):
            found.add(d)
            consumed.append(m.span())

    for m in NUMERIC_RE.finditer(text):
        if d := _safe_date(int(m[3]), int(m[2]), int(m[1])):
            found.add(d)
            consumed.append(m.span())

    for m in MONTH_RE.finditer(text):
        day, month_name, year = m.group(1), m.group(2), m.group(3)
        if year:
            consumed.append(m.span())
        else:
            nxt = YEAR_RE.search(text, m.end(), m.end() + YEAR_LOOKAHEAD_CHARS)
            if not nxt:
                continue  # month without a year: too ambiguous to pick a regime
            year = nxt.group(1)
            consumed.append(nxt.span())
        if d := _safe_date(int(year), MONTHS_FR[month_name], int(day) if day else 1):
            found.add(d)

    for m in YEAR_RE.finditer(text):
        if any(start <= m.start() < end for start, end in consumed):
            continue
        year = int(m.group(1))
        found.update({date(year, 1, 1), date(year, 12, 31)})

    return sorted(found)


def _fr(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def resolve(retrieved: list[RetrievedChunk], care_dates: list[date]) -> ResolvedContext:
    """Filter retrieved chunks to the text in force at the dates of care."""
    base = [r for r in retrieved if r.chunk.doc == DocType.CG]
    amending = [r for r in retrieved if r.chunk.doc != DocType.CG and r.chunk.amends]
    other_avenant = [r for r in retrieved if r.chunk.doc != DocType.CG and not r.chunk.amends]
    base_version = base[0].chunk.version if base else "CG"
    base_start = min((r.chunk.effective_from for r in base), default=None)

    if care_dates and base_start and max(care_dates) < base_start:
        return ResolvedContext(
            chunks=[],
            regime=f"Aucun texte fourni pour des soins avant le {_fr(base_start)}",
            instruction="",
            care_dates=care_dates,
            out_of_range=True,
        )

    if not amending:
        return ResolvedContext(
            chunks=base,
            regime=base_version,
            instruction=f"Texte applicable : {base_version}.",
            care_dates=care_dates,
        )

    avenant_version = amending[0].chunk.version
    start = min(r.chunk.effective_from for r in amending)
    modified = sorted({label for r in amending for label in r.chunk.amends})
    modified_txt = ", ".join(modified)

    if care_dates and min(care_dates) >= start:
        return ResolvedContext(
            chunks=base + amending + other_avenant,
            regime=f"{base_version} modifiées par l'{avenant_version.lower()} "
            f"(soins à compter du {_fr(start)})",
            instruction=(
                f"Les soins datent du {_fr(min(care_dates))} ou après : "
                f"l'{avenant_version.lower()} s'applique. Ses dispositions remplacent "
                f"celles des CG qu'il modifie ({modified_txt}) ; "
                "le reste des CG s'applique sans changement. "
                "Quand tu utilises une disposition modifiée, dis dans la réponse que "
                "l'avenant s'applique à cette date, et cite l'article des CG et "
                "l'article de l'avenant. Si ta réponse n'utilise aucune disposition modifiée, "
                "ne mentionne pas l'avenant et ne le cite pas."
            ),
            care_dates=care_dates,
        )

    if care_dates and max(care_dates) < start:
        return ResolvedContext(
            chunks=base,
            regime=f"{base_version} ({avenant_version.lower()} non applicable : "
            f"soins avant le {_fr(start)})",
            instruction=(
                f"Les soins datent d'avant le {_fr(start)} : seules les {base_version} "
                f"s'appliquent, sans l'{avenant_version.lower()}. N'utilise pas les montants "
                f"de l'avenant. Si ta réponse utilise une disposition que l'avenant modifie "
                f"({modified_txt}), précise dans la réponse que c'est le texte des CG qui "
                f"s'applique, les soins étant antérieurs au {_fr(start)}."
            ),
            care_dates=care_dates,
        )

    reason = (
        "La date des soins couvre les deux périodes"
        if care_dates
        else "La date des soins n'est pas précisée"
    )
    return ResolvedContext(
        chunks=base + amending + other_avenant,
        regime=f"Deux régimes : {base_version} avant le {_fr(start)}, "
        f"{avenant_version.lower()} à compter de cette date",
        instruction=(
            f"{reason}. L'{avenant_version.lower()} modifie uniquement {modified_txt} pour les "
            f"soins à compter du {_fr(start)}. Si ta réponse utilise l'une de ces dispositions, "
            f"donne la réponse pour les soins avant le {_fr(start)} (CG) ET pour les soins à "
            "compter de cette date (avenant), en précisant chaque période, et cite les "
            "articles des deux textes. Si elle n'en utilise aucune, réponds normalement, sans "
            "distinguer de périodes, sans mentionner ni citer l'avenant."
        ),
        care_dates=care_dates,
        both_regimes=True,
    )
