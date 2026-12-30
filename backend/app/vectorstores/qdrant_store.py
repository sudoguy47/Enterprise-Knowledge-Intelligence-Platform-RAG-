from __future__ import annotations

import threading
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchAny,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    VectorParams,
)

from app.core.config import get_settings
from app.observability.logging import get_logger
from app.security.rbac import AccessScope
from app.vectorstores.base import VectorRecord, VectorSearchHit, VectorStore

logger = get_logger("ekip.vectorstore.qdrant")


class QdrantVectorStore(VectorStore):
    name = "qdrant"

    def __init__(self) -> None:
        s = get_settings()
        self._url = s.qdrant_url
        self._api_key = s.qdrant_api_key or None
        self._collection = s.qdrant_collection
        self._dimension = s.embedding_dimension
        self._client: QdrantClient | None = None
        self._collection_ready = False
        self._lock = threading.RLock()

    def _get_client(self) -> QdrantClient:
        if self._client is None:
            with self._lock:
                if self._client is None:
                    self._client = QdrantClient(
                        url=self._url,
                        api_key=self._api_key,
                        timeout=10.0,
                        check_compatibility=False,
                    )
        return self._client

    def ensure_collection(self) -> None:
        if self._collection_ready:
            return
        client = self._get_client()
        with self._lock:
            if self._collection_ready:
                return
            existing = {c.name for c in client.get_collections().collections}
            if self._collection not in existing:
                client.create_collection(
                    collection_name=self._collection,
                    vectors_config=VectorParams(size=self._dimension, distance=Distance.COSINE),
                )
                for field_name in ("organization_id", "workspace_id", "document_id", "version_id"):
                    try:
                        client.create_payload_index(
                            collection_name=self._collection,
                            field_name=field_name,
                            field_schema=PayloadSchemaType.KEYWORD,
                        )
                    except Exception:
                        pass
                logger.info("qdrant_collection_created", collection=self._collection, dim=self._dimension)
            self._collection_ready = True

    def upsert(self, records: list[VectorRecord], **kwargs: Any) -> int:
        if not records:
            return 0
        self.ensure_collection()
        client = self._get_client()
        points = [
            PointStruct(
                id=r.chunk_id,
                vector=r.vector,
                payload={
                    "organization_id": r.organization_id,
                    "workspace_id": r.workspace_id,
                    "document_id": r.document_id,
                    "version_id": r.version_id,
                    "content": r.content,
                    **r.payload,
                },
            )
            for r in records
        ]
        client.upsert(collection_name=self._collection, points=points, wait=True)
        return len(points)

    def delete_by_document(self, document_id: str, **kwargs: Any) -> None:
        self.ensure_collection()
        client = self._get_client()
        client.delete(
            collection_name=self._collection,
            points_selector=FilterSelector(
                filter=Filter(
                    must=[FieldCondition(key="document_id", match=MatchValue(value=document_id))]
                )
            ),
            wait=True,
        )

    def delete_by_version(self, version_id: str, **kwargs: Any) -> None:
        self.ensure_collection()
        client = self._get_client()
        client.delete(
            collection_name=self._collection,
            points_selector=FilterSelector(
                filter=Filter(
                    must=[FieldCondition(key="version_id", match=MatchValue(value=version_id))]
                )
            ),
            wait=True,
        )

    def search(
        self,
        query_vector: list[float],
        scope: AccessScope,
        *,
        top_k: int = 20,
        score_threshold: float | None = None,
        **kwargs: Any,
    ) -> list[VectorSearchHit]:
        # Pre-retrieval ACL enforcement: NEVER query globally when scope has no authorized docs
        if scope.restrict_all_docs or not scope.allowed_document_ids:
            return []

        self.ensure_collection()
        client = self._get_client()
        must_conditions = [
            FieldCondition(key="organization_id", match=MatchValue(value=scope.organization_id)),
            FieldCondition(key="workspace_id", match=MatchValue(value=scope.workspace_id)),
            FieldCondition(key="document_id", match=MatchAny(any=list(scope.allowed_document_ids))),
        ]
        q_filter = Filter(must=must_conditions)

        # Support qdrant-client >= 1.12 query_points API
        response = client.query_points(
            collection_name=self._collection,
            query=query_vector,
            query_filter=q_filter,
            limit=top_k,
            score_threshold=score_threshold,
            with_payload=True,
        )
        hits: list[VectorSearchHit] = []
        for pt in response.points:
            payload = dict(pt.payload or {})
            hits.append(
                VectorSearchHit(
                    chunk_id=str(pt.id),
                    document_id=str(payload.get("document_id", "")),
                    version_id=str(payload.get("version_id", "")),
                    score=float(pt.score),
                    content=str(payload.get("content", "")),
                    payload=payload,
                    backend="qdrant",
                )
            )
        return hits

    def health_check(self) -> dict[str, Any]:
        try:
            client = self._get_client()
            cols = client.get_collections().collections
            col_names = [c.name for c in cols]
            pts = None
            if self._collection in col_names:
                info = client.get_collection(self._collection)
                pts = info.points_count
            return {
                "status": "healthy",
                "url": self._url,
                "collection": self._collection,
                "collection_exists": self._collection in col_names,
                "points_count": pts,
            }
        except Exception as exc:
            return {"status": "unhealthy", "error": str(exc)}
