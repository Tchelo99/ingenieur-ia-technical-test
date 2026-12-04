"""Date of care extraction and resolution of the text in force. Deterministic, no LLM.

- ``en septembre 2026``, ``le 12/03/2026``, ``mars 2026`` -> date of care.
- ``il y a 2 mois``, ``depuis 18 mois``, ``inscrit depuis`` -> seniority, NOT a date of care.
- Date known: keep only chunks in force at that date.
- No date and an amended article retrieved: keep both regimes, the answer must state both.
"""

from dataclasses import dataclass
from datetime import date

from atlas_assistant.schemas import RetrievedChunk


@dataclass(frozen=True)
class ResolvedContext:
    chunks: list[RetrievedChunk]
    regime: str
    care_date: date | None
    both_regimes: bool


def extract_care_date(question: str) -> date | None:
    """Return the date of care stated in the question, or None.

    Month-only dates resolve to the first day of the month.
    """
    raise NotImplementedError


def resolve(retrieved: list[RetrievedChunk], care_date: date | None) -> ResolvedContext:
    """Filter retrieved chunks to the text in force at ``care_date``."""
    raise NotImplementedError
