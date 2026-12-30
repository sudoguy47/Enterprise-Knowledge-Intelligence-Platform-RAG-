from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.documents import Document, DocumentChunk, DocumentVersion
from app.security.rbac import AccessScope
from app.vectorstores.base import VectorRecord, VectorSearchHit, VectorStore


class PgVectorStore(VectorStore):
    name = "pgvector"

    def upsert(self, records: list[VectorRecord], **kwargs: Any) -> int:
        db: Session | None = kwargs.get("db")
        if db is None or not records:
            return 0
        updated = 0
        for r in records:
            try:
                cid = uuid.UUID(r.chunk_id)
            except ValueError:
                continue
            chunk = db.get(DocumentChunk, cid)
            if chunk is not None:
                chunk.embedding = r.vector
                updated += 1
        db.flush()
        return updated

    def delete_by_document(self, document_id: str, **kwargs: Any) -> None:
        db: Session | None = kwargs.get("db")
        if db is None:
            return
        try:
            doc_uuid = uuid.UUID(document_id)
        except ValueError:
            return
        chunks = db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc_uuid)).all()
        for c in chunks:
            c.embedding = None
        db.flush()

    def delete_by_version(self, version_id: str, **kwargs: Any) -> None:
        db: Session | None = kwargs.get("db")
        if db is None:
            return
        try:
            ver_uuid = uuid.UUID(version_id)
        except ValueError:
            return
        chunks = db.scalars(select(DocumentChunk).where(DocumentChunk.version_id == ver_uuid)).all()
        for c in chunks:
            c.embedding = None
        db.flush()

    def search(
        self,
        query_vector: list[float],
        scope: AccessScope,
        *,
        top_k: int = 20,
        score_threshold: float | None = None,
        **kwargs: Any,
    ) -> list[VectorSearchHit]:
        db: Session | None = kwargs.get("db")
        if db is None or scope.restrict_all_docs or not scope.allowed_document_ids:
            return []

        org_uuid = uuid.UUID(scope.organization_id)
        ws_uuid = uuid.UUID(scope.workspace_id)
        doc_uuids = [uuid.UUID(d) for d in scope.allowed_document_ids]

        dist_col = DocumentChunk.embedding.cosine_distance(query_vector).label("distance")
        stmt = (
            select(DocumentChunk, Document, dist_col)
            .join(Document, DocumentChunk.document_id == Document.id)
            .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
            .where(
                DocumentChunk.organization_id == org_uuid,
                DocumentChunk.workspace_id == ws_uuid,
                DocumentChunk.document_id.in_(doc_uuids),
                DocumentChunk.is_parent.is_(False),
                DocumentChunk.embedding.is_not(None),
                Document.is_deleted.is_(False),
                DocumentVersion.is_current.is_(True),
            )
            .order_by(dist_col.asc())
            .limit(top_k)
        )
        rows = db.execute(stmt).all()
        hits: list[VectorSearchHit] = []
        for chunk, doc, dist in rows:
            similarity = max(-1.0, min(1.0, 1.0 - float(dist)))
            if score_threshold is not None and similarity < score_threshold:
                continue
            hits.append(
                VectorSearchHit(
                    chunk_id=str(chunk.id),
                    document_id=str(chunk.document_id),
                    version_id=str(chunk.version_id),
                    score=round(similarity, 6),
                    content=chunk.content,
                    payload={
                        "document_title": doc.title,
                        "filename": doc.original_filename,
                        "file_extension": doc.file_extension,
                        "page_number": chunk.page_number or 1,
                        "section_title": chunk.section_title,
                        "heading_hierarchy": chunk.heading_hierarchy,
                        "chunk_index": chunk.chunk_index,
                        "char_start": chunk.char_start,
                        "char_end": chunk.char_end,
                        "parent_chunk_id": str(chunk.parent_chunk_id) if chunk.parent_chunk_id else None,
                        "version_number": doc.current_version_number,
                    },
                    backend="pgvector",
                )
            )
        return hits

    def health_check(self) -> dict[str, Any]:
        from app.core.database import engine

        try:
            with engine.connect() as conn:
                ext = conn.execute(
                    text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
                ).scalar_one_or_none()
                cnt = conn.execute(
                    text("SELECT count(*) FROM document_chunks WHERE embedding IS NOT NULL")
                ).scalar_one()
            return {
                "status": "healthy" if ext else "unhealthy",
                "pgvector_version": ext,
                "indexed_vectors": int(cnt),
            }
        except Exception as exc:
            return {"status": "unhealthy", "error": str(exc)}
