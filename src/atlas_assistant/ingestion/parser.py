"""Markdown contract documents -> article / sub-article chunks with versioning metadata.

Rules (see CLAUDE.md §5):
- split on ``### Article N — Titre`` headings;
- split further on numbered sub-articles (``4.4``) when they exist, otherwise keep the whole
  article (bullet lists included) as one chunk;
- CG chunks: version ``2026-01``, effective from 2026-01-01;
- Avenant chunks: version ``Avenant 1``, effective from 2026-07-01, ``amends`` filled from the
  article text (``l'article 4.4`` -> ``CG art. 4.4``);
- CG chunks get ``amended_by`` back-links.
"""

from pathlib import Path

from atlas_assistant.schemas import Chunk


def parse_document(path: Path) -> list[Chunk]:
    """Parse one markdown contract document into chunks."""
    raise NotImplementedError


def link_amendments(chunks: list[Chunk]) -> list[Chunk]:
    """Fill ``amended_by`` on CG chunks from the ``amends`` field of Avenant chunks."""
    raise NotImplementedError


def parse_corpus(corpus_dir: Path) -> list[Chunk]:
    """Parse every document of the corpus and link amendments."""
    raise NotImplementedError
