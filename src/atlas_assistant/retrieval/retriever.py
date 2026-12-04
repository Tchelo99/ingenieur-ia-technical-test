"""Vector search in Qdrant + amendment expansion.

Expansion rule: a retrieved CG chunk with ``amended_by`` pulls in its Avenant chunk, and a
retrieved Avenant chunk pulls in the CG chunk it amends. Date filtering happens afterwards in
``temporal.versioning``, never here.
"""

from atlas_assistant.schemas import RetrievedChunk


def search(query: str, top_k: int | None = None) -> list[RetrievedChunk]:
    """Embed the query and return the top-k chunks by cosine similarity."""
    raise NotImplementedError


def expand_amendments(retrieved: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """Add the chunks linked by ``amends`` / ``amended_by`` that are missing."""
    raise NotImplementedError


def retrieve(query: str, top_k: int | None = None) -> list[RetrievedChunk]:
    """Search, then expand amendments."""
    raise NotImplementedError
