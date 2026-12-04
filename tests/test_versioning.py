from datetime import date
from pathlib import Path

import pytest

from atlas_assistant.ingestion.parser import parse_corpus
from atlas_assistant.schemas import RetrievedChunk
from atlas_assistant.temporal.versioning import extract_care_dates, find_seniority_cue, resolve

CORPUS = Path(__file__).resolve().parents[1] / "data" / "corpus"


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Hospitalisation en septembre 2026 ?", [date(2026, 9, 1)]),
        ("soins du 12/03/2026", [date(2026, 3, 12)]),
        ("soins le 2026-08-15", [date(2026, 8, 15)]),
        ("hospitalisé le 1er juillet 2026", [date(2026, 7, 1)]),
        (
            "6 séances entre septembre et novembre 2026",
            [date(2026, 9, 1), date(2026, 11, 1)],
        ),
        ("des soins en 2026", [date(2026, 1, 1), date(2026, 12, 31)]),
        ("contrat pris effet il y a 2 mois", []),
        ("inscrit depuis 18 mois", []),
        ("un implant facturé 2000 € en mars", []),
        ("Quel est le plafond annuel des prothèses ?", []),
    ],
)
def test_extract_care_dates(question, expected):
    assert extract_care_dates(question) == expected


@pytest.fixture(scope="module")
def room_context():
    chunks = {c.source_label: c for c in parse_corpus(CORPUS)}
    return [
        RetrievedChunk(chunk=chunks["CG art. 4.4"], score=0.9),
        RetrievedChunk(chunk=chunks["Avenant art. 1"], score=0.8),
        RetrievedChunk(chunk=chunks["CG art. 3"], score=0.1),
    ]


def _labels(ctx):
    return [r.chunk.source_label for r in ctx.chunks]


def test_after_amendment_keeps_avenant(room_context):
    ctx = resolve(room_context, [date(2026, 9, 1)])
    assert "Avenant art. 1" in _labels(ctx)
    assert not ctx.both_regimes and "modifiées par l'avenant 1" in ctx.regime


def test_before_amendment_drops_avenant(room_context):
    ctx = resolve(room_context, [date(2026, 3, 1)])
    assert _labels(ctx) == ["CG art. 4.4", "CG art. 3"]
    assert "non applicable" in ctx.regime


def test_no_date_gives_both_regimes(room_context):
    ctx = resolve(room_context, [])
    assert ctx.both_regimes and "Avenant art. 1" in _labels(ctx)


def test_dates_across_both_periods(room_context):
    ctx = resolve(room_context, [date(2026, 6, 1), date(2026, 8, 1)])
    assert ctx.both_regimes


def test_care_before_contract_version_is_out_of_range(room_context):
    ctx = resolve(room_context, [date(2025, 1, 1), date(2025, 12, 31)])
    assert ctx.out_of_range and ctx.chunks == []


def test_unamended_context_is_plain_cg(room_context):
    ctx = resolve([room_context[2]], [date(2026, 9, 1)])
    assert ctx.regime == "CG v2026-01" and not ctx.both_regimes


@pytest.mark.parametrize(
    ("question", "has_cue"),
    [
        ("Un adhérent dont le contrat a pris effet il y a 2 mois est hospitalisé.", True),
        ("Une adhérente dont le contrat a pris effet il y a 14 mois donne naissance.", True),
        ("Un adhérent inscrit depuis 18 mois veut résilier.", True),
        ("Je viens d'adhérer, mes lunettes sont-elles remboursées ?", True),
        ("Quel est le délai de carence pour l'optique ?", True),
        ("Un enfant de 10 ans a déjà eu un équipement optique il y a 13 mois.", False),
        ("Quel est le plafond annuel des prothèses dentaires ?", False),
        (
            "Les lentilles non remboursées par la Sécurité sociale sont-elles prises en charge ?",
            False,
        ),
    ],
)
def test_find_seniority_cue(question, has_cue):
    assert (find_seniority_cue(question) is not None) is has_cue
