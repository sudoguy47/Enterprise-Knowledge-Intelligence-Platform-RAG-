from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.security.rbac import AccessScope
from app.vectorstores.base import VectorRecord, VectorSearchHit
from app.vectorstores.pgvector_store import PgVectorStore
from app.vectorstores.qdrant_store import QdrantVectorStore


class VectorStoreManager:
    """Routes writes/deletes/reads across Qdrant and PostgreSQL pgvector without coupling callers."""

    def __init__(self) -> None:
        self.qdrant = QdrantVectorStore()
        self.pgvector = PgVectorStore()

    def upsert(self, db: Session, records: list[VectorRecord]) -> dict[str, int]:
        mode = get_settings().vector_store_mode
        out: dict[str, int] = {}
        if mode in {"pgvector", "dual"}:
            out["pgvector"] = self.pgvector.upsert(records, db=db)
        if mode in {"qdrant", "dual"}:
            out["qdrant"] = self.qdrant.upsert(records)
        return out

    def delete_by_document(self, db: Session, document_id: str) -> None:
        mode = get_settings().vector_store_mode
        if mode in {"pgvector", "dual"}:
            self.pgvector.delete_by_document(document_id, db=db)
        if mode in {"qdrant", "dual"}:
            try:
                self.qdrant.delete_by_document(document_id)
            except Exception:
                pass

    def delete_by_version(self, db: Session, version_id: str) -> None:
        mode = get_settings().vector_store_mode
        if mode in {"pgvector", "dual"}:
            self.pgvector.delete_by_version(version_id, db=db)
        if mode in {"qdrant", "dual"}:
            try:
                self.qdrant.delete_by_version(version_id)
            except Exception:
                pass

    def search(
        self,
        db: Session,
        query_vector: list[float],
        scope: AccessScope,
        *,
        top_k: int = 20,
        score_threshold: float | None = None,
        backend_override: str | None = None,
    ) -> list[VectorSearchHit]:
        backend = backend_override or get_settings().vector_store_read_backend
        if backend == "pgvector":
            return self.pgvector.search(
                query_vector, scope, top_k=top_k, score_threshold=score_threshold, db=db
            )
        return self.qdrant.search(
            query_vector, scope, top_k=top_k, score_threshold=score_threshold
        )

    def health_check(self) -> dict[str, Any]:
        return {
            "mode": get_settings().vector_store_mode,
            "read_backend": get_settings().vector_store_read_backend,
            "qdrant": self.qdrant.health_check(),
            "pgvector": self.pgvector.health_check(),
        }


_manager = VectorStoreManager()


def get_vector_store_manager() -> VectorStoreManager:
    return _manager
