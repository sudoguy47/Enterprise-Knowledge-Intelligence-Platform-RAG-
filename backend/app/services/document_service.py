from __future__ import annotations

import uuid
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.core.redis_client import cache_service
from app.ingestion.pipeline import compute_idempotency_key, run_ingestion_pipeline
from app.models.documents import (
    Collection,
    CollectionDocument,
    Document,
    DocumentACL,
    DocumentChunk,
    DocumentVersion,
    IngestionJob,
)
from app.models.knowledge_graph import KGEntityMention, KGRelationship
from app.parsers.validator import validate_upload
from app.security.audit import record_audit_event
from app.security.dependencies import AuthContext, assert_document_access
from app.vectorstores.manager import get_vector_store_manager


def _persist_upload_bytes(org_id: uuid.UUID, doc_id: uuid.UUID, version_num: int, filename: str, data: bytes) -> str:
    root = get_settings().storage_path
    dest_dir = root / str(org_id) / str(doc_id) / f"v{version_num}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    # Sanitized basename only; path traversal impossible
    dest = dest_dir / Path(filename).name
    dest.write_bytes(data)
    return str(dest)


def ingest_uploaded_document(
    db: Session,
    ctx: AuthContext,
    *,
    filename: str,
    data: bytes,
    claimed_mime: str | None = None,
    title: str | None = None,
    category: str = "general",
    tags: list[str] | None = None,
    collection_ids: list[str] | None = None,
    acl_visibility: str = "workspace",
    chunking_strategy: str | None = None,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
    duplicate_policy: str = "reject",  # reject | new_version | skip
    execute_sync: bool | None = None,
    ip_address: str = "",
) -> tuple[Document, DocumentVersion, IngestionJob, bool]:
    """Validate, store, deduplicate, and ingest an uploaded document. Returns (doc, version, job, is_duplicate)."""
    settings = get_settings()
    validated = validate_upload(filename, data, claimed_mime)
    strategy = chunking_strategy or settings.default_chunking_strategy
    c_size = chunk_size or settings.default_chunk_size
    c_overlap = chunk_overlap if chunk_overlap is not None else settings.default_chunk_overlap

    # Cryptographic SHA-256 duplicate detection within workspace
    existing_doc = db.scalar(
        select(Document).where(
            Document.workspace_id == ctx.workspace_id,
            Document.sha256_hash == validated.sha256_hash,
            Document.is_deleted.is_(False),
        )
    )
    if existing_doc is not None:
        if duplicate_policy == "reject":
            raise ConflictError(
                f"Duplicate document detected (SHA-256 matches '{existing_doc.original_filename}')",
                code="duplicate_document",
                details={"existing_document_id": str(existing_doc.id), "sha256_hash": validated.sha256_hash},
            )
        if duplicate_policy == "skip":
            cur_ver = db.scalar(
                select(DocumentVersion)
                .where(DocumentVersion.document_id == existing_doc.id)
                .order_by(DocumentVersion.version_number.desc())
            )
            cur_job = db.scalar(
                select(IngestionJob)
                .where(IngestionJob.document_id == existing_doc.id)
                .order_by(IngestionJob.created_at.desc())
            )
            return existing_doc, cur_ver, cur_job, True

        # new_version policy: create a new version on the existing document
        return replace_document_version(
            db,
            ctx,
            existing_doc.id,
            filename=validated.sanitized_filename,
            data=data,
            claimed_mime=validated.mime_type,
            chunking_strategy=strategy,
            chunk_size=c_size,
            chunk_overlap=c_overlap,
            execute_sync=execute_sync,
            ip_address=ip_address,
        ) + (True,)

    doc = Document(
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        owner_id=ctx.user.id,
        title=(title or Path(validated.sanitized_filename).stem).strip()[:300],
        original_filename=validated.sanitized_filename,
        file_extension=validated.extension,
        mime_type=validated.mime_type,
        file_size_bytes=validated.size_bytes,
        sha256_hash=validated.sha256_hash,
        category=category or "general",
        tags=tags or [],
        acl_visibility=acl_visibility if acl_visibility in {"workspace", "restricted", "owner_only"} else "workspace",
        status="queued",
        current_version_number=1,
    )
    db.add(doc)
    db.flush()

    storage_path = _persist_upload_bytes(ctx.organization_id, doc.id, 1, validated.sanitized_filename, data)
    ver = DocumentVersion(
        document_id=doc.id,
        version_number=1,
        storage_path=storage_path,
        sha256_hash=validated.sha256_hash,
        file_size_bytes=validated.size_bytes,
        mime_type=validated.mime_type,
        chunking_strategy=strategy,
        chunk_size=c_size,
        chunk_overlap=c_overlap,
        status="queued",
        is_current=True,
        created_by=ctx.user.id,
    )
    db.add(ver)
    db.flush()

    if collection_ids:
        for cid_str in collection_ids:
            try:
                cid = uuid.UUID(cid_str)
            except ValueError:
                continue
            col = db.scalar(
                select(Collection).where(Collection.id == cid, Collection.workspace_id == ctx.workspace_id)
            )
            if col:
                db.add(CollectionDocument(collection_id=col.id, document_id=doc.id))

    idemp_key = compute_idempotency_key(str(ctx.workspace_id), validated.sha256_hash, 1, strategy)
    job = IngestionJob(
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        document_id=doc.id,
        version_id=ver.id,
        idempotency_key=idemp_key,
        status="queued",
        current_stage="1_upload_received",
        progress_pct=5,
    )
    db.add(job)
    record_audit_event(
        db,
        action="document.uploaded",
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        resource_type="document",
        resource_id=str(doc.id),
        ip_address=ip_address,
        details={"filename": validated.sanitized_filename, "extension": validated.extension, "size_bytes": validated.size_bytes},
    )
    db.commit()

    run_sync = (settings.ingestion_execution_mode == "inline") if execute_sync is None else execute_sync
    if run_sync:
        job = run_ingestion_pipeline(db, job.id, raw_bytes=data)
        db.refresh(doc)
        db.refresh(ver)
    else:
        try:
            from app.workers.tasks import process_ingestion_job
            process_ingestion_job.send(str(job.id))
        except Exception:
            job = run_ingestion_pipeline(db, job.id, raw_bytes=data)
            db.refresh(doc)
            db.refresh(ver)

    return doc, ver, job, False


def replace_document_version(
    db: Session,
    ctx: AuthContext,
    document_id: uuid.UUID,
    *,
    filename: str,
    data: bytes,
    claimed_mime: str | None = None,
    chunking_strategy: str | None = None,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
    execute_sync: bool | None = None,
    ip_address: str = "",
) -> tuple[Document, DocumentVersion, IngestionJob]:
    doc = db.get(Document, document_id)
    if not doc:
        raise NotFoundError("Document not found")
    assert_document_access(db, ctx, doc, require_write=True)

    settings = get_settings()
    validated = validate_upload(filename, data, claimed_mime)
    next_ver_num = doc.current_version_number + 1
    strategy = chunking_strategy or settings.default_chunking_strategy
    c_size = chunk_size or settings.default_chunk_size
    c_overlap = chunk_overlap if chunk_overlap is not None else settings.default_chunk_overlap

    storage_path = _persist_upload_bytes(ctx.organization_id, doc.id, next_ver_num, validated.sanitized_filename, data)
    ver = DocumentVersion(
        document_id=doc.id,
        version_number=next_ver_num,
        storage_path=storage_path,
        sha256_hash=validated.sha256_hash,
        file_size_bytes=validated.size_bytes,
        mime_type=validated.mime_type,
        chunking_strategy=strategy,
        chunk_size=c_size,
        chunk_overlap=c_overlap,
        status="queued",
        is_current=False,
        created_by=ctx.user.id,
    )
    doc.original_filename = validated.sanitized_filename
    doc.file_extension = validated.extension
    doc.mime_type = validated.mime_type
    doc.file_size_bytes = validated.size_bytes
    doc.sha256_hash = validated.sha256_hash
    doc.status = "queued"
    db.add(ver)
    db.flush()

    job = IngestionJob(
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        document_id=doc.id,
        version_id=ver.id,
        idempotency_key=compute_idempotency_key(str(ctx.workspace_id), validated.sha256_hash, next_ver_num, strategy),
        status="queued",
        current_stage="1_upload_received",
        progress_pct=5,
    )
    db.add(job)
    record_audit_event(
        db,
        action="document.version_replaced",
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        resource_type="document",
        resource_id=str(doc.id),
        ip_address=ip_address,
        details={"version": next_ver_num, "filename": validated.sanitized_filename},
    )
    db.commit()

    run_sync = (settings.ingestion_execution_mode == "inline") if execute_sync is None else execute_sync
    if run_sync:
        job = run_ingestion_pipeline(db, job.id, raw_bytes=data)
        db.refresh(doc)
        db.refresh(ver)
    else:
        try:
            from app.workers.tasks import process_ingestion_job
            process_ingestion_job.send(str(job.id))
        except Exception:
            job = run_ingestion_pipeline(db, job.id, raw_bytes=data)
            db.refresh(doc)
            db.refresh(ver)

    return doc, ver, job


def reindex_document(
    db: Session,
    ctx: AuthContext,
    document_id: uuid.UUID,
    *,
    chunking_strategy: str | None = None,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> IngestionJob:
    doc = db.get(Document, document_id)
    if not doc:
        raise NotFoundError("Document not found")
    assert_document_access(db, ctx, doc, require_write=True)

    cur_ver = db.scalar(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == doc.id)
        .order_by(DocumentVersion.is_current.desc(), DocumentVersion.version_number.desc())
    )
    if not cur_ver:
        raise NotFoundError("Document has no version to re-index")
    if chunking_strategy:
        cur_ver.chunking_strategy = chunking_strategy
    if chunk_size:
        cur_ver.chunk_size = chunk_size
    if chunk_overlap is not None:
        cur_ver.chunk_overlap = chunk_overlap

    job = IngestionJob(
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        document_id=doc.id,
        version_id=cur_ver.id,
        idempotency_key=compute_idempotency_key(str(ctx.workspace_id), cur_ver.sha256_hash, cur_ver.version_number, f"reindex:{uuid.uuid4().hex[:6]}"),
        status="queued",
        current_stage="1_upload_received",
        progress_pct=5,
    )
    db.add(job)
    record_audit_event(
        db,
        action="document.reindexed",
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        resource_type="document",
        resource_id=str(doc.id),
    )
    db.commit()
    return run_ingestion_pipeline(db, job.id)


def delete_document_cascade(
    db: Session, ctx: AuthContext, document_id: uuid.UUID, ip_address: str = ""
) -> None:
    """Consistently purge document vectors (Qdrant + pgvector), chunks, KG mentions, and caches."""
    doc = db.get(Document, document_id)
    if not doc:
        raise NotFoundError("Document not found")
    assert_document_access(db, ctx, doc, require_write=True)

    # 1. Remove vectors from Qdrant & pgvector
    get_vector_store_manager().delete_by_document(db, str(doc.id))
    # 2. Remove Knowledge Graph records backed by this document
    db.execute(delete(KGRelationship).where(KGRelationship.document_id == doc.id))
    db.execute(delete(KGEntityMention).where(KGEntityMention.document_id == doc.id))
    # 3. Remove chunks, ACLs, collection mappings
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc.id))
    db.execute(delete(DocumentACL).where(DocumentACL.document_id == doc.id))
    db.execute(delete(CollectionDocument).where(CollectionDocument.document_id == doc.id))
    # 4. Soft-mark document deleted so audit trails stay intact
    doc.is_deleted = True
    doc.status = "deleted"
    doc.chunk_count = 0
    # 5. Invalidate retrieval caches for workspace
    cache_service.delete_prefix(f"ret:{doc.organization_id}:{doc.workspace_id}:")

    record_audit_event(
        db,
        action="document.deleted",
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        resource_type="document",
        resource_id=str(doc.id),
        ip_address=ip_address,
        details={"filename": doc.original_filename},
    )
    db.commit()
