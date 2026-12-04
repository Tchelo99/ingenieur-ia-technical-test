# Atlas Santé Essentielle — assistant contractuel sourcé
# Recipes only call docker and uv, so they run the same under Git Bash, cmd, macOS and Linux.

COMPOSE := docker compose
Q ?= Quel montant par jour la mutuelle rembourse-t-elle pour une chambre particulière lors d'une hospitalisation en septembre 2026 ?

.DEFAULT_GOAL := help
.PHONY: help setup up down restart logs ingest reindex ask batch eval bench ui test lint fmt pdf clean

help:
	@echo Commandes disponibles :
	@echo   make setup    - cree .env depuis .env.example et installe les dependances locales (uv)
	@echo   make up       - construit et demarre qdrant + api + ui, indexe le corpus
	@echo   make ask Q=.. - pose une question au modele
	@echo   make batch    - repond aux 20 questions, ecrit results/resultats.csv
	@echo   make eval     - lance le banc, ecrit results/eval_details.csv et eval_summary.csv
	@echo   make bench    - batch puis eval
	@echo   make ui       - affiche les URL de Chainlit et de la doc API
	@echo   make test     - tests unitaires hors ligne
	@echo   make pdf      - genere la note architecture en PDF
	@echo   make logs / down / clean

setup:
	uv run --no-project python -c "import pathlib, shutil; p = pathlib.Path('.env'); p.exists() or shutil.copy('.env.example', p)"
	uv sync --all-groups

up:
	$(COMPOSE) up -d --build --wait
	$(COMPOSE) exec -T api python -m atlas_assistant.cli ingest

down:
	$(COMPOSE) down

restart: down up

logs:
	$(COMPOSE) logs -f --tail=100

ingest:
	$(COMPOSE) exec -T api python -m atlas_assistant.cli ingest

reindex:
	$(COMPOSE) exec -T api python -m atlas_assistant.cli ingest --recreate

ask:
	$(COMPOSE) exec -T api python -m atlas_assistant.cli ask "$(Q)"

batch:
	$(COMPOSE) exec -T api python -m atlas_assistant.cli batch

eval:
	$(COMPOSE) --profile tools run --rm -T --build eval $(if $(IDS),python -m eval.run_eval --ids $(IDS),)

bench: batch eval

ui:
	@echo Interface Chainlit : http://localhost:8001
	@echo Documentation API  : http://localhost:8000/docs

test:
	uv run pytest

lint:
	uv run ruff check .
	uv run ruff format --check .

fmt:
	uv run ruff check --fix .
	uv run ruff format .

pdf:
	uv run --group docs python scripts/build_pdf.py docs/note_architecture_copilote.md docs/note_architecture_copilote.pdf

clean:
	$(COMPOSE) --profile tools down -v --remove-orphans

report: ## HTML view of the bench CSVs -> results/rapport_evaluation.html
	uv run python scripts/build_report.py
