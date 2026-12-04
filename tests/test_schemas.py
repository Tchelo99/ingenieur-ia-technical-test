from datetime import date

from atlas_assistant.schemas import Chunk, DocType, Statut, make_source_label


def test_status_strings_match_brief():
    assert Statut.REPONDU.value == "RÉPONDU"
    assert Statut.NON_COUVERT.value == "NON COUVERT PAR LES DOCUMENTS"


def test_source_label_format():
    assert make_source_label(DocType.CG, "4.4") == "CG art. 4.4"
    assert make_source_label(DocType.AVENANT, "1") == "Avenant art. 1"


def test_chunk_source_label():
    chunk = Chunk(
        doc=DocType.AVENANT,
        article="1",
        title="Chambre particulière",
        text="...",
        version="Avenant 1",
        effective_from=date(2026, 7, 1),
        amends=["CG art. 4.4"],
    )
    assert chunk.source_label == "Avenant art. 1"


def test_user_prompt_carries_seniority_instruction():
    from atlas_assistant.generation.prompts import build_user_prompt
    from atlas_assistant.temporal.versioning import ResolvedContext

    ctx = ResolvedContext(chunks=[], regime="CG v2026-01", instruction="x")
    assert "Ancienneté du contrat indiquée : non" in build_user_prompt("q", ctx)
    assert "« depuis 2 mois »" in build_user_prompt("q", ctx, "depuis 2 mois")


def test_system_prompt_requires_the_total():
    from atlas_assistant.generation.prompts import SYSTEM_PROMPT

    assert "montant total pris en charge" in SYSTEM_PROMPT
