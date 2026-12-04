"""Runtime configuration, read from environment variables and `.env`."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # DeepSeek: generation + judge
    deepseek_api_key: SecretStr = SecretStr("")
    deepseek_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-flash"  # DeepSeek-V4.1-Flash
    judge_model: str = "deepseek-v4-pro"  # DeepSeek-V4-Pro
    llm_timeout_s: float = 90.0
    # DeepSeek reasoning effort: low | high | max (empty = provider default)
    llm_reasoning_effort: str = "high"
    condense_reasoning_effort: str = "low"

    # OpenRouter: embeddings
    openrouter_api_key: SecretStr = SecretStr("")
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    embedding_model: str = "openai/text-embedding-3-small"
    embedding_dim: int = 1536

    # Qdrant
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "atlas_contrat"

    # Retrieval
    top_k: int = 8

    # API / UI
    api_url: str = "http://localhost:8000"
    auto_ingest: bool = True

    # Paths (relative to the working directory: repo root locally, /app in containers)
    corpus_dir: Path = Path("data/corpus")
    eval_dir: Path = Path("data/eval")
    results_dir: Path = Path("results")


@lru_cache
def get_settings() -> Settings:
    return Settings()
