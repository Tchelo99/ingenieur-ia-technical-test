"""Domain models and the output contract required by the brief.

The status strings and the source label format are part of the deliverable contract:
always use the constants defined here, never retype them.
"""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field


class Statut(StrEnum):
    REPONDU = "RÉPONDU"
    NON_COUVERT = "NON COUVERT PAR LES DOCUMENTS"


class DocType(StrEnum):
    CG = "CG"
    AVENANT = "Avenant"


SOURCE_SEPARATOR = " | "


def make_source_label(doc: DocType, article: str) -> str:
    """Return a citation in the brief's format, e.g. ``CG art. 4.4`` or ``Avenant art. 1``."""
    return f"{doc.value} art. {article}"


class Chunk(BaseModel):
    """One indexed unit: a sub-article (``4.4``) or a whole article (``3``)."""

    doc: DocType
    article: str
    title: str
    text: str
    version: str
    effective_from: date
    effective_to: date | None = None
    amends: list[str] = Field(default_factory=list)
    amended_by: list[str] = Field(default_factory=list)
    transversal: bool = Field(
        default=False,
        description="Cross-cutting rule (waiting periods, exclusions) added to every context.",
    )

    @property
    def source_label(self) -> str:
        return make_source_label(self.doc, self.article)


class RetrievedChunk(BaseModel):
    chunk: Chunk
    score: float


class Answer(BaseModel):
    """The three fields the brief requires for every answer."""

    reponse: str
    sources: list[str] = Field(default_factory=list)
    statut: Statut


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    history: list[str] = Field(
        default_factory=list,
        description="Previous user questions of the conversation, oldest first.",
    )


class AskResponse(Answer):
    """Answer plus the traces shown in the UI and used by the evaluation bench."""

    question_reformulee: str | None = None
    date_soins: date | None = None
    dates_detectees: list[date] = Field(default_factory=list)
    regime: str = Field(
        description="Text in force that was applied, e.g. 'CG v2026-01 + Avenant 1'."
    )
    raisonnement: str | None = None
    retrieved: list[str] = Field(default_factory=list, description="Source labels retrieved.")
    guardrail_flags: list[str] = Field(default_factory=list)
