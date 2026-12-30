"""Application configuration loaded from environment variables with safe defaults."""
from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "VaultRAG"
    app_env: str = "development"
    demo_mode: bool = True
    secret_key: str = secrets.token_urlsafe(32)
    access_token_expire_minutes: int = 120

    database_url: str = f"sqlite:///{(REPO_ROOT / 'apps' / 'api' / 'data' / 'vaultrag.db').as_posix()}"
    upload_dir: str = str(REPO_ROOT / "apps" / "api" / "data" / "uploads")
    max_upload_mb: int = 10
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    embedding_backend: str = "tfidf_svd"
    embedding_model_name: str = "all-MiniLM-L6-v2"
    embedding_dim: int = 128

    reranker_backend: str = "hybrid_cross"
    reranker_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    llm_provider: str = "extractive"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    openai_compat_base_url: str = ""
    openai_compat_api_key: str = ""
    openai_compat_model: str = ""
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"

    allow_restricted_pii_to_external_llm: bool = False
    rate_limit_per_minute: int = 180

    default_chunk_strategy: str = "heading_aware"
    default_chunk_tokens: int = 480
    default_chunk_overlap_tokens: int = 80

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def embedding_state_path(self) -> Path:
        return REPO_ROOT / "apps" / "api" / "data" / "embedding_state.pkl"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    Path(s.upload_dir).mkdir(parents=True, exist_ok=True)
    db_file = s.database_url.replace("sqlite:///", "")
    if s.database_url.startswith("sqlite:///"):
        Path(db_file).parent.mkdir(parents=True, exist_ok=True)
    return s
