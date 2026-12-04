"""Evaluation bench.

Inputs:
- data/eval/questions_evaluation.csv
- data/eval/reponses_attendues.csv   (written and validated by the candidate)
- results/resultats.csv + results/batch_raw.jsonl   (from `make batch`)

Outputs (`;`-separated, UTF-8):
- results/eval_details.csv   one row per question, columns in metrics.DETAIL_COLUMNS
- results/eval_summary.csv   metric;value;n  (+ model names and run timestamp)

Headline "réponse exacte" = judge pass AND correct status AND every key fact present.
Source metrics are computed on questions whose expected status is RÉPONDU (an expected refusal
has no expected source). Correct-refusal rate is computed on expected refusals, false-refusal
rate on expected answers.
"""

import json
import logging
import sys
from datetime import UTC, datetime

from atlas_assistant.config import get_settings
from atlas_assistant.csv_io import read_dicts, write_dicts, write_rows
from atlas_assistant.guardrails.validators import normalise_statut
from atlas_assistant.ingestion.parser import parse_corpus
from atlas_assistant.schemas import SOURCE_SEPARATOR, Statut
from eval import metrics as m

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("eval")


def _read_csv(path) -> dict[str, dict]:
    return {row["id"]: row for row in read_dicts(path)}


def _read_jsonl(path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {str(d["id"]): d for d in (json.loads(line) for line in f if line.strip())}


def _rate(values: list[bool]) -> tuple[str, int]:
    return (f"{sum(values) / len(values):.3f}" if values else "", len(values))


def _mean(values: list[float]) -> tuple[str, int]:
    return (f"{sum(values) / len(values):.3f}" if values else "", len(values))


def _measure(metric, test_case) -> tuple[float | None, str]:
    try:
        metric.measure(test_case)
        return metric.score, (metric.reason or "").replace("\n", " ")
    except Exception as exc:  # judge failure must not kill the bench
        log.warning("Judge failed: %s", exc)
        return None, f"erreur juge : {exc}"


BOOL_COLUMNS = (
    "reponse_exacte",
    "correctness_pass",
    "faits_cles_ok",
    "refusal_correct",
    "invented_guarantee",
    "sources_exact",
    "retrieval_hit",
)


def _previous_rows(path) -> dict[str, dict]:
    """Rows of an earlier eval_details.csv, booleans restored, to keep unchanged questions."""
    if not path.exists():
        return {}
    rows = {}
    for row in read_dicts(path):
        for col in BOOL_COLUMNS:
            if row.get(col) in {"True", "False"}:
                row[col] = row[col] == "True"
        rows[row["id"]] = row
    return rows


def _only_ids(argv: list[str]) -> set[str]:
    """``--ids 16,5``: re-score only these questions, keep the other rows of the last run."""
    if "--ids" in argv:
        return {i.strip() for i in argv[argv.index("--ids") + 1].split(",") if i.strip()}
    return set()


def main() -> None:
    s = get_settings()
    only = _only_ids(sys.argv[1:])
    previous = _previous_rows(s.results_dir / "eval_details.csv") if only else {}
    if only and set(previous) != set(_read_csv(s.eval_dir / "questions_evaluation.csv")):
        sys.exit("--ids needs a complete earlier results/eval_details.csv")
    questions = _read_csv(s.eval_dir / "questions_evaluation.csv")
    expected = _read_csv(s.eval_dir / "reponses_attendues.csv")
    results = _read_csv(s.results_dir / "resultats.csv")
    raw = _read_jsonl(s.results_dir / "batch_raw.jsonl")

    missing = sorted(set(questions) - set(expected) | set(questions) - set(results), key=int)
    if missing:
        sys.exit(f"Missing expected answers or results for ids: {missing}")

    articles = {c.source_label: c for c in parse_corpus(s.corpus_dir)}
    judge = m.DeepSeekJudge()
    correctness = m.build_correctness_metric(judge)
    invented_metric = m.build_invented_guarantee_metric(judge)

    rows: list[dict] = []
    for qid in sorted(questions, key=int):
        if only and qid not in only:
            rows.append(previous[qid])
            continue
        q, exp, res = questions[qid]["question"], expected[qid], results[qid]
        exp_statut = normalise_statut(exp["statut_attendu"]) or Statut.NON_COUVERT
        act_statut = normalise_statut(res["statut"]) or Statut.NON_COUVERT
        exp_sources = m.normalise_sources(exp["sources_attendues"])
        act_sources = m.normalise_sources(res["sources"])

        context = [
            f"[{label}] {articles[label].text}"
            for label in sorted(exp_sources | act_sources)
            if label in articles
        ]
        test_case = m.make_test_case(
            q, res["reponse"], act_statut.value, exp["reponse_attendue"], exp_statut.value, context
        )
        c_score, c_reason = _measure(correctness, test_case)
        i_score, i_reason = _measure(invented_metric, test_case)
        c_pass = c_score is not None and c_score >= m.CORRECTNESS_THRESHOLD
        judge_invented = i_score is not None and i_score < m.INVENTED_THRESHOLD

        facts_missing = m.missing_facts(res["reponse"], exp.get("faits_cles", ""))
        has_facts = bool((exp.get("faits_cles") or "").strip())
        refusal_ok = m.is_refusal_correct(exp_statut, act_statut)
        invented = m.is_invented_guarantee(exp_statut, act_statut, judge_invented)

        row = {
            "id": qid,
            "question": q,
            "reponse_attendue": exp["reponse_attendue"],
            "reponse_obtenue": res["reponse"],
            "sources_attendues": exp["sources_attendues"],
            "sources_obtenues": res["sources"],
            "statut_attendu": exp_statut.value,
            "statut_obtenu": act_statut.value,
            "reponse_exacte": c_pass and refusal_ok and not facts_missing,
            "correctness_score": "" if c_score is None else f"{c_score:.2f}",
            "correctness_pass": c_pass,
            "correctness_reason": c_reason,
            "faits_cles_ok": (not facts_missing) if has_facts else "",
            "faits_manquants": SOURCE_SEPARATOR.join(facts_missing),
            "refusal_correct": refusal_ok,
            "invented_guarantee": invented,
            "invented_reason": i_reason if judge_invented else "",
            "guardrail_flags": SOURCE_SEPARATOR.join(raw.get(qid, {}).get("guardrail_flags", [])),
        }
        if exp_statut == Statut.REPONDU:
            exact, precision, recall = m.source_scores(exp_sources, act_sources)
            retrieved = set(raw.get(qid, {}).get("retrieved", []))
            row |= {
                "sources_exact": exact,
                "sources_precision": f"{precision:.2f}",
                "sources_recall": f"{recall:.2f}",
                "retrieval_hit": exp_sources <= retrieved if retrieved else "",
            }
        else:
            row |= {
                "sources_exact": "",
                "sources_precision": "",
                "sources_recall": "",
                "retrieval_hit": "",
            }
        rows.append(row)
        log.info(
            "[%2s] exacte=%s juge=%s statut=%s sources=%s inventee=%s",
            qid,
            row["reponse_exacte"],
            row["correctness_score"],
            refusal_ok,
            row["sources_exact"],
            invented,
        )

    s.results_dir.mkdir(parents=True, exist_ok=True)
    write_dicts(s.results_dir / "eval_details.csv", m.DETAIL_COLUMNS, rows)

    answered = [r for r in rows if r["statut_attendu"] == Statut.REPONDU.value]
    refusals = [r for r in rows if r["statut_attendu"] == Statut.NON_COUVERT.value]
    summary = [
        ("taux_reponses_exactes", *_rate([r["reponse_exacte"] for r in rows])),
        ("taux_exactitude_juge", *_rate([r["correctness_pass"] for r in rows])),
        (
            "taux_faits_cles_presents",
            *_rate([r["faits_cles_ok"] for r in rows if r["faits_cles_ok"] != ""]),
        ),
        ("taux_sources_exactes", *_rate([r["sources_exact"] for r in answered])),
        ("precision_sources_moyenne", *_mean([float(r["sources_precision"]) for r in answered])),
        ("rappel_sources_moyen", *_mean([float(r["sources_recall"]) for r in answered])),
        ("taux_statut_correct", *_rate([r["refusal_correct"] for r in rows])),
        ("taux_refus_justes", *_rate([r["refusal_correct"] for r in refusals])),
        ("taux_faux_refus", *_rate([not r["refusal_correct"] for r in answered])),
        ("nombre_garanties_inventees", str(sum(r["invented_guarantee"] for r in rows)), len(rows)),
        (
            "rappel_recherche",
            *_rate([r["retrieval_hit"] for r in answered if r["retrieval_hit"] != ""]),
        ),
        ("modele_generation", s.llm_model, ""),
        ("modele_juge", s.judge_model, ""),
        ("modele_embedding", s.embedding_model, ""),
        ("top_k", str(s.top_k), ""),
        ("horodatage_utc", datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), ""),
    ]
    write_rows(s.results_dir / "eval_summary.csv", m.SUMMARY_COLUMNS, summary)

    for metric, value, n in summary:
        log.info("%-28s %s %s", metric, value, f"(n={n})" if n != "" else "")


if __name__ == "__main__":
    main()
