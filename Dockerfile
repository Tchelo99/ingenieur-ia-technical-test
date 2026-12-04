# One Dockerfile, three targets: api (FastAPI), ui (Chainlit), eval (DeepEval bench).

FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.11.7 /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 1000 app
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./

# ---------- API ----------
FROM base AS api
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY data/corpus ./data/corpus
COPY data/eval ./data/eval
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev \
    && mkdir -p /app/results && chown -R app:app /app
USER app
EXPOSE 8000
CMD ["uvicorn", "atlas_assistant.api.main:app", "--host", "0.0.0.0", "--port", "8000"]

# ---------- UI ----------
FROM base AS ui
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --group ui --no-install-project
COPY src ./src
COPY ui ./ui
COPY chainlit.md ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --group ui \
    && chown -R app:app /app
USER app
EXPOSE 8001
CMD ["chainlit", "run", "ui/chainlit_app.py", "--host", "0.0.0.0", "--port", "8001", "--headless"]

# ---------- EVAL ----------
FROM base AS eval
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --group eval --no-install-project
COPY src ./src
COPY eval ./eval
COPY data/eval ./data/eval
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --group eval \
    && mkdir -p /app/results && chown -R app:app /app
USER app
CMD ["python", "-m", "eval.run_eval"]
