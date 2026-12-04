"""Embed chunks through OpenRouter and upsert them into Qdrant.

Indexing is idempotent: point IDs are derived deterministically from ``source_label`` + version,
so re-running ingestion overwrites instead of duplicating.
The embedded text is prefixed with its context: ``[CG art. 4.4 — Hospitalisation] ...``.
"""

from atlas_assistant.schemas import Chunk


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed texts with ``EMBEDDING_MODEL`` via the OpenRouter OpenAI-compatible endpoint."""
    raise NotImplementedError


def collection_exists() -> bool:
    raise NotImplementedError


def index_chunks(chunks: list[Chunk], recreate: bool = False) -> int:
    """(Re)create the collection if needed and upsert chunks. Return the number of points."""
    raise NotImplementedError


def ensure_indexed(recreate: bool = False) -> int:
    """Parse the corpus and index it unless the collection already holds it."""
    raise NotImplementedError
