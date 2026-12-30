from __future__ import annotations

import os

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")

import threading
import time

import httpx

from app.core.config import get_settings
from app.embeddings.base import EmbeddingModelInfo, EmbeddingProvider
from app.observability.logging import get_logger

logger = get_logger("ekip.embeddings")


class SentenceTransformerEmbeddingProvider(EmbeddingProvider):
    """Real local CPU embedding model via sentence-transformers."""

    def __init__(self, model_name: str, model_version: str, dimensions: int, normalize: bool = True) -> None:
        self._model_name = model_name
        self._model_version = model_version
        self._dimensions = dimensions
        self._normalize = normalize
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    import torch

                    torch.set_num_threads(2)
                    from sentence_transformers import SentenceTransformer

                    t0 = time.perf_counter()
                    self._model = SentenceTransformer(self._model_name, device="cpu")
                    actual_dim = self._model.get_sentence_embedding_dimension()
                    if actual_dim:
                        self._dimensions = int(actual_dim)
                    logger.info(
                        "embedding_model_loaded",
                        model=self._model_name,
                        dim=self._dimensions,
                        load_ms=round((time.perf_counter() - t0) * 1000.0, 1),
                    )
        return self._model

    def info(self) -> EmbeddingModelInfo:
        return EmbeddingModelInfo(
            provider="local_st",
            model_name=self._model_name,
            model_version=self._model_version,
            dimensions=self._dimensions,
            normalized=self._normalize,
            configured=True,
        )

    def _embed_raw(self, texts: list[str]) -> list[list[float]]:
        model = self._load()
        arr = model.encode(
            texts,
            batch_size=get_settings().embedding_batch_size,
            show_progress_bar=False,
            normalize_embeddings=self._normalize,
            convert_to_numpy=True,
        )
        return [row.tolist() for row in arr]

    def is_loaded(self) -> bool:
        return self._model is not None


class OpenAICompatibleEmbeddingProvider(EmbeddingProvider):
    def __init__(self) -> None:
        s = get_settings()
        self._api_key = s.openai_api_key
        self._base_url = s.openai_base_url.rstrip("/")
        self._model = s.openai_embedding_model
        self._normalize = s.embedding_normalize
        self._dim = 1536 if "3-small" in self._model else 3072

    def info(self) -> EmbeddingModelInfo:
        return EmbeddingModelInfo(
            provider="openai",
            model_name=self._model,
            model_version="1.0",
            dimensions=self._dim,
            normalized=self._normalize,
            configured=bool(self._api_key),
            reason="" if self._api_key else "missing_api_key",
        )

    def _embed_raw(self, texts: list[str]) -> list[list[float]]:
        if not self._api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured")
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        payload = {"model": self._model, "input": texts}
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(f"{self._base_url}/embeddings", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()["data"]
            data.sort(key=lambda item: item["index"])
            return [item["embedding"] for item in data]


class OllamaEmbeddingProvider(EmbeddingProvider):
    def __init__(self) -> None:
        s = get_settings()
        self._host = s.ollama_host.rstrip("/")
        self._model = s.ollama_embedding_model
        self._normalize = s.embedding_normalize
        self._dim = 768

    def info(self) -> EmbeddingModelInfo:
        return EmbeddingModelInfo(
            provider="ollama",
            model_name=self._model,
            model_version="1.0",
            dimensions=self._dim,
            normalized=self._normalize,
            configured=bool(self._host),
            reason="" if self._host else "missing_ollama_host",
        )

    def _embed_raw(self, texts: list[str]) -> list[list[float]]:
        if not self._host:
            raise RuntimeError("OLLAMA_HOST is not configured")
        out: list[list[float]] = []
        with httpx.Client(timeout=30.0) as client:
            for t in texts:
                resp = client.post(f"{self._host}/api/embeddings", json={"model": self._model, "prompt": t})
                resp.raise_for_status()
                out.append(resp.json()["embedding"])
        return out


_active_provider: EmbeddingProvider | None = None
_provider_lock = threading.Lock()


def get_embedding_provider(provider_override: str | None = None) -> EmbeddingProvider:
    global _active_provider
    settings = get_settings()
    choice = provider_override or settings.embedding_provider
    if choice == "openai":
        return OpenAICompatibleEmbeddingProvider()
    if choice == "ollama":
        return OllamaEmbeddingProvider()
    if _active_provider is None:
        with _provider_lock:
            if _active_provider is None:
                _active_provider = SentenceTransformerEmbeddingProvider(
                    model_name=settings.embedding_model,
                    model_version=settings.embedding_model_version,
                    dimensions=settings.embedding_dimension,
                    normalize=settings.embedding_normalize,
                )
    return _active_provider
