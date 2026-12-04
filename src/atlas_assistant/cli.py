"""Command line used by the Makefile: ingest, ask, batch.

``ask`` and ``batch`` go through the HTTP API (same path as the UI and Bruno).
``batch`` writes ``results/resultats.csv`` (deliverable) and ``results/batch_raw.jsonl``
(full traces: retrieved chunks, regime, guardrail flags) for the evaluation bench.
"""

import argparse
import csv
import json
import sys

import httpx

from atlas_assistant.config import get_settings
from atlas_assistant.schemas import SOURCE_SEPARATOR, AskResponse

RESULT_COLUMNS = ["id", "reponse", "sources", "statut"]


def _ask(client: httpx.Client, question: str, history: list[str]) -> AskResponse:
    response = client.post("/ask", json={"question": question, "history": history})
    response.raise_for_status()
    return AskResponse.model_validate(response.json())


def _is_follow_up(question: str) -> bool:
    """Heuristic for the batch run: 'Et pour ... ?' questions depend on the previous one."""
    return question.strip().lower().startswith("et ")


def cmd_ingest(args: argparse.Namespace) -> None:
    from atlas_assistant.ingestion import indexer

    try:
        print(f"Points indexés : {indexer.ensure_indexed(recreate=args.recreate)}")
    except NotImplementedError:
        print("Ingestion pas encore implémentée : étape ignorée.")


def cmd_ask(args: argparse.Namespace) -> None:
    settings = get_settings()
    with httpx.Client(base_url=settings.api_url, timeout=120) as client:
        result = _ask(client, args.question, [])
    print(f"Réponse : {result.reponse}")
    print(f"Sources : {SOURCE_SEPARATOR.join(result.sources) or '-'}")
    print(f"Statut  : {result.statut}")
    print(f"Régime  : {result.regime}")
    if result.guardrail_flags:
        print(f"Alertes : {', '.join(result.guardrail_flags)}")


def cmd_batch(_: argparse.Namespace) -> None:
    settings = get_settings()
    questions_path = settings.eval_dir / "questions_evaluation.csv"
    settings.results_dir.mkdir(parents=True, exist_ok=True)

    with questions_path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))

    results_path = settings.results_dir / "resultats.csv"
    raw_path = settings.results_dir / "batch_raw.jsonl"
    previous_question: str | None = None

    with (
        httpx.Client(base_url=settings.api_url, timeout=120) as client,
        results_path.open("w", encoding="utf-8", newline="") as out,
        raw_path.open("w", encoding="utf-8") as raw,
    ):
        writer = csv.DictWriter(out, fieldnames=RESULT_COLUMNS, delimiter=";")
        writer.writeheader()
        for row in rows:
            question = row["question"]
            history = [previous_question] if previous_question and _is_follow_up(question) else []
            result = _ask(client, question, history)
            writer.writerow(
                {
                    "id": row["id"],
                    "reponse": result.reponse,
                    "sources": SOURCE_SEPARATOR.join(result.sources),
                    "statut": result.statut.value,
                }
            )
            raw.write(json.dumps({"id": row["id"], **result.model_dump(mode="json")}) + "\n")
            print(
                f"[{row['id']:>2}] {result.statut.value} — {SOURCE_SEPARATOR.join(result.sources)}"
            )
            previous_question = question

    print(f"Écrit : {results_path} et {raw_path}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="atlas-assistant")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ingest = sub.add_parser("ingest", help="Index the corpus into Qdrant")
    p_ingest.add_argument("--recreate", action="store_true", help="Drop and rebuild the collection")
    p_ingest.set_defaults(func=cmd_ingest)

    p_ask = sub.add_parser("ask", help="Ask one question through the API")
    p_ask.add_argument("question")
    p_ask.set_defaults(func=cmd_ask)

    p_batch = sub.add_parser("batch", help="Answer the 20 evaluation questions")
    p_batch.set_defaults(func=cmd_batch)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    sys.exit(main())
