"""Vector search in Qdrant + amendment expansion + cross-cutting rules.

1. Top-k cosine search on the question.
2. Amendment expansion: a retrieved CG chunk with ``amended_by`` pulls in its Avenant chunk, and a
   retrieved Avenant chunk pulls in the CG chunk it amends. Without this, a question about the
   private room could get the 40 € rule without the 55 € amendment, or the reverse.
3. Cross-cutting rules (waiting periods, exclusions: ``transversal`` payload) are always added:
   they condition every guarantee, but a question rarely uses their words.
Date filtering happens afterwards in ``temporal.versioning``, never here.
"""

from qdrant_client.http import models as qm

from atlas_assistant.config import get_settings
from atlas_assistant.ingestion.indexer import embed_texts, get_qdrant
from atlas_assistant.schemas import Chunk, RetrievedChunk

ADDED_SCORE = 0.0  # chunks added by rule, not by similarity


def _to_chunk(payload: dict) -> Chunk:
    return Chunk.model_validate({k: v for k, v in payload.items() if k != "source_label"})


def _scroll(flt: qm.Filter, limit: int = 100) -> list[Chunk]:
    points, _ = get_qdrant().scroll(
        get_settings().qdrant_collection, scroll_filter=flt, limit=limit, with_payload=True
    )
    return [_to_chunk(p.payload) for p in points]


def search(query: str, top_k: int | None = None) -> list[RetrievedChunk]:
    """Embed the query and return the top-k chunks by cosine similarity."""
    s = get_settings()
    vector = embed_texts([query])[0]
    response = get_qdrant().query_points(
        s.qdrant_collection, query=vector, limit=top_k or s.top_k, with_payload=True
    )
    return [RetrievedChunk(chunk=_to_chunk(p.payload), score=p.score) for p in response.points]


def _add_missing(retrieved: list[RetrievedChunk], chunks: list[Chunk]) -> list[RetrievedChunk]:
    present = {r.chunk.source_label for r in retrieved}
    extra = [
        RetrievedChunk(chunk=c, score=ADDED_SCORE) for c in chunks if c.source_label not in present
    ]
    return retrieved + extra


def expand_amendments(retrieved: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """Add the chunks linked by ``amends`` / ``amended_by`` that are missing."""
    present = {r.chunk.source_label for r in retrieved}
    linked = {label for r in retrieved for label in r.chunk.amends + r.chunk.amended_by}
    missing = sorted(linked - present)
    if not missing:
        return retrieved
    flt = qm.Filter(must=[qm.FieldCondition(key="source_label", match=qm.MatchAny(any=missing))])
    return _add_missing(retrieved, _scroll(flt))


def add_transversal(retrieved: list[RetrievedChunk]) -> list[RetrievedChunk]:
    flt = qm.Filter(must=[qm.FieldCondition(key="transversal", match=qm.MatchValue(value=True))])
    return _add_missing(retrieved, _scroll(flt))


def retrieve(query: str, top_k: int | None = None) -> list[RetrievedChunk]:
    """Search, then expand amendments, then add cross-cutting rules."""
    return add_transversal(expand_amendments(search(query, top_k)))
