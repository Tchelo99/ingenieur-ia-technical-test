from pathlib import Path

import pytest

from atlas_assistant.guardrails.validators import (
    normalise_source,
    normalise_statut,
    stated_results,
    validate,
)
from atlas_assistant.ingestion.parser import parse_corpus
from atlas_assistant.schemas import Answer, Statut

CORPUS = Path(__file__).resolve().parents[1] / "data" / "corpus"


@pytest.fixture(scope="module")
def chunks():
    return {c.source_label: c for c in parse_corpus(CORPUS)}


def _ctx(chunks, *labels):
    return [chunks[label] for label in labels]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("CG art. 4.4", "CG art. 4.4"),
        ("CG article 4.4", "CG art. 4.4"),
        ("cg art.7.4", "CG art. 7.4"),
        ("Avenant art. 1", "Avenant art. 1"),
        ("avenant article 2", "Avenant art. 2"),
        ("Article 4.4", None),
    ],
)
def test_normalise_source(raw, expected):
    assert normalise_source(raw) == expected


def test_normalise_statut():
    assert normalise_statut("RÉPONDU") == Statut.REPONDU
    assert normalise_statut("REPONDU") == Statut.REPONDU
    assert normalise_statut("non couvert par les documents") == Statut.NON_COUVERT
    assert normalise_statut("PEUT-ÊTRE") is None


def test_unknown_source_dropped_then_refusal(chunks):
    answer = Answer(reponse="Oui, 40 € par jour.", sources=["CG art. 99"], statut=Statut.REPONDU)
    result, flags = validate(answer, _ctx(chunks, "CG art. 4.4"), "chambre ?")
    assert result.statut == Statut.NON_COUVERT
    assert "repondu_sans_source" in flags


def test_grounded_amount_passes(chunks):
    answer = Answer(
        reponse="55 € par jour pour des soins à compter du 1er juillet 2026.",
        sources=["CG art. 4.4", "Avenant art. 1"],
        statut=Statut.REPONDU,
    )
    result, flags = validate(answer, _ctx(chunks, "CG art. 4.4", "Avenant art. 1"), "septembre")
    assert result.statut == Statut.REPONDU and flags == []


def test_invented_amount_is_downgraded(chunks):
    answer = Answer(
        reponse="La chambre est remboursée 80 € par jour.",
        sources=["CG art. 4.4"],
        statut=Statut.REPONDU,
    )
    result, flags = validate(answer, _ctx(chunks, "CG art. 4.4"), "Combien pour la chambre ?")
    assert result.statut == Statut.NON_COUVERT
    assert "reponse_retrogradee" in flags


def test_stated_calculation_is_accepted(chunks):
    answer = Answer(
        reponse="15 jours sont pris en charge : 15 × 55 € = 825 €.",
        sources=["CG art. 4.4", "Avenant art. 1"],
        statut=Statut.REPONDU,
    )
    result, flags = validate(answer, _ctx(chunks, "CG art. 4.4", "Avenant art. 1"), "25 jours")
    assert result.statut == Statut.REPONDU, flags


def test_small_integer_count_in_stated_calculation(chunks):
    answer = Answer(
        reponse="Elle reçoit 2 × 200 € = 400 € pour ses jumeaux.",
        sources=["CG art. 8"],
        statut=Statut.REPONDU,
    )
    result, _ = validate(answer, _ctx(chunks, "CG art. 8"), "jumeaux")
    assert result.statut == Statut.REPONDU


def test_wrong_stated_calculation_is_not_grounding(chunks):
    answer = Answer(
        reponse="Elle reçoit 2 × 200 € = 500 €.", sources=["CG art. 8"], statut=Statut.REPONDU
    )
    result, flags = validate(answer, _ctx(chunks, "CG art. 8"), "jumeaux")
    assert result.statut == Statut.NON_COUVERT


def test_chained_calculation():
    assert 300.0 in stated_results("6 séances × 50 € = 300 €", {50.0})


def test_refusal_is_not_amount_checked(chunks):
    answer = Answer(
        reponse="Aucun montant de 999 € n'est prévu.", sources=[], statut=Statut.NON_COUVERT
    )
    result, flags = validate(answer, _ctx(chunks, "CG art. 10.1"), "cotisation ?")
    assert result.statut == Statut.NON_COUVERT and flags == []


def test_calculation_in_reasoning_grounds_answer(chunks):
    answer = Answer(
        reponse="15 jours sont pris en charge, soit 825 € au total.",
        sources=["CG art. 4.4", "Avenant art. 1"],
        statut=Statut.REPONDU,
    )
    ctx = _ctx(chunks, "CG art. 4.4", "Avenant art. 1")
    result, _ = validate(answer, ctx, "25 jours", raisonnement="15 × 55 € = 825 €")
    assert result.statut == Statut.REPONDU


def test_irrelevant_amendment_citation_is_dropped(chunks):
    answer = Answer(
        reponse="Non, l'hospitalisation pour maladie a un délai de carence de 3 mois.",
        sources=["CG art. 3", "Avenant art. 1"],
        statut=Statut.REPONDU,
    )
    result, flags = validate(answer, _ctx(chunks, "CG art. 3", "CG art. 4.4", "Avenant art. 1"), "")
    assert result.sources == ["CG art. 3"]
    assert "avenant_non_pertinent:Avenant art. 1" in flags


def test_amendment_kept_when_its_new_amount_is_used(chunks):
    answer = Answer(
        reponse="55 € par jour à compter du 01/07/2026.",
        sources=["Avenant art. 1"],
        statut=Statut.REPONDU,
    )
    result, _ = validate(answer, _ctx(chunks, "CG art. 4.4", "Avenant art. 1"), "septembre 2026")
    assert result.sources == ["Avenant art. 1"]


def test_uncited_contract_amount_gets_its_source_added(chunks):
    answer = Answer(
        reponse=(
            "Non, les implants sont exclus. Le taux de 250 % BR concerne les prothèses hors "
            "« 100 % santé », dans la limite de 1 200 € par an."
        ),
        sources=["CG art. 7.4", "CG art. 9"],
        statut=Statut.REPONDU,
    )
    ctx = _ctx(chunks, "CG art. 7.1", "CG art. 7.2", "CG art. 7.4", "CG art. 9")
    result, flags = validate(answer, ctx, "Implant à 250 % BR, combien pour 2 000 € ?")
    assert result.statut == Statut.REPONDU
    assert result.sources == ["CG art. 7.4", "CG art. 9", "CG art. 7.2"]
    assert "source_ajoutee:CG art. 7.2" in flags


def test_ambiguous_repair_still_fails_closed(chunks):
    answer = Answer(reponse="Remboursé à 100 %.", sources=["CG art. 9"], statut=Statut.REPONDU)
    ctx = _ctx(chunks, "CG art. 4.1", "CG art. 7.1", "CG art. 9")
    result, flags = validate(answer, ctx, "Remboursement ?")
    assert result.statut == Statut.NON_COUVERT
    assert "reponse_retrogradee" in flags


def test_quoted_contract_term_is_not_a_rate(chunks):
    answer = Answer(
        reponse="Non, les implants sont exclus ; seuls les équipements « 100 % santé » diffèrent.",
        sources=["CG art. 7.4", "CG art. 9"],
        statut=Statut.REPONDU,
    )
    ctx = _ctx(chunks, "CG art. 7.1", "CG art. 7.2", "CG art. 7.4", "CG art. 9")
    result, flags = validate(answer, ctx, "Implants ?")
    assert result.statut == Statut.REPONDU and flags == []


def test_bare_rate_outside_a_quoted_term_is_still_checked(chunks):
    answer = Answer(reponse="Remboursé à 100 %.", sources=["CG art. 9"], statut=Statut.REPONDU)
    result, flags = validate(answer, _ctx(chunks, "CG art. 7.2", "CG art. 9"), "Taux ?")
    assert result.statut == Statut.NON_COUVERT and "reponse_retrogradee" in flags
