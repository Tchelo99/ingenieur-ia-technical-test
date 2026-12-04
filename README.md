# Assistant contractuel sourcé — Atlas Santé Essentielle

Épreuve pratique Ingénieur(e) IA — Centre de recherche appliquée en IA, Groupe ECG Pereire.
Documents et données entièrement fictifs.

Un assistant qui répond aux questions des clients sur leurs garanties santé **uniquement** à partir
des conditions générales et de l'avenant, **cite l'article** utilisé, applique le **texte en vigueur
à la date des soins** et sait répondre **« NON COUVERT PAR LES DOCUMENTS »**.

> 🚧 Projet en cours de construction : les sections marquées *à compléter* seront remplies au fil du développement.

## Prérequis

- Docker Desktop (avec Docker Compose v2)
- GNU Make
- [uv](https://docs.astral.sh/uv/) (uniquement pour le développement local, les tests et le PDF)
- Une clé API DeepSeek et une clé API OpenRouter

## Installation et lancement

```bash
make setup      # crée .env à partir de .env.example, puis remplir DEEPSEEK_API_KEY et OPENROUTER_API_KEY
make up         # construit et démarre Qdrant + API + interface, indexe le corpus
```

| Service | URL |
|---|---|
| Interface Chainlit | http://localhost:8001 |
| API (OpenAPI) | http://localhost:8000/docs |
| Qdrant | http://localhost:6333/dashboard |

## Commandes

| Commande | Effet |
|---|---|
| `make ask Q="..."` | pose une question à l'assistant |
| `make batch` | répond aux 20 questions → `results/resultats.csv` |
| `make eval` | banc d'évaluation → `results/eval_details.csv`, `results/eval_summary.csv` |
| `make bench` | `batch` puis `eval` |
| `make test` | tests unitaires hors ligne |
| `make pdf` | note d'architecture → `docs/note_architecture_copilote.pdf` |
| `make logs` / `make down` / `make clean` | logs, arrêt, suppression des volumes |

La collection Bruno (`bruno/`) documente l'API : ouvrir le dossier dans Bruno, choisir l'environnement `local`.

## Architecture

*À compléter.* Ingestion (article / sous-article + métadonnées de version) → Qdrant →
extension aux articles modifiés par l'avenant → sélection du texte en vigueur à la date des soins
(code déterministe) → génération JSON (DeepSeek) → garde-fous (sources existantes, montants présents
dans les articles cités) → réponse.

## Structure du dépôt

```
data/        corpus (CG, avenant), questions et réponses attendues
src/         package atlas_assistant (ingestion, retrieval, temporal, generation, guardrails, api, cli)
ui/          interface Chainlit
eval/        banc d'évaluation (DeepEval + métriques déterministes)
results/     resultats.csv, résultats du banc, analyse des erreurs
bruno/       documentation de l'API
docs/        note d'architecture du copilote (Markdown + PDF)
tests/       tests unitaires
```

## Résultats

*À compléter* : taux de réponses exactes, de sources exactes, de refus justes, garanties inventées.
Analyse des erreurs : `results/analyse_erreurs.md`.

## Limites connues

*À compléter.*

## Outils d'IA utilisés

| Outil | Usage | Vérification humaine |
|---|---|---|
| Claude Code (Anthropic) | Lecture du sujet et des documents, rédaction de `CLAUDE.md`, échafaudage du dépôt (structure, Docker, Makefile, squelettes de modules) | Choix de la stack et de l'architecture faits par le candidat ; relecture de chaque fichier |
