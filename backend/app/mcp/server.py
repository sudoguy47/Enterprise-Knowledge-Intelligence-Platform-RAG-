from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.research_agent import compare_documents, summarize_document
from app.core.exceptions import AuthorizationError, NotFoundError, ValidationAppError
from app.models.documents import Collection, Document, DocumentChunk
from app.rag.orchestrator import execute_rag_pipeline
from app.retrieval.hybrid import retrieve_hybrid
from app.security.audit import record_audit_event
from app.security.dependencies import AuthContext, assert_document_access, resolve_access_scope
from app.security.rate_limit import rate_limiter
from app.services.document_service import delete_document_cascade, reindex_document


@dataclass(frozen=True)
class MCPToolSpec:
    name: str
    description: str
    read_only: bool
    required_permission: str
    input_schema: dict[str, Any]


MCP_TOOL_CATALOG: list[MCPToolSpec] = [
    MCPToolSpec(
        name="search_documents",
        description="Search authorized workspace documents by keyword, category, or metadata.",
        read_only=True,
        required_permission="mcp:read",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "category": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
            },
            "required": ["query"],
        },
    ),
    MCPToolSpec(
        name="get_document",
        description="Retrieve full authorized document metadata and preview text.",
        read_only=True,
        required_permission="mcp:read",
        input_schema={
            "type": "object",
            "properties": {"document_id": {"type": "string"}},
            "required": ["document_id"],
        },
    ),
    MCPToolSpec(
        name="retrieve_chunks",
        description="Run ACL-enforced hybrid retrieval + reranking and return ranked chunks.",
        read_only=True,
        required_permission="mcp:read",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "top_n": {"type": "integer", "minimum": 1, "maximum": 20, "default": 6},
                "mode": {"type": "string", "enum": ["hybrid", "dense", "sparse"], "default": "hybrid"},
            },
            "required": ["query"],
        },
    ),
    MCPToolSpec(
        name="query_knowledge_base",
        description="Ask a natural-language question answered strictly from authorized evidence with citations.",
        read_only=True,
        required_permission="mcp:read",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "orchestration_mode": {"type": "string", "enum": ["baseline", "crag", "self_rag", "agentic", "graph_rag"], "default": "baseline"},
            },
            "required": ["query"],
        },
    ),
    MCPToolSpec(
        name="summarize_document",
        description="Generate a structured section-by-section summary of an authorized document.",
        read_only=True,
        required_permission="mcp:read",
        input_schema={
            "type": "object",
            "properties": {"document_id": {"type": "string"}},
            "required": ["document_id"],
        },
    ),
    MCPToolSpec(
        name="compare_documents",
        description="Compare two authorized documents and surface differences and conflicts.",
        read_only=True,
        required_permission="mcp:read",
        input_schema={
            "type": "object",
            "properties": {
                "document_id_a": {"type": "string"},
                "document_id_b": {"type": "string"},
            },
            "required": ["document_id_a", "document_id_b"],
        },
    ),
    MCPToolSpec(
        name="list_collections",
        description="List knowledge base collections in the active workspace.",
        read_only=True,
        required_permission="mcp:read",
        input_schema={"type": "object", "properties": {}},
    ),
    MCPToolSpec(
        name="get_document_metadata",
        description="Return structured metadata, version history info, and ACL summary for a document.",
        read_only=True,
        required_permission="mcp:read",
        input_schema={
            "type": "object",
            "properties": {"document_id": {"type": "string"}},
            "required": ["document_id"],
        },
    ),
    MCPToolSpec(
        name="get_citations",
        description="Retrieve verifiable citations matching a query across authorized documents.",
        read_only=True,
        required_permission="mcp:read",
        input_schema={
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    ),
    # Mutating/destructive tools separated with explicit permissions & confirmation guard
    MCPToolSpec(
        name="reindex_document",
        description="[WRITE] Re-chunk and re-index an authorized document across vector and keyword stores.",
        read_only=False,
        required_permission="mcp:write",
        input_schema={
            "type": "object",
            "properties": {
                "document_id": {"type": "string"},
                "chunking_strategy": {"type": "string"},
            },
            "required": ["document_id"],
        },
    ),
    MCPToolSpec(
        name="delete_document",
        description="[DESTRUCTIVE] Permanently remove a document and purge all vectors/indexes. Requires confirm=true.",
        read_only=False,
        required_permission="documents:delete",
        input_schema={
            "type": "object",
            "properties": {
                "document_id": {"type": "string"},
                "confirm": {"type": "boolean"},
            },
            "required": ["document_id", "confirm"],
        },
    ),
]

TOOL_MAP = {t.name: t for t in MCP_TOOL_CATALOG}


def list_mcp_tools() -> list[dict[str, Any]]:
    return [
        {
            "name": t.name,
            "description": t.description,
            "readOnly": t.read_only,
            "requiredPermission": t.required_permission,
            "inputSchema": t.input_schema,
        }
        for t in MCP_TOOL_CATALOG
    ]


def invoke_mcp_tool(
    db: Session,
    ctx: AuthContext,
    tool_name: str,
    arguments: dict[str, Any],
    *,
    ip_address: str = "",
) -> dict[str, Any]:
    spec = TOOL_MAP.get(tool_name)
    if not spec:
        raise NotFoundError(f"Unknown MCP tool '{tool_name}'")

    rate_limiter.check(f"mcp:{ctx.user.id}", limit=120, window_seconds=60)

    if spec.required_permission not in ctx.permissions and ctx.role != "super_admin":
        record_audit_event(
            db,
            action=f"mcp.{tool_name}",
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            organization_id=ctx.organization_id,
            workspace_id=ctx.workspace_id,
            resource_type="mcp_tool",
            resource_id=tool_name,
            outcome="denied",
            ip_address=ip_address,
        )
        db.commit()
        raise AuthorizationError(f"Insufficient permission '{spec.required_permission}' for MCP tool '{tool_name}'")

    scope = resolve_access_scope(db, ctx)

    if tool_name == "search_documents":
        q = str(arguments.get("query", "")).strip()
        lim = min(50, max(1, int(arguments.get("limit", 10))))
        cat = arguments.get("category")
        if scope.restrict_all_docs:
            result = {"documents": []}
        else:
            stmt = select(Document).where(
                Document.id.in_([uuid.UUID(d) for d in scope.allowed_document_ids]),
                Document.is_deleted.is_(False),
            )
            if cat:
                stmt = stmt.where(Document.category == str(cat))
            if q:
                like = f"%{q}%"
                stmt = stmt.where(Document.title.ilike(like) | Document.original_filename.ilike(like))
            docs = db.scalars(stmt.limit(lim)).all()
            result = {
                "documents": [
                    {
                        "id": str(d.id),
                        "title": d.title,
                        "filename": d.original_filename,
                        "category": d.category,
                        "status": d.status,
                        "page_count": d.page_count,
                    }
                    for d in docs
                ]
            }

    elif tool_name == "get_document":
        doc_id = uuid.UUID(str(arguments["document_id"]))
        doc = db.get(Document, doc_id)
        if not doc:
            raise NotFoundError("Document not found")
        assert_document_access(db, ctx, doc)
        chunks = db.scalars(
            select(DocumentChunk).where(DocumentChunk.document_id == doc.id, DocumentChunk.is_parent.is_(False)).order_by(DocumentChunk.chunk_index.asc()).limit(10)
        ).all()
        result = {
            "id": str(doc.id),
            "title": doc.title,
            "filename": doc.original_filename,
            "category": doc.category,
            "tags": doc.tags,
            "preview_text": "\n\n".join(c.content for c in chunks)[:4000],
        }

    elif tool_name == "get_document_metadata":
        doc_id = uuid.UUID(str(arguments["document_id"]))
        doc = db.get(Document, doc_id)
        if not doc:
            raise NotFoundError("Document not found")
        assert_document_access(db, ctx, doc)
        result = {
            "id": str(doc.id),
            "title": doc.title,
            "filename": doc.original_filename,
            "extension": doc.file_extension,
            "mime_type": doc.mime_type,
            "size_bytes": doc.file_size_bytes,
            "sha256_hash": doc.sha256_hash,
            "version": doc.current_version_number,
            "category": doc.category,
            "tags": doc.tags,
            "acl_visibility": doc.acl_visibility,
            "status": doc.status,
            "page_count": doc.page_count,
            "chunk_count": doc.chunk_count,
        }

    elif tool_name == "retrieve_chunks":
        trace = retrieve_hybrid(
            db,
            str(arguments["query"]),
            scope,
            mode=str(arguments.get("mode", "hybrid")),
            rerank=True,
            rerank_top_n=min(20, max(1, int(arguments.get("top_n", 6)))),
        )
        result = {
            "chunks": [
                {
                    "chunk_id": h["chunk_id"],
                    "document_id": h["document_id"],
                    "document_title": h["document_title"],
                    "page_number": h["page_number"],
                    "section_title": h["section_title"],
                    "score": h.get("rerank_prob", h.get("fusion_score", 0.0)),
                    "content": h["content"],
                }
                for h in trace.final_hits
            ],
            "latency_ms": trace.latency_ms,
        }

    elif tool_name == "query_knowledge_base":
        rag = execute_rag_pipeline(
            db,
            str(arguments["query"]),
            scope,
            orchestration_mode=str(arguments.get("orchestration_mode", "baseline")),
        )
        result = {
            "answer": rag.answer,
            "provider": rag.provider,
            "insufficient_evidence": rag.insufficient_evidence,
            "citations": [c.__dict__ for c in rag.citations],
            "verification": rag.verification,
        }

    elif tool_name == "get_citations":
        rag = execute_rag_pipeline(db, str(arguments["query"]), scope)
        result = {"citations": [c.__dict__ for c in rag.citations], "verification": rag.verification}

    elif tool_name == "summarize_document":
        result = summarize_document(db, ctx, uuid.UUID(str(arguments["document_id"])))

    elif tool_name == "compare_documents":
        result = compare_documents(
            db, ctx, uuid.UUID(str(arguments["document_id_a"])), uuid.UUID(str(arguments["document_id_b"]))
        )

    elif tool_name == "list_collections":
        cols = db.scalars(select(Collection).where(Collection.workspace_id == ctx.workspace_id)).all()
        result = {
            "collections": [
                {"id": str(c.id), "name": c.name, "description": c.description, "color": c.color}
                for c in cols
            ]
        }

    elif tool_name == "reindex_document":
        job = reindex_document(
            db,
            ctx,
            uuid.UUID(str(arguments["document_id"])),
            chunking_strategy=arguments.get("chunking_strategy"),
        )
        result = {"job_id": str(job.id), "status": job.status, "progress_pct": job.progress_pct}

    elif tool_name == "delete_document":
        if arguments.get("confirm") is not True:
            raise ValidationAppError("Destructive tool delete_document requires explicit confirm=true")
        delete_document_cascade(db, ctx, uuid.UUID(str(arguments["document_id"])), ip_address=ip_address)
        result = {"deleted": True, "document_id": str(arguments["document_id"])}

    else:
        raise NotFoundError(f"Tool '{tool_name}' not implemented")

    record_audit_event(
        db,
        action=f"mcp.{tool_name}",
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        resource_type="mcp_tool",
        resource_id=tool_name,
        outcome="success",
        ip_address=ip_address,
        details={"read_only": spec.read_only},
    )
    db.commit()
    return result
