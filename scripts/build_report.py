# ruff: noqa: E501  (inline CSS)
"""Render the bench CSVs as one readable HTML page: results/rapport_evaluation.html."""

import csv
import html
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[1] / "results"
TRUE = {"true", "1", "oui"}


def read(name: str) -> list[dict[str, str]]:
    with (RESULTS / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter=";"))


def badge(value: str, invert: bool = False) -> str:
    if value == "":
        return '<span class="b na">n/a</span>'
    ok = (value.lower() in TRUE) != invert
    return (
        f'<span class="b {"ok" if ok else "ko"}">{"oui" if value.lower() in TRUE else "non"}</span>'
    )


def main() -> None:
    summary = read("eval_summary.csv")
    details = read("eval_details.csv")
    cards = "".join(
        f'<div class="card"><div class="v">{html.escape(r["value"])}</div>'
        f'<div class="m">{html.escape(r["metric"])}</div>'
        f'<div class="n">{"n = " + r["n"] if r["n"] else ""}</div></div>'
        for r in summary
    )
    rows = []
    for r in details:
        e = html.escape
        rows.append(
            "<tr>"
            f'<td class="id">Q{e(r["id"])}</td>'
            f'<td class="q">{e(r["question"])}</td>'
            f"<td>{e(r['reponse_obtenue'])}<div class='exp'>Attendu : {e(r['reponse_attendue'])}"
            "</div></td>"
            f"<td>{e(r['sources_obtenues'])}<div class='exp'>Attendu : "
            f"{e(r['sources_attendues'])}</div></td>"
            f"<td>{e(r['statut_obtenu'])}</td>"
            f"<td>{badge(r['reponse_exacte'])}</td>"
            f"<td>{e(r['correctness_score'])}</td>"
            f"<td>{badge(r['sources_exact'])}</td>"
            f"<td>{badge(r['refusal_correct'])}</td>"
            f"<td>{badge(r['invented_guarantee'], invert=True)}</td>"
            f"<td>{badge(r['retrieval_hit'])}</td>"
            f'<td class="exp">{e(r["guardrail_flags"])}</td>'
            "</tr>"
        )
    page = f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<title>Banc d'évaluation — Atlas Santé Essentielle</title><style>
body{{font-family:system-ui,Segoe UI,sans-serif;margin:24px;color:#1d2330;background:#f6f7f9}}
h1{{font-size:22px}} .cards{{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:24px}}
.card{{background:#fff;border:1px solid #dde1e7;border-radius:8px;padding:10px 14px;min-width:150px}}
.v{{font-size:20px;font-weight:700}} .m{{font-size:12px;color:#4a5262}} .n{{font-size:11px;color:#8a93a3}}
table{{border-collapse:collapse;background:#fff;font-size:13px;width:100%}}
th{{background:#1d2a44;color:#fff;text-align:left;padding:8px;position:sticky;top:0}}
td{{border-top:1px solid #e4e7ec;padding:8px;vertical-align:top}} tr:nth-child(even) td{{background:#fafbfc}}
.id{{font-weight:700}} .q{{max-width:260px}} .exp{{color:#6b7385;font-size:12px;margin-top:4px}}
.b{{padding:2px 8px;border-radius:10px;font-size:12px;font-weight:600}}
.ok{{background:#dcf3e3;color:#17663a}} .ko{{background:#fbdfdf;color:#a32020}} .na{{background:#eceef2;color:#6b7385}}
</style></head><body><h1>Banc d'évaluation — assistant contractuel Atlas Santé Essentielle</h1>
<div class="cards">{cards}</div><table><thead><tr><th>#</th><th>Question</th>
<th>Réponse obtenue / attendue</th><th>Sources</th><th>Statut</th><th>Exacte</th><th>Juge</th>
<th>Sources exactes</th><th>Statut juste</th><th>Garantie inventée</th><th>Recherche</th>
<th>Garde-fous</th></tr></thead><tbody>{"".join(rows)}</tbody></table></body></html>"""
    (RESULTS / "rapport_evaluation.html").write_text(page, encoding="utf-8")
    print("Écrit : results/rapport_evaluation.html")


if __name__ == "__main__":
    main()
