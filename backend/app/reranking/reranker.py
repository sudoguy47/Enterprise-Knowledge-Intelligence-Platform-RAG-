from __future__ import annotations

import os

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")

import threading
import time
from typing import Any

from app.core.config import get_settings
from app.observability.logging import get_logger
from app.observability.metrics import metrics_registry

logger = get_logger("ekip.reranker")


class CrossEncoderReranker:
    """Real local CPU neural Cross-Encoder reranker (ms-marco-MiniLM-L-6-v2)."""

    def __init__(self, model_name: str | None = None) -> None:
        self._model_name = model_name or get_settings().reranker_model
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    import torch

                    torch.set_num_threads(2)
                    from sentence_transformers import CrossEncoder

                    t0 = time.perf_counter()
                    self._model = CrossEncoder(self._model_name, device="cpu")
                    logger.info(
                        "reranker_model_loaded",
                        model=self._model_name,
                        load_ms=round((time.perf_counter() - t0) * 1000.0, 1),
                    )
        return self._model

    @property
    def model_name(self) -> str:
        return self._model_name

    def is_loaded(self) -> bool:
        return self._model is not None

    def rerank(
        self,
        query: str,
        candidates: list[dict[str, Any]],
        *,
        top_n: int = 8,
        min_score: float | None = None,
    ) -> list[dict[str, Any]]:
        if not candidates:
            return []
        settings = get_settings()
        if settings.reranker_provider == "none":
            return candidates[:top_n]

        t0 = time.perf_counter()
        model = self._load()
        pairs = [(query, c["content"][:1500]) for c in candidates]
        scores = model.predict(pairs)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        metrics_registry.observe_ms("reranking", elapsed_ms)

        threshold = settings.reranker_min_score if min_score is None else min_score
        scored: list[dict[str, Any]] = []
        for cand, raw_score in zip(candidates, scores):
            s = float(raw_score)
            # Sigmoid mapping for human-friendly normalized relevance [0, 1]
            import math
            norm_score = 1.0 / (1.0 + math.exp(-max(-15.0, min(15.0, s))))
            enriched = {
                **cand,
                "rerank_score": round(s, 4),
                "rerank_prob": round(norm_score, 4),
            }
            if s >= threshold:
                scored.append(enriched)

        if not scored and candidates:
            # Always return top scored items with their honest low scores so CRAG/abstention can inspect them
            for cand, raw_score in zip(candidates, scores):
                import math
                s = float(raw_score)
                norm_score = 1.0 / (1.0 + math.exp(-max(-15.0, min(15.0, s))))
                scored.append({**cand, "rerank_score": round(s, 4), "rerank_prob": round(norm_score, 4)})

        scored.sort(key=lambda x: x["rerank_score"], reverse=True)
        return scored[:top_n]


_reranker = CrossEncoderReranker()


def get_reranker() -> CrossEncoderReranker:
    return _reranker
