import pytest

pytest.importorskip("deepeval")

from eval.metrics import missing_facts, normalise_sources, source_scores  # noqa: E402


def test_normalise_sources():
    assert normalise_sources("CG art. 4.4 | avenant article 1") == {"CG art. 4.4", "Avenant art. 1"}
    assert normalise_sources("") == set()


def test_source_scores():
    assert source_scores({"CG art. 3"}, {"CG art. 3"}) == (True, 1.0, 1.0)
    exact, precision, recall = source_scores({"CG art. 6.1"}, {"CG art. 6.1", "CG art. 3"})
    assert not exact and precision == 0.5 and recall == 1.0


def test_missing_facts_with_alternatives_and_spaces():
    answer = "Plafond de 1 200 € par an ; effet un mois après."
    assert missing_facts(answer, "1 200 €/1200 €|un mois/1 mois") == []
    assert missing_facts(answer, "825 €") == ["825 €"]
    assert missing_facts(answer, "") == []
