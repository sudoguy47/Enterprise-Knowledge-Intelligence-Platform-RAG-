from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.agents.research_agent import compare_documents, summarize_document
from app.chunking.strategies import SUPPORTED_CHUNKING_STRATEGIES, chunk_document
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.redis_client import cache_service
from app.ingestion.pipeline import INGESTION_STAGES, run_ingestion_pipeline
from app.models.documents import (
    Collection,
    CollectionDocument,
    Document,
    DocumentACL,
    DocumentChunk,
    DocumentVersion,
    IngestionJob,
)
from app.parsers.implementations import parser_registry
from app.parsers.validator import validate_upload
from app.security.audit import record_audit_event
from app.security.dependencies import (
    AuthContext,
    assert_document_access,
    get_auth_context,
    require_permission,
    resolve_access_scope,
)
from app.services.document_service import (
    delete_document_cascade,
    ingest_uploaded_document,
    reindex_document,
    replace_document_version,
)

docs_router = APIRouter(prefix="/documents", tags=["documents"])
collections_router = APIRouter(prefix="/collections", tags=["collections"])
ingestion_router = APIRouter(prefix="/ingestion", tags=["ingestion"])


def _doc_summary(d: Document) -> dict:
    return {
        "id": str(d.id),
        "title": d.title,
        "original_filename": d.original_filename,
        "file_extension": d.file_extension,
        "mime_type": d.mime_type,
        "file_size_bytes": d.file_size_bytes,
        "sha256_hash": d.sha256_hash,
        "category": d.category,
        "tags": d.tags,
        "acl_visibility": d.acl_visibility,
        "status": d.status,
        "current_version_number": d.current_version_number,
        "page_count": d.page_count,
        "chunk_count": d.chunk_count,
        "char_count": d.char_count,
        "metadata_json": d.metadata_json,
        "owner_id": str(d.owner_id) if d.owner_id else None,
        "created_at": d.created_at.isoformat(),
        "updated_at": d.updated_at.isoformat(),
    }


def _job_dict(j: IngestionJob) -> dict:
    return {
        "id": str(j.id),
        "document_id": str(j.document_id),
        "version_id": str(j.version_id),
        "status": j.status,
        "current_stage": j.current_stage,
        "progress_pct": j.progress_pct,
        "retry_count": j.retry_count,
        "stage_history": j.stage_history,
        "error_stage": j.error_stage,
        "error_message": j.error_message,
        "total_duration_ms": j.total_duration_ms,
        "started_at": j.started_at.isoformat() if j.started_at else None,
        "completed_at": j.completed_at.isoformat() if j.completed_at else None,
        "created_at": j.created_at.isoformat(),
    }


@docs_router.get("")
def list_documents(
    search: str | None = None,
    category: str | None = None,
    status: str | None = None,
    extension: str | None = None,
    collection_id: str | None = None,
    tag: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_permission("documents:read")),
    db: Session = Depends(get_db),
):
    scope = resolve_access_scope(db, ctx, collection_ids=[collection_id] if collection_id else None)
    if scope.restrict_all_docs:
        return {"items": [], "total": 0, "page": page, "page_size": page_size}

    stmt = select(Document).where(
        Document.id.in_([uuid.UUID(d) for d in scope.allowed_document_ids]),
        Document.is_deleted.is_(False),
    )
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Document.title.ilike(like), Document.original_filename.ilike(like)))
    if category:
        stmt = stmt.where(Document.category == category)
    if status:
        stmt = stmt.where(Document.status == status)
    if extension:
        stmt = stmt.where(Document.file_extension == extension.lower().lstrip("."))

    sort_col = {
        "title": Document.title,
        "size": Document.file_size_bytes,
        "status": Document.status,
        "updated_at": Document.updated_at,
        "created_at": Document.created_at,
    }.get(sort_by, Document.created_at)
    stmt = stmt.order_by(sort_col.asc() if sort_dir == "asc" else sort_col.desc())

    all_docs = list(db.scalars(stmt).all())
    if tag:
        all_docs = [d for d in all_docs if tag in (d.tags or [])]
    total = len(all_docs)
    sliced = all_docs[(page - 1) * page_size : page * page_size]
    return {"items": [_doc_summary(d) for d in sliced], "total": total, "page": page, "page_size": page_size}


@docs_router.post("/upload", status_code=201)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    category: str = Form(default="general"),
    tags: str = Form(default=""),
    collection_ids: str = Form(default=""),
    acl_visibility: str = Form(default="workspace"),
    chunking_strategy: str | None = Form(default=None),
    chunk_size: int | None = Form(default=None),
    chunk_overlap: int | None = Form(default=None),
    duplicate_policy: str = Form(default="reject"),
    ctx: AuthContext = Depends(require_permission("documents:write")),
    db: Session = Depends(get_db),
):
    data = await file.read()
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]
    col_list = [c.strip() for c in collection_ids.split(",") if c.strip()]
    ip = request.client.host if request.client else ""
    doc, ver, job, is_dup = ingest_uploaded_document(
        db,
        ctx,
        filename=file.filename or "upload.txt",
        data=data,
        claimed_mime=file.content_type,
        title=title,
        category=category,
        tags=tag_list,
        collection_ids=col_list,
        acl_visibility=acl_visibility,
        chunking_strategy=chunking_strategy,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        duplicate_policy=duplicate_policy,
        ip_address=ip,
    )
    return {
        "document": _doc_summary(doc),
        "version_id": str(ver.id) if ver else None,
        "version_number": ver.version_number if ver else doc.current_version_number,
        "ingestion_job": _job_dict(job) if job else None,
        "duplicate": is_dup,
    }


@docs_router.get("/{document_id}")
def get_document(
    document_id: str,
    ctx: AuthContext = Depends(require_permission("documents:read")),
    db: Session = Depends(get_db),
):
    doc = db.get(Document, uuid.UUID(document_id))
    if not doc:
        raise NotFoundError("Document not found")
    assert_document_access(db, ctx, doc)
    versions = db.scalars(
        select(DocumentVersion).where(DocumentVersion.document_id == doc.id).order_by(DocumentVersion.version_number.desc())
    ).all()
    acls = db.scalars(select(DocumentACL).where(DocumentACL.document_id == doc.id)).all()
    cols = db.scalars(
        select(Collection).join(CollectionDocument, CollectionDocument.collection_id == Collection.id).where(CollectionDocument.document_id == doc.id)
    ).all()
    return {
        **_doc_summary(doc),
        "versions": [
            {
                "id": str(v.id),
                "version_number": v.version_number,
                "sha256_hash": v.sha256_hash,
                "file_size_bytes": v.file_size_bytes,
                "chunking_strategy": v.chunking_strategy,
                "chunk_size": v.chunk_size,
                "chunk_overlap": v.chunk_overlap,
                "status": v.status,
                "is_current": v.is_current,
                "created_at": v.created_at.isoformat(),
            }
            for v in versions
        ],
        "acls": [
            {
                "id": str(a.id),
                "principal_type": a.principal_type,
                "principal_id": a.principal_id,
                "access_level": a.access_level,
            }
            for a in acls
        ],
        "collections": [{"id": str(c.id), "name": c.name, "color": c.color} for c in cols],
    }


@docs_router.get("/{document_id}/chunks")
def get_document_chunks(
    document_id: str,
    version_id: str | None = None,
    include_parents: bool = True,
    ctx: AuthContext = Depends(require_permission("documents:read")),
    db: Session = Depends(get_db),
):
    doc = db.get(Document, uuid.UUID(document_id))
    if not doc:
        raise NotFoundError("Document not found")
    assert_document_access(db, ctx, doc)

    stmt = select(DocumentChunk).where(DocumentChunk.document_id == doc.id)
    if version_id:
        stmt = stmt.where(DocumentChunk.version_id == uuid.UUID(version_id))
    else:
        cur_ver = db.scalar(
            select(DocumentVersion).where(DocumentVersion.document_id == doc.id, DocumentVersion.is_current.is_(True))
        )
        if cur_ver:
            stmt = stmt.where(DocumentChunk.version_id == cur_ver.id)
    if not include_parents:
        stmt = stmt.where(DocumentChunk.is_parent.is_(False))
    chunks = db.scalars(stmt.order_by(DocumentChunk.chunk_index.asc()).limit(300)).all()
    return {
        "document_id": str(doc.id),
        "total": len(chunks),
        "items": [
            {
                "id": str(c.id),
                "parent_chunk_id": str(c.parent_chunk_id) if c.parent_chunk_id else None,
                "is_parent": c.is_parent,
                "chunk_index": c.chunk_index,
                "chunk_type": c.chunk_type,
                "content": c.content,
                "token_count": c.token_count,
                "page_number": c.page_number,
                "section_title": c.section_title,
                "heading_hierarchy": c.heading_hierarchy,
                "char_start": c.char_start,
                "char_end": c.char_end,
                "metadata_json": c.metadata_json,
            }
            for c in chunks
        ],
    }


@docs_router.post("/{document_id}/replace")
async def replace_document(
    document_id: str,
    request: Request,
    file: UploadFile = File(...),
    chunking_strategy: str | None = Form(default=None),
    chunk_size: int | None = Form(default=None),
    chunk_overlap: int | None = Form(default=None),
    ctx: AuthContext = Depends(require_permission("documents:write")),
    db: Session = Depends(get_db),
):
    data = await file.read()
    ip = request.client.host if request.client else ""
    doc, ver, job = replace_document_version(
        db,
        ctx,
        uuid.UUID(document_id),
        filename=file.filename or "update.txt",
        data=data,
        claimed_mime=file.content_type,
        chunking_strategy=chunking_strategy,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        ip_address=ip,
    )
    return {"document": _doc_summary(doc), "version_number": ver.version_number, "ingestion_job": _job_dict(job)}


class UpdateDocRequest(BaseModel):
    title: str | None = None
    category: str | None = None
    tags: list[str] | None = None
    acl_visibility: str | None = None


class GrantACLRequest(BaseModel):
    principal_type: str = Field(pattern="^(user|team|role)$")
    principal_id: str
    access_level: str = Field(default="read", pattern="^(read|write|admin)$")


@docs_router.patch("/{document_id}")
def update_document(
    document_id: str,
    payload: UpdateDocRequest,
    ctx: AuthContext = Depends(require_permission("documents:write")),
    db: Session = Depends(get_db),
):
    doc = db.get(Document, uuid.UUID(document_id))
    if not doc:
        raise NotFoundError("Document not found")
    assert_document_access(db, ctx, doc, require_write=True)
    if payload.title is not None:
        doc.title = payload.title.strip()[:300]
    if payload.category is not None:
        doc.category = payload.category.strip()
    if payload.tags is not None:
        doc.tags = payload.tags
    if payload.acl_visibility in {"workspace", "restricted", "owner_only"}:
        doc.acl_visibility = payload.acl_visibility
        cache_service.delete_prefix(f"ret:{doc.organization_id}:{doc.workspace_id}:")
    record_audit_event(
        db,
        action="document.updated",
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        resource_type="document",
        resource_id=str(doc.id),
    )
    db.commit()
    return _doc_summary(doc)


@docs_router.post("/{document_id}/acls", status_code=201)
def grant_document_acl(
    document_id: str,
    payload: GrantACLRequest,
    ctx: AuthContext = Depends(require_permission("documents:write")),
    db: Session = Depends(get_db),
):
    doc = db.get(Document, uuid.UUID(document_id))
    if not doc:
        raise NotFoundError("Document not found")
    assert_document_access(db, ctx, doc, require_write=True)
    acl = DocumentACL(
        document_id=doc.id,
        principal_type=payload.principal_type,
        principal_id=payload.principal_id,
        access_level=payload.access_level,
    )
    db.add(acl)
    cache_service.delete_prefix(f"ret:{doc.organization_id}:{doc.workspace_id}:")
    record_audit_event(
        db,
        action="document.acl_granted",
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        resource_type="document",
        resource_id=str(doc.id),
        details=payload.model_dump(),
    )
    db.commit()
    return {"id": str(acl.id), "document_id": str(doc.id), **payload.model_dump()}


@docs_router.post("/{document_id}/reindex")
def reindex_doc(
    document_id: str,
    chunking_strategy: str | None = None,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
    ctx: AuthContext = Depends(require_permission("documents:write")),
    db: Session = Depends(get_db),
):
    job = reindex_document(
        db,
        ctx,
        uuid.UUID(document_id),
        chunking_strategy=chunking_strategy,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    return _job_dict(job)


@docs_router.delete("/{document_id}", status_code=200)
def delete_doc(
    document_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_permission("documents:delete")),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else ""
    delete_document_cascade(db, ctx, uuid.UUID(document_id), ip_address=ip)
    return {"deleted": True, "document_id": document_id}


@docs_router.post("/{document_id}/summarize")
def summarize_doc(
    document_id: str,
    ctx: AuthContext = Depends(require_permission("documents:read")),
    db: Session = Depends(get_db),
):
    return summarize_document(db, ctx, uuid.UUID(document_id))


class CompareDocsRequest(BaseModel):
    document_id_a: str
    document_id_b: str


@docs_router.post("/compare")
def compare_docs(
    payload: CompareDocsRequest,
    ctx: AuthContext = Depends(require_permission("documents:read")),
    db: Session = Depends(get_db),
):
    return compare_documents(
        db, ctx, uuid.UUID(payload.document_id_a), uuid.UUID(payload.document_id_b)
    )


# ----------------- Collections -----------------
class CollectionCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    color: str = "#3B82F6"
    parent_id: str | None = None


class AssignDocRequest(BaseModel):
    document_id: str


@collections_router.get("")
def list_collections(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    cols = db.scalars(select(Collection).where(Collection.workspace_id == ctx.workspace_id).order_by(Collection.name.asc())).all()
    items = []
    for c in cols:
        cnt = db.scalar(select(func.count(CollectionDocument.document_id)).where(CollectionDocument.collection_id == c.id)) or 0
        items.append(
            {
                "id": str(c.id),
                "name": c.name,
                "description": c.description,
                "color": c.color,
                "parent_id": str(c.parent_id) if c.parent_id else None,
                "document_count": int(cnt),
                "created_at": c.created_at.isoformat(),
            }
        )
    return {"items": items, "total": len(items)}


@collections_router.post("", status_code=201)
def create_collection(
    payload: CollectionCreateRequest,
    ctx: AuthContext = Depends(require_permission("collections:write")),
    db: Session = Depends(get_db),
):
    col = Collection(
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        color=payload.color,
        parent_id=uuid.UUID(payload.parent_id) if payload.parent_id else None,
        created_by=ctx.user.id,
    )
    db.add(col)
    db.commit()
    db.refresh(col)
    return {"id": str(col.id), "name": col.name, "description": col.description, "color": col.color}


@collections_router.post("/{collection_id}/documents")
def assign_doc_to_collection(
    collection_id: str,
    payload: AssignDocRequest,
    ctx: AuthContext = Depends(require_permission("collections:write")),
    db: Session = Depends(get_db),
):
    cid = uuid.UUID(collection_id)
    did = uuid.UUID(payload.document_id)
    col = db.scalar(select(Collection).where(Collection.id == cid, Collection.workspace_id == ctx.workspace_id))
    if not col:
        raise NotFoundError("Collection not found")
    exists = db.scalar(select(CollectionDocument).where(CollectionDocument.collection_id == cid, CollectionDocument.document_id == did))
    if not exists:
        db.add(CollectionDocument(collection_id=cid, document_id=did))
        db.commit()
    return {"status": "assigned", "collection_id": collection_id, "document_id": payload.document_id}


@collections_router.delete("/{collection_id}")
def delete_collection(
    collection_id: str,
    ctx: AuthContext = Depends(require_permission("collections:write")),
    db: Session = Depends(get_db),
):
    col = db.scalar(select(Collection).where(Collection.id == uuid.UUID(collection_id), Collection.workspace_id == ctx.workspace_id))
    if not col:
        raise NotFoundError("Collection not found")
    db.delete(col)
    db.commit()
    return {"deleted": True}


# ----------------- Ingestion Monitor & Preview -----------------
@ingestion_router.get("/jobs")
def list_ingestion_jobs(
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    ctx: AuthContext = Depends(require_permission("documents:read")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(IngestionJob, Document.original_filename, Document.title)
        .join(Document, IngestionJob.document_id == Document.id)
        .where(IngestionJob.workspace_id == ctx.workspace_id)
        .order_by(desc(IngestionJob.created_at))
        .limit(limit)
    )
    if status:
        stmt = stmt.where(IngestionJob.status == status)
    rows = db.execute(stmt).all()
    return {
        "stages": INGESTION_STAGES,
        "items": [{**_job_dict(j), "filename": fn, "document_title": title} for j, fn, title in rows],
        "total": len(rows),
    }


@ingestion_router.get("/jobs/{job_id}")
def get_ingestion_job(
    job_id: str,
    ctx: AuthContext = Depends(require_permission("documents:read")),
    db: Session = Depends(get_db),
):
    job = db.get(IngestionJob, uuid.UUID(job_id))
    if not job or job.workspace_id != ctx.workspace_id:
        raise NotFoundError("Ingestion job not found")
    return _job_dict(job)


@ingestion_router.post("/jobs/{job_id}/retry")
def retry_ingestion_job(
    job_id: str,
    ctx: AuthContext = Depends(require_permission("documents:write")),
    db: Session = Depends(get_db),
):
    job = db.get(IngestionJob, uuid.UUID(job_id))
    if not job or job.workspace_id != ctx.workspace_id:
        raise NotFoundError("Ingestion job not found")
    job.retry_count += 1
    job.status = "queued"
    db.commit()
    job = run_ingestion_pipeline(db, job.id)
    return _job_dict(job)


@ingestion_router.post("/preview-chunks")
async def preview_chunks(
    file: UploadFile = File(...),
    chunking_strategy: str = Form(default="structure_aware"),
    chunk_size: int = Form(default=1000),
    chunk_overlap: int = Form(default=160),
    ctx: AuthContext = Depends(require_permission("documents:read")),
):
    """Pre-indexing chunk inspection: parse and chunk an uploaded file WITHOUT writing to DB or vector stores."""
    data = await file.read()
    validated = validate_upload(file.filename or "preview.txt", data, file.content_type)
    parser = parser_registry.get(validated.extension)
    parsed = parser.parse(data, validated.sanitized_filename, enable_ocr=get_settings().enable_ocr)
    embed_fn = None
    if chunking_strategy == "semantic":
        from app.embeddings.providers import get_embedding_provider
        embed_fn = get_embedding_provider().embed_texts
    chunks = chunk_document(
        parsed,
        strategy=chunking_strategy,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        embed_fn=embed_fn,
    )
    return {
        "filename": validated.sanitized_filename,
        "extension": validated.extension,
        "parser": parsed.parser_name,
        "page_count": parsed.page_count,
        "tables_found": len(parsed.tables),
        "figures_found": len(parsed.figures),
        "ocr_pages": parsed.ocr_pages,
        "supported_strategies": list(SUPPORTED_CHUNKING_STRATEGIES),
        "total_chunks": len(chunks),
        "chunks": [
            {
                "chunk_key": c.chunk_key,
                "chunk_index": c.chunk_index,
                "chunk_type": c.chunk_type,
                "is_parent": c.is_parent,
                "parent_chunk_key": c.parent_chunk_key,
                "page_number": c.page_number,
                "section_title": c.section_title,
                "heading_hierarchy": c.heading_hierarchy,
                "char_start": c.char_start,
                "char_end": c.char_end,
                "token_count": c.token_count,
                "content": c.content,
            }
            for c in chunks[:100]
        ],
    }
