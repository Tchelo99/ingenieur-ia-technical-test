"""Evaluation bench.

Inputs:
- data/eval/questions_evaluation.csv
- data/eval/reponses_attendues.csv   (written by the candidate)
- results/resultats.csv + results/batch_raw.jsonl   (from `make batch`)

Outputs (`;`-separated, UTF-8):
- results/eval_details.csv   one row per question, columns in metrics.DETAIL_COLUMNS
- results/eval_summary.csv   metric;value;n  (+ model names and run timestamp)
"""


def main() -> None:
    raise NotImplementedError("Evaluation bench not implemented yet")


if __name__ == "__main__":
    main()
