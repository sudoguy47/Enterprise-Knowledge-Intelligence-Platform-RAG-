from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.embeddings.providers import get_embedding_provider
from app.models.documents import Document, DocumentChunk, EmbeddingMetadata, IndexMigrationJob
from app.vectorstores.base import VectorRecord
from app.vectorstores.manager import get_vector_store_manager


def run_reembedding_migration(
    db: Session,
    *,
    organization_id: uuid.UUID,
    workspace_id: uuid.UUID | None,
    target_provider: str | None = None,
    batch_size: int = 32,
) -> IndexMigrationJob:
    """Controlled re-embedding & vector re-index migration across authorized tenant chunks."""
    provider = get_embedding_provider(target_provider)
    meta = provider.info()

    emb_meta = db.scalar(
        select(EmbeddingMetadata).where(
            EmbeddingMetadata.provider == meta.provider,
            EmbeddingMetadata.model_name == meta.model_name,
            EmbeddingMetadata.model_version == meta.model_version,
        )
    )
    if not emb_meta:
        emb_meta = EmbeddingMetadata(
            provider=meta.provider,
            model_name=meta.model_name,
            model_version=meta.model_version,
            dimensions=meta.dimensions,
            normalized=meta.normalized,
            is_active=True,
        )
        db.add(emb_meta)
        db.flush()

    prev_active = db.scalar(select(EmbeddingMetadata).where(EmbeddingMetadata.is_active.is_(True)))
    source_model = prev_active.model_name if prev_active else "unknown"

    stmt = (
        select(DocumentChunk, Document)
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(
            DocumentChunk.organization_id == organization_id,
            DocumentChunk.is_parent.is_(False),
            Document.is_deleted.is_(False),
        )
    )
    if workspace_id:
        stmt = stmt.where(DocumentChunk.workspace_id == workspace_id)

    rows = db.execute(stmt).all()
    job = IndexMigrationJob(
        organization_id=organization_id,
        workspace_id=workspace_id,
        source_model=source_model,
        target_model=meta.model_name,
        status="running",
        total_chunks=len(rows),
        migrated_chunks=0,
    )
    db.add(job)
    db.flush()

    try:
        vmanager = get_vector_store_manager()
        for start in range(0, len(rows), batch_size):
            batch = rows[start : start + batch_size]
            texts = [chunk.content for chunk, _doc in batch]
            vectors = provider.embed_texts(texts, use_cache=False)
            records: list[VectorRecord] = []
            for (chunk, doc), vec in zip(batch, vectors):
                chunk.embedding = vec
                chunk.embedding_metadata_id = emb_meta.id
                records.append(
                    VectorRecord(
                        chunk_id=str(chunk.id),
                        vector=vec,
                        organization_id=str(chunk.organization_id),
                        workspace_id=str(chunk.workspace_id),
                        document_id=str(chunk.document_id),
                        version_id=str(chunk.version_id),
                        content=chunk.content,
                        payload={
                            "document_title": doc.title,
                            "filename": doc.original_filename,
                            "page_number": chunk.page_number or 1,
                            "section_title": chunk.section_title,
                            "chunk_index": chunk.chunk_index,
                            "embedding_model": meta.model_name,
                            "embedding_version": meta.model_version,
                            "is_parent": False,
                        },
                    )
                )
            vmanager.upsert(db, records)
            job.migrated_chunks += len(batch)
            db.flush()

        for old_meta in db.scalars(select(EmbeddingMetadata)).all():
            old_meta.is_active = old_meta.id == emb_meta.id
        job.status = "completed"
        db.commit()
    except Exception as exc:
        job.status = "failed"
        job.error_message = str(exc)
        db.commit()
        raise

    return job
