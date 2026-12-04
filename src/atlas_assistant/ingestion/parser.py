"""Markdown contract documents -> article / sub-article chunks with versioning metadata.

Rules (see CLAUDE.md §5):
- split on ``### Article N — Titre`` headings;
- split further on numbered sub-articles (``4.4``) when they exist, otherwise keep the whole
  article (bullet lists included) as one chunk;
- document type, version and effective date are read from the document header, not hard-coded;
- Avenant chunks get ``amends`` from the article references in their text
  (``l'article 4.4`` -> ``CG art. 4.4``); CG chunks get the ``amended_by`` back-links;
- waiting periods and exclusions are flagged ``transversal``: they apply to every guarantee,
  so retrieval always adds them to the context.
"""

import re
from datetime import date
from pathlib import Path

from atlas_assistant.schemas import Chunk, DocType, make_source_label

MONTHS_FR = {
    "janvier": 1,
    "février": 2,
    "fevrier": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "août": 8,
    "aout": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "décembre": 12,
    "decembre": 12,
}

ARTICLE_RE = re.compile(r"^###\s+Article\s+(\d+)\s*[—–-]\s*(.+?)\s*$")
SUB_ARTICLE_RE = re.compile(r"^(\d+\.\d+)\s+")
FR_DATE_RE = re.compile(
    r"\b(\d{1,2})(?:er)?\s+(" + "|".join(MONTHS_FR) + r")\s+(\d{4})\b", re.IGNORECASE
)
CG_VERSION_RE = re.compile(r"version\s+(\d{4}-\d{2})", re.IGNORECASE)
AVENANT_NUMBER_RE = re.compile(r"Avenant\s+n°\s*(\d+)", re.IGNORECASE)
ARTICLE_REF_RE = re.compile(r"\barticle\s+(\d+(?:\.\d+)?)\b", re.IGNORECASE)
TRANSVERSAL_TITLE_RE = re.compile(r"carence|exclusion", re.IGNORECASE)


def parse_french_date(text: str) -> date | None:
    """First French date in ``text`` (``1er juillet 2026``), or None."""
    match = FR_DATE_RE.search(text)
    if not match:
        return None
    day, month, year = match.groups()
    return date(int(year), MONTHS_FR[month.lower()], int(day))


def _read_header(lines: list[str]) -> tuple[DocType, str, date]:
    """Document type, version label and effective date, from the text before the first article."""
    header = "\n".join(lines)
    if AVENANT_NUMBER_RE.search(header):
        doc = DocType.AVENANT
        version = f"Avenant {AVENANT_NUMBER_RE.search(header).group(1)}"
        # "Date d'application : soins réalisés à compter du 1er juillet 2026"
        application = next((ln for ln in lines if "application" in ln.lower()), header)
        effective = parse_french_date(application)
    else:
        doc = DocType.CG
        version_match = CG_VERSION_RE.search(header)
        version = f"CG v{version_match.group(1)}" if version_match else "CG"
        effective = parse_french_date(header)
    if effective is None:
        raise ValueError("Effective date not found in document header")
    return doc, version, effective


def _split_articles(lines: list[str]) -> list[tuple[str, str, list[str]]]:
    """Return (number, title, body lines) for each ``### Article`` section."""
    articles: list[tuple[str, str, list[str]]] = []
    for line in lines:
        heading = ARTICLE_RE.match(line)
        if heading:
            articles.append((heading.group(1), heading.group(2), []))
        elif articles and line.strip():
            articles[-1][2].append(line.strip())
    return articles


def parse_document(path: Path) -> list[Chunk]:
    """Parse one markdown contract document into chunks."""
    lines = path.read_text(encoding="utf-8").splitlines()
    first_article = next(i for i, ln in enumerate(lines) if ARTICLE_RE.match(ln))
    doc, version, effective_from = _read_header(lines[:first_article])

    chunks: list[Chunk] = []
    for number, title, body in _split_articles(lines[first_article:]):
        transversal = doc == DocType.CG and bool(TRANSVERSAL_TITLE_RE.search(title))
        subs = [ln for ln in body if SUB_ARTICLE_RE.match(ln)]
        if subs:
            intro = [ln for ln in body if not SUB_ARTICLE_RE.match(ln)]
            if intro:
                chunks.append(
                    _make(doc, number, title, intro, version, effective_from, transversal)
                )
            for sub in subs:
                sub_number = SUB_ARTICLE_RE.match(sub).group(1)
                chunks.append(
                    _make(doc, sub_number, title, [sub], version, effective_from, transversal)
                )
        else:
            chunks.append(_make(doc, number, title, body, version, effective_from, transversal))
    return chunks


def _make(
    doc: DocType,
    article: str,
    title: str,
    body: list[str],
    version: str,
    effective_from: date,
    transversal: bool,
) -> Chunk:
    text = "\n".join(body)
    amends: list[str] = []
    if doc == DocType.AVENANT:
        refs = dict.fromkeys(ARTICLE_REF_RE.findall(text))  # ordered, unique
        amends = [make_source_label(DocType.CG, ref) for ref in refs]
    return Chunk(
        doc=doc,
        article=article,
        title=title,
        text=text,
        version=version,
        effective_from=effective_from,
        amends=amends,
        transversal=transversal,
    )


def link_amendments(chunks: list[Chunk]) -> list[Chunk]:
    """Fill ``amended_by`` on CG chunks from the ``amends`` field of Avenant chunks."""
    by_label = {c.source_label: c for c in chunks}
    for chunk in chunks:
        for target in chunk.amends:
            if target in by_label and chunk.source_label not in by_label[target].amended_by:
                by_label[target].amended_by.append(chunk.source_label)
    return chunks


def parse_corpus(corpus_dir: Path) -> list[Chunk]:
    """Parse every document of the corpus and link amendments."""
    chunks: list[Chunk] = []
    for path in sorted(corpus_dir.glob("*.md")):
        chunks.extend(parse_document(path))
    labels = [c.source_label for c in chunks]
    duplicates = {label for label in labels if labels.count(label) > 1}
    if duplicates:
        raise ValueError(f"Duplicate source labels in corpus: {sorted(duplicates)}")
    return link_amendments(chunks)


def embedding_text(chunk: Chunk) -> str:
    """Text actually embedded: the chunk prefixed with its label and article title."""
    return f"[{chunk.source_label} — {chunk.title}] {chunk.text}"
