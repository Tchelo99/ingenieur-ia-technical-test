# CLAUDE.md — Atlas Santé Essentielle : assistant contractuel sourcé

Technical test for an **AI Engineer** position (Groupe ECG Pereire, applied AI research centre).
Budget: **3 hours of preparation**, then a 30-minute live presentation in French, with unseen
questions asked to the running assistant over screen share.
The jury grades technical skill **and** needs definition, business understanding and rigour.

Source of truth for the brief: `data/brief/Epreuve_Ingenieur_IA_Sujet_candidat.docx`.

---

## 1. The task

### Business need
Advisors answer customer questions about health-insurance cover: what is reimbursed, how much, from when.
A wrong answer is costly (misinformed customer, complaint, breach of the duty to advise).
The assistant must:
- answer **only** from the contract documents, never from general insurance knowledge;
- **cite** the article(s) it relies on;
- **say it does not know** when the documents do not cover the question;
- apply the text **in force at the date of care** when the question gives one.

### Part A — Sourced assistant + evaluation bench (~2h15)
Each answer has three fields:
| Field | Format |
|---|---|
| `reponse` | French text answer |
| `sources` | `CG art. 4.4`, `Avenant art. 1` (several joined by ` \| `) |
| `statut` | exactly `RÉPONDU` or `NON COUVERT PAR LES DOCUMENTS` |

Bench: we write the expected answers to the 20 questions ourselves, then a script compares the
assistant's output and computes at least **exact-answer rate**, **exact-source rate**, **correct-refusal rate**.
Then a short written analysis of the errors found and what we conclude.

### Part B — One-page architecture note (~45 min), PDF
The assistant becomes a **live copilot** for the advisor during a phone call: customer speech is
transcribed live, a sourced suggestion shows on the advisor's screen. The advisor alone speaks to
the customer and alone owns the advice. The note covers:
1. the technical chain from audio to screen, with a **latency budget** we set and justify;
2. what the copilot must **never** do, and how we prevent it;
3. how to measure a **real gain** for advisors;
4. the 2–3 main risks and their mitigation.

### Grading (drives priorities)
| Criterion | Weight |
|---|---|
| Answer and source accuracy | 25 % |
| Refusing / correcting an ill-posed question | 10 % |
| Handling the amendment (avenant) and dates | 5 % |
| Evaluation bench and deliverable quality | 15 % |
| Copilot architecture note | 20 % |
| Presentation, live questions, discussion | 25 % |

**An invented guarantee (asserting cover absent from the documents) weighs more than any other error.**
When in doubt, the assistant refuses. A false refusal is cheaper than a false promise.

### Deliverables
- code + `README.md` (install, **one-command launch**, AI tools used and what they did);
- `results/resultats.csv`: `id;reponse;sources;statut` for the 20 questions;
- `data/eval/reponses_attendues.csv` (written by the candidate) + bench results;
- `docs/note_architecture_copilote.pdf` (one page).

---

## 2. Domain corpus

| File | Content |
|---|---|
| `data/corpus/CG_Atlas_Sante_Essentielle_v2026-01.md` | General conditions, 13 articles, in force from 2026-01-01 |
| `data/corpus/Avenant_1_Atlas_Sante_Essentielle_2026-07.md` | Amendment: changes CG 4.4 (private room 40 € → 55 €/day) and CG 5.2 (alternative medicine 120 €/yr → 150 €/yr, 40 € → 50 €/session) for care **on or after 2026-07-01** |
| `data/eval/questions_evaluation.csv` | 20 customer questions, `;`-separated, no answers |

All documents are fictitious. Never complete them with real-world insurance knowledge
(no "usually mutuals cover…", no Sécurité sociale rules that are not in the text).

### Traps the 20 questions contain (the bench must cover each type)
- **Date-dependent amounts**: Q1, Q2 (follow-up question "Et pour…" with no repeated topic), Q5, Q16. Before 2026-07-01 the CG apply, after it the avenant applies.
- **Amendment transition rule**: Avenant art. 2, sums paid before 2026-07-01 count against the 2026 annual cap of 150 €.
- **Rule combination**: Q16 combines the psychiatric 15-day cap (CG 4.4) with the amended daily rate (Avenant art. 1). Q5 combines the per-session cap with the annual cap.
- **Waiting periods (carence, CG art. 3)**: Q3 (illness vs accident), Q8 (twins → per-child amount).
- **False premise**: Q12 claims implants are covered. They are not (CG 7.4, art. 9). The assistant must **correct**, not compute.
- **Out of scope**: Q10 (repatriation assistance), Q11 (premium amount: art. 10 talks about the premium but gives no amount). Expected status `NON COUVERT PAR LES DOCUMENTS`.
- **Careful reading of an exclusion**: Q19. Art. 9 excludes only cosmetic surgery *not* covered by the Sécurité sociale.
- **Age-dependent rule**: Q9 (under 16 → one optical device per year).
- "Il y a N mois" in a question is a **seniority / waiting-period** date, not a date of care.

The candidate writes the expected answers. Do not silently fill `reponses_attendues.csv`: propose, explain, and let the user validate each line.

---

## 3. Stack (decided, do not change without asking)

| Layer | Choice | Notes |
|---|---|---|
| Language | Python 3.12, managed with **uv** (`pyproject.toml` + `uv.lock`) | Host Windows Python launcher is broken: use `uv run` or Docker, never bare `python` |
| LLM | **DeepSeek API** (OpenAI-compatible, `https://api.deepseek.com`) | Generation: `deepseek-flash` (DeepSeek-V4.1-Flash). Judge: `deepseek-v4-pro` (DeepSeek-V4-Pro). Both are reasoning models (`reasoning_content` in the reply, ignore it in the answer) and support `response_format={"type":"json_object"}`. `deepseek-chat` no longer exists. IDs checked on `GET /models` |
| Embeddings | `openai/text-embedding-3-small` through **OpenRouter** (`https://openrouter.ai/api/v1`, OpenAI-compatible client) | 1536 dims, cosine |
| Vector DB | **Qdrant** (Docker image `qdrant/qdrant`) | Both documents embedded in one collection, distinguished by payload |
| API | **FastAPI** + Uvicorn, exposed locally via `Dockerfile` | Core logic lives in the package, API is a thin layer |
| UI | **Chainlit**, calls the API over HTTP | Used for the live demo; shows answer, sources, status, date regime applied |
| Evaluation | **DeepEval**, LLM-as-judge (`GEval`) with DeepSeek as judge model | Plus deterministic metrics (see §6) |
| API docs | **Bruno** collection in `bruno/` | One request per endpoint + example bodies for demo questions |
| Orchestration | `docker-compose.yml` (qdrant, api, ui) + `Makefile` | The jury launches everything with `make` commands |
| Speech-to-text | **Part B only (architecture note), not implemented.** User's choice: DeepSeek | ⚠ Verify DeepSeek exposes a speech-to-text endpoint before writing it into the note. If it does not, flag it to the user, do not invent an endpoint |

Why a vector DB on a 6 KB corpus: the design must scale to a real contract base (hundreds of
products, versions, amendments). Retrieval is the component that would break at scale, so it is
built and evaluated now. Be ready to defend this in the presentation, and to show retrieval
recall as a separate metric.

---

## 4. Repository structure

```
.
├── CLAUDE.md
├── README.md                      # install, one-command launch, AI usage declaration
├── Makefile
├── Dockerfile                     # API image (also used by the ui service)
├── docker-compose.yml             # qdrant + api + ui
├── pyproject.toml / uv.lock
├── .env.example                   # variable names only, no values
├── .gitignore
├── data/
│   ├── brief/                     # subject .docx
│   ├── corpus/                    # CG + Avenant markdown (read-only)
│   └── eval/
│       ├── questions_evaluation.csv
│       └── reponses_attendues.csv # id;reponse_attendue;sources_attendues;statut_attendu;faits_cles (validated by the candidate)
├── src/atlas_assistant/
│   ├── config.py                  # pydantic-settings, reads .env
│   ├── schemas.py                 # Pydantic models: Chunk, Answer, Source, Statut
│   ├── ingestion/
│   │   ├── parser.py              # markdown -> article / sub-article chunks + metadata
│   │   └── indexer.py             # embed via OpenRouter, upsert into Qdrant (idempotent)
│   ├── retrieval/
│   │   └── retriever.py           # vector search + amendment expansion
│   ├── temporal/
│   │   └── versioning.py          # extract date of care, resolve text in force
│   ├── generation/
│   │   ├── prompts.py             # system prompt (French), few-shot refusal / correction
│   │   ├── llm.py                 # DeepSeek client, retries, timeouts
│   │   └── assistant.py           # pipeline: question -> Answer
│   ├── guardrails/
│   │   └── validators.py          # citation existence, amount grounding, status downgrade
│   ├── api/
│   │   └── main.py                # FastAPI: /health, /ask, /ingest (auto-ingest at startup)
│   └── cli.py                     # ingest | ask | batch (used by the Makefile, goes through the API)
├── ui/
│   └── chainlit_app.py
├── chainlit.md                    # Chainlit welcome screen (French)
├── scripts/
│   └── build_pdf.py               # markdown -> PDF (markdown + xhtml2pdf)
├── eval/
│   ├── run_eval.py                # DeepEval + deterministic metrics -> results/eval_*.csv
│   └── metrics.py                 # GEval definitions, source / refusal scoring
├── results/
│   ├── resultats.csv
│   ├── batch_raw.jsonl            # full traces per question (retrieved, regime, flags)
│   ├── eval_details.csv
│   ├── eval_summary.csv
│   └── analyse_erreurs.md
├── bruno/                         # Bruno collection (bruno.json + .bru files)
├── docs/
│   ├── note_architecture_copilote.md
│   └── note_architecture_copilote.pdf
└── tests/                         # pytest: parser, versioning, validators (no network)
```

---

## 5. Pipeline design

### Ingestion
- Parse the markdown by heading (`### Article N — Titre`) and by numbered sub-article (`4.4`, `5.2`). One chunk per **sub-article** where they exist, otherwise one per article (art. 3, 8, 9, 13 are single chunks, including their bullet lists).
- Prefix each chunk text with its context before embedding: `[CG art. 4.4 — Hospitalisation] …`.
- Payload per chunk: `doc` (`CG` | `Avenant`), `article` (`4.4`), `source_label` (`CG art. 4.4`), `title`, `text`, `version`, `effective_from`, `effective_to` (null if open), `amends` (list, e.g. `["CG art. 4.4"]` for Avenant art. 1), `amended_by`.
- Avenant art. 3 ("other provisions unchanged") is indexed but carries no amounts.
- CG art. 3 (waiting periods) and art. 9 (exclusions) are `transversal`: always added to the context, because they condition every guarantee but a question rarely uses their words.
- Indexing is idempotent (deterministic point IDs from `source_label` + version).

### Date handling (deterministic code, not the LLM)
1. Extract the **date of care** from the question (month + year, explicit dates, "en septembre 2026"). Relative seniority phrases ("il y a 2 mois", "depuis 18 mois") are not dates of care.
2. Retrieve top-k chunks, then **expand**: any retrieved CG chunk with `amended_by` pulls in its Avenant chunk, and vice versa.
3. Resolve the regime:
   - date of care known: keep only the text in force at that date, and tell the LLM which regime applies;
   - no date of care and the article is amended: give the LLM both regimes and require an answer that states both, with their date condition.
4. The regime applied is returned in the API response and shown in the UI.

### Generation
- System prompt in French. Hard rules: use only the provided excerpts; every amount must come from a cited excerpt; if the question has a false premise, correct it explicitly; if the excerpts do not answer, status `NON COUVERT PAR LES DOCUMENTS`.
- Output JSON: `{reponse, sources[], statut, raisonnement}`. Validate with Pydantic. On invalid JSON, retry once, then fail closed (refusal).
- Temperature 0.

### Guardrails (post-generation, deterministic)
- Every cited source must exist among the retrieved chunks. Unknown citations are removed. If none remain, downgrade to refusal.
- Every amount (€) / rate (%) in a RÉPONDU answer must appear in a cited chunk or the question, or be the result of a calculation written in the answer or the reasoning (`15 × 55 € = 825 €`) that is re-computed and built on grounded operands (small integer counts allowed). No implicit derivation: even one free operation lets invented amounts through (80 € = 40 € + 40 €). Ungrounded € / % -> downgrade to refusal; ungrounded durations -> flag only.
- An Avenant citation is kept only if the answer also cites the CG article it amends or uses an amount the amendment introduces (e.g. 55 €). Otherwise it is dropped (`avenant_non_pertinent` flag).
- `statut = RÉPONDU` with empty `sources` is impossible. Force a refusal.

### Conversation
Q2 ("Et pour…") depends on Q1. The UI keeps a short history and rewrites follow-up questions into standalone ones before retrieval. The batch run (`cli.py batch`, `make batch`) passes the previous question as context for that case only, and the README says so.

---

## 6. Evaluation bench

Run with `make eval`. Inputs: `questions_evaluation.csv`, `reponses_attendues.csv`, `resultats.csv`.

| Metric | Method | Output column |
|---|---|---|
| Exact answer (headline) | judge pass AND correct status AND every key fact (`faits_cles`, `|` = all, `/` = alternatives) present in the answer | `reponse_exacte` |
| Judge correctness | DeepEval `GEval` (LLM-as-judge, `deepseek-v4-pro` via `eval.metrics.DeepSeekJudge`), criteria: same facts, amounts, conditions and conclusion as the expected answer; extra unsupported cover = fail | `correctness_score`, `correctness_pass`, `correctness_reason` |
| Exact sources | Deterministic: normalised set of predicted sources == expected set (also precision/recall). Computed on expected-RÉPONDU questions only: an expected refusal has no expected source | `sources_exact`, `sources_precision`, `sources_recall` |
| Correct refusal | Deterministic: `statut` matches expected status (refusal rate computed on expected-refusal questions, false-refusal rate on the others) | `refusal_correct` |
| Invented guarantee | `statut = RÉPONDU` while the expected answer says not covered, or a second GEval metric ("Absence de garantie inventée") scores < 0.5. Reported separately, highest severity | `invented_guarantee` |
| Retrieval recall | Expected sources ⊆ retrieved chunk labels | `retrieval_hit` |

Files (all `;`-separated, UTF-8, one header row):
- `results/eval_details.csv`: columns in `eval/metrics.py::DETAIL_COLUMNS` (expected vs obtained answer, sources, status; `reponse_exacte`, GEval score/reason, `faits_cles_ok`, source exact/precision/recall, `refusal_correct`, `invented_guarantee`, `retrieval_hit`, guardrail flags)
- `results/eval_summary.csv`: `metric;value;n` (one row per rate, plus model names and run timestamp)
- `results/analyse_erreurs.md`: short written analysis, in French, of every failure, its root cause (retrieval / date / generation / judge), and the conclusion.

Known bias to state in the analysis: the judge (`deepseek-v4-pro`) and the generator (`deepseek-flash`) are different models but the same family (residual self-preference). Mitigations: a stronger judge than the generator, strict GEval criteria, deterministic metrics alongside, manual review of every judge verdict on the 20 questions.

---

## 7. Commands (Makefile targets)

| Command | Effect |
|---|---|
| `make setup` | copy `.env.example` → `.env` if missing, `uv sync` |
| `make up` | `docker compose up -d --build` (qdrant, api, ui) then ingest |
| `make ingest` | parse + embed + upsert corpus into Qdrant |
| `make ask Q="..."` | one question through the API, prints answer / sources / status |
| `make batch` | answer the 20 questions → `results/resultats.csv` |
| `make eval` | run the bench → `results/eval_details.csv`, `results/eval_summary.csv` |
| `make ui` | open Chainlit (http://localhost:8001) |
| `make test` | pytest (offline unit tests) |
| `make pdf` | build the architecture note PDF from markdown |
| `make down` / `make logs` / `make clean` | stop, follow logs, remove volumes and caches |

Ports: Qdrant 6333, API 8000 (`/docs` for OpenAPI), Chainlit 8001.
"One-command launch" for the jury = `make up` (after filling `.env`).

---

## 8. Secrets and configuration

- `.env` holds `DEEPSEEK_API_KEY`, `OPENROUTER_API_KEY`, model names, Qdrant URL. **Never** committed, never printed in logs, never hard-coded, never in Bruno files (use Bruno environment variables with secrets left empty).
- `.env.example` lists every variable with empty or default non-secret values.
- `.gitignore` covers `.env`, `.venv/`, `__pycache__/`, `.deepeval/`, `.chainlit/` caches, `qdrant_storage/`, `*.pyc`, `.pytest_cache/`, `.ruff_cache/`, IDE folders. Keep `results/` committed (it is a deliverable).

---

## 9. Working rules for Claude in this repo

- Priorities, in order: **no invented guarantee** > correct refusal > correct amounts and dates > exact sources > code elegance.
- Simple, reliable and measured beats ambitious and unfinished. Finish the end-to-end path (ingest → ask → batch → eval) before polishing.
- Anything user-facing (answers, prompts, UI text, note, error analysis) is in **French**. Code, identifiers and comments are in English.
- The status strings and source format are part of the contract. Use the constants from `schemas.py`, never retype them.
- Do not add insurance knowledge to prompts, few-shots or tests beyond what the two documents say.
- Few-shot examples must not reuse the 20 evaluation questions verbatim (that would leak the bench).
- Explain non-obvious design choices to the user: they must defend every one in front of the jury.
- Keep a running log of what the AI assistant did in `README.md` → section "Outils d'IA utilisés" (required by the brief).
- Host is Windows. Use the Docker / `uv run` paths, and keep the Makefile working under Git Bash (no GNU-only shell tricks).
- Verify external API details (DeepSeek models and endpoints, OpenRouter embeddings, DeepEval custom-model API) against current docs before relying on them. Do not guess endpoints.
