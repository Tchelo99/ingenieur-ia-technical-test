from datetime import date
from pathlib import Path

import pytest

from atlas_assistant.ingestion.parser import embedding_text, parse_corpus
from atlas_assistant.schemas import DocType

CORPUS = Path(__file__).resolve().parents[1] / "data" / "corpus"


@pytest.fixture(scope="module")
def chunks():
    return {c.source_label: c for c in parse_corpus(CORPUS)}


def test_chunk_counts(chunks):
    cg = [c for c in chunks.values() if c.doc == DocType.CG]
    avenant = [c for c in chunks.values() if c.doc == DocType.AVENANT]
    assert len(cg) == 27
    assert len(avenant) == 3


def test_sub_articles_and_whole_articles(chunks):
    assert "4.4 Chambre particulière : 40 € par jour" in chunks["CG art. 4.4"].text
    assert "CG art. 4" not in chunks  # article 4 only exists as sub-articles
    carence = chunks["CG art. 3"].text
    assert "Forfait naissance : 12 mois" in carence and "Optique : 3 mois" in carence


def test_versions_and_dates(chunks):
    assert chunks["CG art. 4.4"].version == "CG v2026-01"
    assert chunks["CG art. 4.4"].effective_from == date(2026, 1, 1)
    assert chunks["Avenant art. 1"].version == "Avenant 1"
    assert chunks["Avenant art. 1"].effective_from == date(2026, 7, 1)


def test_amendment_links(chunks):
    assert chunks["Avenant art. 1"].amends == ["CG art. 4.4"]
    assert chunks["Avenant art. 2"].amends == ["CG art. 5.2"]
    assert chunks["Avenant art. 3"].amends == []
    assert chunks["CG art. 4.4"].amended_by == ["Avenant art. 1"]
    assert chunks["CG art. 5.2"].amended_by == ["Avenant art. 2"]
    assert chunks["CG art. 4.3"].amended_by == []


def test_transversal_rules(chunks):
    transversal = sorted(label for label, c in chunks.items() if c.transversal)
    assert transversal == ["CG art. 3", "CG art. 9"]


def test_embedding_text_has_context(chunks):
    assert embedding_text(chunks["CG art. 7.4"]).startswith("[CG art. 7.4 — Dentaire]")
