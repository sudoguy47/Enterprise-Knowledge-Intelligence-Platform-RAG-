from __future__ import annotations

import os

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[3] / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "Enterprise Knowledge Intelligence Platform"
    app_env: str = "development"
    app_debug: bool = False
    api_v1_prefix: str = "/api/v1"
    secret_key: str = "dev-ekip-local-secret-key-change-me-in-production"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 14
    reset_token_expire_minutes: int = 30
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
        ]
    )

    # Database
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "ekip"
    postgres_password: str = "ekip_dev_password_change_me"
    postgres_db: str = "ekip_rag"
    database_url: str = (
        "postgresql+psycopg://ekip:ekip_dev_password_change_me@localhost:5432/ekip_rag"
    )

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    cache_ttl_seconds: int = 600
    rate_limit_login_max: int = 20
    rate_limit_login_window_seconds: int = 60
    rate_limit_api_max: int = 300
    rate_limit_api_window_seconds: int = 60

    # Vector stores
    vector_store_mode: Literal["qdrant", "pgvector", "dual"] = "dual"
    vector_store_read_backend: Literal["qdrant", "pgvector"] = "qdrant"
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    qdrant_collection: str = "ekip_chunks_v1"

    # Embeddings
    embedding_provider: Literal["local_st", "openai", "ollama"] = "local_st"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_model_version: str = "1.0"
    embedding_dimension: int = 384
    embedding_normalize: bool = True
    embedding_batch_size: int = 32

    # Reranker
    reranker_provider: Literal["local_cross_encoder", "none"] = "local_cross_encoder"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    reranker_candidate_top_k: int = 25
    reranker_top_n: int = 8
    reranker_min_score: float = -5.0

    # LLM
    llm_provider: Literal["local_extractive", "openai", "anthropic", "gemini", "ollama"] = (
        "local_extractive"
    )
    llm_model: str = "local-extractive-grounded-v1"
    llm_temperature: float = 0.1
    llm_max_tokens: int = 1024
    llm_context_window_tokens: int = 4096

    # External API keys (read-only flags never exposed raw to frontend)
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"

    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-sonnet-20241022"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    ollama_host: str = ""
    ollama_model: str = "llama3.2"
    ollama_embedding_model: str = "nomic-embed-text"

    # Storage & Ingestion
    storage_root: str = "./data/uploads"
    max_upload_size_mb: int = 50
    max_zip_expansion_ratio: int = 25
    ingestion_execution_mode: Literal["inline", "dramatiq"] = "inline"
    enable_ocr: bool = True
    enable_kg_extraction: bool = True
    default_chunking_strategy: str = "structure_aware"
    default_chunk_size: int = 1000
    default_chunk_overlap: int = 160

    # Retrieval & RAG
    default_dense_top_k: int = 20
    default_sparse_top_k: int = 20
    default_fusion_method: Literal["rrf", "weighted"] = "rrf"
    rrf_k: int = 60
    hybrid_alpha: float = 0.6
    default_orchestration_mode: Literal[
        "baseline", "crag", "self_rag", "agentic", "graph_rag"
    ] = "baseline"
    min_relevance_score: float = 0.18
    memory_window_messages: int = 8

    # Logging
    log_level: str = "INFO"
    log_format: str = "json"

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def storage_path(self) -> Path:
        path = Path(self.storage_root)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[3] / path
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
