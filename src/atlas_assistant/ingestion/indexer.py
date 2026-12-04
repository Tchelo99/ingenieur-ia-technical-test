"""Embed chunks through OpenRouter and upsert them into Qdrant.

Indexing is idempotent: point IDs are derived deterministically from version + ``source_label``,
so re-running ingestion overwrites instead of duplicating.
The embedded text is prefixed with its context: ``[CG art. 4.4 — Hospitalisation] ...``.
"""

import logging
import uuid
from functools import lru_cache

from openai import OpenAI
from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from atlas_assistant.config import get_settings
from atlas_assistant.ingestion.parser import embedding_text, parse_corpus
from atlas_assistant.schemas import Chunk

logger = logging.getLogger(__name__)
EMBED_BATCH = 64


@lru_cache
def get_qdrant() -> QdrantClient:
    return QdrantClient(url=get_settings().qdrant_url, timeout=30)


@lru_cache
def _embedding_client() -> OpenAI:
    s = get_settings()
    if not s.openrouter_api_key.get_secret_value():
        raise RuntimeError("OPENROUTER_API_KEY is not set")
    return OpenAI(
        api_key=s.openrouter_api_key.get_secret_value(),
        base_url=s.openrouter_base_url,
        timeout=60,
        max_retries=3,
    )


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed texts with ``EMBEDDING_MODEL`` via the OpenRouter OpenAI-compatible endpoint."""
    s = get_settings()
    vectors: list[list[float]] = []
    for i in range(0, len(texts), EMBED_BATCH):
        batch = texts[i : i + EMBED_BATCH]
        response = _embedding_client().embeddings.create(model=s.embedding_model, input=batch)
        vectors.extend(item.embedding for item in sorted(response.data, key=lambda d: d.index))
    if any(len(v) != s.embedding_dim for v in vectors):
        raise ValueError(f"Unexpected embedding size, expected {s.embedding_dim}")
    return vectors


def point_id(chunk: Chunk) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"atlas:{chunk.version}:{chunk.source_label}"))


def chunk_payload(chunk: Chunk) -> dict:
    return {**chunk.model_dump(mode="json"), "source_label": chunk.source_label}


def collection_exists() -> bool:
    return get_qdrant().collection_exists(get_settings().qdrant_collection)


def _create_collection() -> None:
    s = get_settings()
    client = get_qdrant()
    client.create_collection(
        collection_name=s.qdrant_collection,
        vectors_config=qm.VectorParams(size=s.embedding_dim, distance=qm.Distance.COSINE),
    )
    for field_name, schema in (
        ("source_label", qm.PayloadSchemaType.KEYWORD),
        ("doc", qm.PayloadSchemaType.KEYWORD),
        ("transversal", qm.PayloadSchemaType.BOOL),
    ):
        client.create_payload_index(s.qdrant_collection, field_name, field_schema=schema)


def index_chunks(chunks: list[Chunk], recreate: bool = False) -> int:
    """(Re)create the collection if needed and upsert chunks. Return the number of points."""
    s = get_settings()
    client = get_qdrant()
    if recreate and collection_exists():
        client.delete_collection(s.qdrant_collection)
    if not collection_exists():
        _create_collection()

    vectors = embed_texts([embedding_text(c) for c in chunks])
    client.upsert(
        collection_name=s.qdrant_collection,
        points=[
            qm.PointStruct(id=point_id(c), vector=v, payload=chunk_payload(c))
            for c, v in zip(chunks, vectors, strict=True)
        ],
        wait=True,
    )
    return client.count(s.qdrant_collection, exact=True).count


def ensure_indexed(recreate: bool = False) -> int:
    """Parse the corpus and index it unless the collection already holds it."""
    s = get_settings()
    chunks = parse_corpus(s.corpus_dir)
    if not recreate and collection_exists():
        count = get_qdrant().count(s.qdrant_collection, exact=True).count
        if count == len(chunks):
            logger.info("Collection already indexed (%s points)", count)
            return count
    count = index_chunks(chunks, recreate=recreate)
    logger.info("Indexed %s chunks", count)
    return count
