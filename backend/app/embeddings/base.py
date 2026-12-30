from __future__ import annotations

import asyncio
import hashlib
import math
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.core.config import get_settings
from app.core.exceptions import EmbeddingMismatchError
from app.core.redis_client import cache_service
from app.observability.metrics import metrics_registry


@dataclass(frozen=True)
class EmbeddingModelInfo:
    provider: str
    model_name: str
    model_version: str
    dimensions: int
    normalized: bool
    configured: bool = True
    reason: str = ""


def l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0.0:
        return vec
    return [x / norm for x in vec]


class EmbeddingProvider(ABC):
    @abstractmethod
    def info(self) -> EmbeddingModelInfo:
        raise NotImplementedError

    @abstractmethod
    def _embed_raw(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError

    def embed_texts(self, texts: list[str], *, use_cache: bool = True) -> list[list[float]]:
        if not texts:
            return []
        meta = self.info()
        settings = get_settings()
        results: list[list[float] | None] = [None] * len(texts)
        missing_indices: list[int] = []
        missing_texts: list[str] = []

        if use_cache:
            for idx, txt in enumerate(texts):
                ckey = self._cache_key(meta, txt)
                cached = cache_service.get_json(ckey)
                if cached is not None and len(cached) == meta.dimensions:
                    results[idx] = cached
                    metrics_registry.inc("cache_hits")
                else:
                    metrics_registry.inc("cache_misses")
                    missing_indices.append(idx)
                    missing_texts.append(txt)
        else:
            missing_indices = list(range(len(texts)))
            missing_texts = list(texts)

        if missing_texts:
            t0 = time.perf_counter()
            batch_size = max(1, settings.embedding_batch_size)
            generated: list[list[float]] = []
            for start in range(0, len(missing_texts), batch_size):
                batch = missing_texts[start : start + batch_size]
                vecs = self._embed_raw(batch)
                if len(vecs) != len(batch):
                    raise RuntimeError("Embedding provider returned mismatched batch length")
                for v in vecs:
                    if len(v) != meta.dimensions:
                        raise EmbeddingMismatchError(
                            f"Embedding dimension mismatch: expected {meta.dimensions}, got {len(v)}",
                            details={"expected": meta.dimensions, "actual": len(v), "model": meta.model_name},
                        )
                    generated.append(l2_normalize(v) if meta.normalized else v)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            metrics_registry.observe_ms("embedding", elapsed_ms)

            for idx, vec in zip(missing_indices, generated):
                results[idx] = vec
                if use_cache:
                    cache_service.set_json(self._cache_key(meta, texts[idx]), vec, ttl_seconds=3600)

        return [r for r in results if r is not None]

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]

    async def aembed_texts(self, texts: list[str]) -> list[list[float]]:
        return await asyncio.to_thread(self.embed_texts, texts)

    @staticmethod
    def _cache_key(meta: EmbeddingModelInfo, text: str) -> str:
        digest = hashlib.sha256(
            f"{meta.provider}|{meta.model_name}|{meta.model_version}|{meta.normalized}|{text}".encode("utf-8")
        ).hexdigest()
        return f"emb:{digest}"


_GUARD_LOCK = threading.Lock()


def assert_embedding_compatibility(
    active_info: EmbeddingModelInfo,
    stored_provider: str | None,
    stored_model: str | None,
    stored_dim: int | None,
) -> None:
    """Prevent mixing vectors from incompatible embedding models."""
    with _GUARD_LOCK:
        if stored_dim is not None and stored_dim != active_info.dimensions:
            raise EmbeddingMismatchError(
                f"Stored index dimension ({stored_dim}) does not match active model dimension ({active_info.dimensions})",
                details={
                    "stored_model": stored_model,
                    "stored_dim": stored_dim,
                    "active_model": active_info.model_name,
                    "active_dim": active_info.dimensions,
                },
            )
        if stored_model and stored_model != active_info.model_name:
            raise EmbeddingMismatchError(
                f"Index uses embedding model '{stored_model}', but active model is '{active_info.model_name}'. Run re-embedding migration first.",
                details={
                    "stored_provider": stored_provider,
                    "stored_model": stored_model,
                    "active_provider": active_info.provider,
                    "active_model": active_info.model_name,
                },
            )
