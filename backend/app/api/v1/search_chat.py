from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.graph.kg_service import get_workspace_graph_overview, retrieve_graph_context
from app.models.chat import Citation, Conversation, Message
from app.rag.orchestrator import execute_rag_pipeline
from app.rag.providers import get_llm_provider
from app.retrieval.hybrid import retrieve_hybrid
from app.security.audit import record_audit_event
from app.security.dependencies import AuthContext, get_auth_context, require_permission, resolve_access_scope
from app.services.conversation_service import (
    create_conversation,
    get_owned_conversation,
    get_recent_history,
    list_conversations,
    persist_rag_turn,
    submit_feedback,
)

search_router = APIRouter(prefix="/search", tags=["search"])
retrieval_router = APIRouter(prefix="/retrieval", tags=["retrieval"])
chat_router = APIRouter(prefix="/chat", tags=["chat"])
conversations_router = APIRouter(prefix="/conversations", tags=["conversations"])


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    mode: str = Field(default="hybrid", pattern="^(hybrid|dense|sparse)$")
    fusion_method: str = Field(default="rrf", pattern="^(rrf|weighted)$")
    vector_backend: str | None = Field(default=None, pattern="^(qdrant|pgvector)$")
    collection_ids: list[str] | None = None
    document_ids: list[str] | None = None
    rerank: bool = True
    top_n: int = Field(default=10, ge=1, le=50)
    alpha: float = Field(default=0.6, ge=0.0, le=1.0)
    enable_hyde: bool = False
    enable_graph: bool = False


class ChatQueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = None
    collection_ids: list[str] | None = None
    document_ids: list[str] | None = None
    orchestration_mode: str = Field(default="baseline", pattern="^(baseline|crag|self_rag|agentic|graph_rag)$")
    retrieval_mode: str = Field(default="hybrid", pattern="^(hybrid|dense|sparse)$")
    fusion_method: str = Field(default="rrf", pattern="^(rrf|weighted)$")
    vector_backend: str | None = Field(default=None, pattern="^(qdrant|pgvector)$")
    rerank: bool = True
    enable_hyde: bool = False
    output_format: str = Field(default="markdown", pattern="^(markdown|json)$")
    llm_provider: str | None = None


class CreateConversationRequest(BaseModel):
    title: str = "New Conversation"
    collection_ids: list[str] = Field(default_factory=list)
    orchestration_mode: str = "baseline"


class FeedbackRequest(BaseModel):
    rating: int = Field(ge=-1, le=1)
    reason: str = ""
    comment: str = ""


@search_router.post("")
def search_corpus(
    payload: SearchRequest,
    ctx: AuthContext = Depends(require_permission("documents:read")),
    db: Session = Depends(get_db),
):
    scope = resolve_access_scope(db, ctx, collection_ids=payload.collection_ids, document_ids=payload.document_ids)
    trace = retrieve_hybrid(
        db,
        payload.query,
        scope,
        mode=payload.mode,
        fusion_method=payload.fusion_method,
        vector_backend=payload.vector_backend,
        rerank=payload.rerank,
        rerank_top_n=payload.top_n,
        alpha=payload.alpha,
        enable_hyde=payload.enable_hyde,
        enable_graph=payload.enable_graph,
    )
    return trace.to_dict()


@retrieval_router.post("/debug")
def retrieval_debug(
    payload: SearchRequest,
    ctx: AuthContext = Depends(require_permission("playground:inspect")),
    db: Session = Depends(get_db),
):
    scope = resolve_access_scope(db, ctx, collection_ids=payload.collection_ids, document_ids=payload.document_ids)
    trace = retrieve_hybrid(
        db,
        payload.query,
        scope,
        mode=payload.mode,
        fusion_method=payload.fusion_method,
        vector_backend=payload.vector_backend,
        rerank=payload.rerank,
        rerank_top_n=payload.top_n,
        alpha=payload.alpha,
        enable_hyde=payload.enable_hyde,
        enable_graph=payload.enable_graph,
        use_cache=False,
    )
    return trace.to_dict()


@retrieval_router.get("/graph")
def graph_overview(
    query: str | None = None,
    ctx: AuthContext = Depends(require_permission("documents:read")),
    db: Session = Depends(get_db),
):
    scope = resolve_access_scope(db, ctx)
    if query:
        return retrieve_graph_context(db, query, scope, max_hops=2, limit=12)
    return get_workspace_graph_overview(db, scope, limit=150)


@chat_router.post("/query")
def chat_query(
    payload: ChatQueryRequest,
    ctx: AuthContext = Depends(require_permission("chat:query")),
    db: Session = Depends(get_db),
):
    conv = (
        get_owned_conversation(db, ctx, uuid.UUID(payload.conversation_id))
        if payload.conversation_id
        else create_conversation(
            db,
            ctx,
            title=payload.query[:80],
            collection_ids=payload.collection_ids,
            orchestration_mode=payload.orchestration_mode,
        )
    )
    history = get_recent_history(db, conv.id)
    scope = resolve_access_scope(
        db, ctx, collection_ids=payload.collection_ids or conv.collection_ids, document_ids=payload.document_ids
    )
    rag = execute_rag_pipeline(
        db,
        payload.query,
        scope,
        orchestration_mode=payload.orchestration_mode,
        retrieval_mode=payload.retrieval_mode,
        fusion_method=payload.fusion_method,
        vector_backend=payload.vector_backend,
        rerank=payload.rerank,
        enable_hyde=payload.enable_hyde,
        output_format=payload.output_format,
        llm_provider_override=payload.llm_provider,
        conversation_history=history,
    )
    _u_msg, a_msg, cit_rows = persist_rag_turn(db, ctx, conv, user_query=payload.query, rag_response=rag)
    record_audit_event(
        db,
        action="chat.query",
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        resource_type="conversation",
        resource_id=str(conv.id),
        details={
            "mode": payload.orchestration_mode,
            "citations": len(cit_rows),
            "insufficient_evidence": rag.insufficient_evidence,
            "injection_flagged": rag.injection_flagged,
        },
    )
    db.commit()
    return {
        "conversation_id": str(conv.id),
        "message_id": str(a_msg.id),
        "answer": rag.answer,
        "provider": rag.provider,
        "model": rag.model,
        "orchestration_mode": rag.orchestration_mode,
        "insufficient_evidence": rag.insufficient_evidence,
        "injection_flagged": rag.injection_flagged,
        "citations": [
            {
                "id": str(r.id),
                "marker": r.marker,
                "document_id": str(r.document_id) if r.document_id else "",
                "chunk_id": str(r.chunk_id) if r.chunk_id else "",
                "document_title": r.document_title,
                "filename": r.filename,
                "page_number": r.page_number,
                "section_title": r.section_title,
                "quote_excerpt": r.quote_excerpt,
                "char_start": r.char_start,
                "char_end": r.char_end,
                "relevance_score": r.relevance_score,
                "verified": r.verified,
                "verification_note": r.verification_note,
            }
            for r in cit_rows
        ],
        "verification": rag.verification,
        "conflicts": rag.conflicts,
        "follow_up_questions": rag.follow_up_questions,
        "agent_steps": rag.agent_steps,
        "prompt_context": rag.context.formatted_context,
        "context_tokens": rag.context.total_tokens,
        "context_budget": rag.context.budget_tokens,
        "retrieval_trace": rag.retrieval_trace,
        "prompt_tokens": rag.prompt_tokens,
        "completion_tokens": rag.completion_tokens,
        "latency_ms": rag.latency_ms,
    }


@chat_router.post("/stream")
def chat_stream(
    payload: ChatQueryRequest,
    ctx: AuthContext = Depends(require_permission("chat:query")),
    db: Session = Depends(get_db),
):
    conv = (
        get_owned_conversation(db, ctx, uuid.UUID(payload.conversation_id))
        if payload.conversation_id
        else create_conversation(
            db,
            ctx,
            title=payload.query[:80],
            collection_ids=payload.collection_ids,
            orchestration_mode=payload.orchestration_mode,
        )
    )
    history = get_recent_history(db, conv.id)
    scope = resolve_access_scope(
        db, ctx, collection_ids=payload.collection_ids or conv.collection_ids, document_ids=payload.document_ids
    )
    rag = execute_rag_pipeline(
        db,
        payload.query,
        scope,
        orchestration_mode=payload.orchestration_mode,
        retrieval_mode=payload.retrieval_mode,
        fusion_method=payload.fusion_method,
        vector_backend=payload.vector_backend,
        rerank=payload.rerank,
        enable_hyde=payload.enable_hyde,
        output_format=payload.output_format,
        llm_provider_override=payload.llm_provider,
        conversation_history=history,
    )
    _u_msg, a_msg, cit_rows = persist_rag_turn(db, ctx, conv, user_query=payload.query, rag_response=rag)

    def _event_gen():
        yield f"event: retrieval_trace\ndata: {json.dumps({'conversation_id': str(conv.id), 'message_id': str(a_msg.id), 'retrieval_trace': rag.retrieval_trace, 'agent_steps': rag.agent_steps, 'conflicts': rag.conflicts})}\n\n"
        words = rag.answer.split(" ")
        for i in range(0, len(words), 6):
            piece = " ".join(words[i : i + 6]) + (" " if i + 6 < len(words) else "")
            yield f"event: token\ndata: {json.dumps({'text': piece})}\n\n"
        cit_payload = [
            {
                "id": str(r.id),
                "marker": r.marker,
                "document_id": str(r.document_id) if r.document_id else "",
                "chunk_id": str(r.chunk_id) if r.chunk_id else "",
                "document_title": r.document_title,
                "filename": r.filename,
                "page_number": r.page_number,
                "section_title": r.section_title,
                "quote_excerpt": r.quote_excerpt,
                "char_start": r.char_start,
                "char_end": r.char_end,
                "relevance_score": r.relevance_score,
                "verified": r.verified,
                "verification_note": r.verification_note,
            }
            for r in cit_rows
        ]
        yield f"event: citations\ndata: {json.dumps({'citations': cit_payload, 'verification': rag.verification})}\n\n"
        yield f"event: done\ndata: {json.dumps({'provider': rag.provider, 'model': rag.model, 'follow_up_questions': rag.follow_up_questions, 'insufficient_evidence': rag.insufficient_evidence, 'injection_flagged': rag.injection_flagged, 'latency_ms': rag.latency_ms, 'prompt_tokens': rag.prompt_tokens, 'completion_tokens': rag.completion_tokens})}\n\n"

    return StreamingResponse(
        _event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@chat_router.post("/messages/{message_id}/feedback", status_code=201)
def message_feedback(
    message_id: str,
    payload: FeedbackRequest,
    ctx: AuthContext = Depends(require_permission("chat:query")),
    db: Session = Depends(get_db),
):
    fb = submit_feedback(
        db,
        ctx,
        uuid.UUID(message_id),
        rating=payload.rating,
        reason=payload.reason,
        comment=payload.comment,
    )
    return {"id": str(fb.id), "rating": fb.rating, "message_id": message_id}


@chat_router.get("/citations/{citation_id}")
def get_citation_detail(
    citation_id: str,
    ctx: AuthContext = Depends(require_permission("chat:query")),
    db: Session = Depends(get_db),
):
    cit = db.get(Citation, uuid.UUID(citation_id))
    if not cit:
        raise NotFoundError("Citation not found")
    msg = db.get(Message, cit.message_id)
    if not msg:
        raise NotFoundError("Citation message missing")
    get_owned_conversation(db, ctx, msg.conversation_id)
    from app.models.documents import DocumentChunk
    chunk = db.get(DocumentChunk, cit.chunk_id) if cit.chunk_id else None
    return {
        "id": str(cit.id),
        "marker": cit.marker,
        "document_id": str(cit.document_id) if cit.document_id else "",
        "chunk_id": str(cit.chunk_id) if cit.chunk_id else "",
        "document_title": cit.document_title,
        "filename": cit.filename,
        "page_number": cit.page_number,
        "section_title": cit.section_title,
        "quote_excerpt": cit.quote_excerpt,
        "full_chunk_content": chunk.content if chunk else cit.quote_excerpt,
        "char_start": cit.char_start,
        "char_end": cit.char_end,
        "relevance_score": cit.relevance_score,
        "verified": cit.verified,
        "verification_note": cit.verification_note,
        "answer_context": msg.content[:1500],
    }


@conversations_router.get("")
def get_conversations(
    search: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    ctx: AuthContext = Depends(require_permission("chat:query")),
    db: Session = Depends(get_db),
):
    convs = list_conversations(db, ctx, search=search, limit=limit)
    items = []
    for c in convs:
        cnt = db.scalar(select(func.count(Message.id)).where(Message.conversation_id == c.id)) or 0
        items.append(
            {
                "id": str(c.id),
                "title": c.title,
                "summary": c.summary,
                "orchestration_mode": c.orchestration_mode,
                "message_count": int(cnt),
                "created_at": c.created_at.isoformat(),
                "updated_at": c.updated_at.isoformat(),
            }
        )
    return {"items": items, "total": len(items)}


@conversations_router.post("", status_code=201)
def new_conversation(
    payload: CreateConversationRequest,
    ctx: AuthContext = Depends(require_permission("chat:query")),
    db: Session = Depends(get_db),
):
    c = create_conversation(
        db,
        ctx,
        title=payload.title,
        collection_ids=payload.collection_ids,
        orchestration_mode=payload.orchestration_mode,
    )
    return {"id": str(c.id), "title": c.title, "orchestration_mode": c.orchestration_mode}


@conversations_router.get("/{conversation_id}")
def get_conversation_detail(
    conversation_id: str,
    ctx: AuthContext = Depends(require_permission("chat:query")),
    db: Session = Depends(get_db),
):
    c = get_owned_conversation(db, ctx, uuid.UUID(conversation_id))
    msgs = db.scalars(
        select(Message).where(Message.conversation_id == c.id).order_by(Message.created_at.asc())
    ).all()
    msg_out = []
    for m in msgs:
        cits = db.scalars(select(Citation).where(Citation.message_id == m.id)).all()
        msg_out.append(
            {
                "id": str(m.id),
                "role": m.role,
                "content": m.content,
                "provider_used": m.provider_used,
                "model_used": m.model_used,
                "latency_ms": m.latency_ms,
                "insufficient_evidence": m.insufficient_evidence,
                "injection_flagged": m.injection_flagged,
                "structured_json": m.structured_json,
                "retrieval_trace": m.retrieval_trace,
                "citations": [
                    {
                        "id": str(r.id),
                        "marker": r.marker,
                        "document_id": str(r.document_id) if r.document_id else "",
                        "chunk_id": str(r.chunk_id) if r.chunk_id else "",
                        "document_title": r.document_title,
                        "filename": r.filename,
                        "page_number": r.page_number,
                        "section_title": r.section_title,
                        "quote_excerpt": r.quote_excerpt,
                        "relevance_score": r.relevance_score,
                        "verified": r.verified,
                        "verification_note": r.verification_note,
                    }
                    for r in cits
                ],
                "created_at": m.created_at.isoformat(),
            }
        )
    return {
        "id": str(c.id),
        "title": c.title,
        "summary": c.summary,
        "orchestration_mode": c.orchestration_mode,
        "messages": msg_out,
        "created_at": c.created_at.isoformat(),
        "updated_at": c.updated_at.isoformat(),
    }


@conversations_router.delete("/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    ctx: AuthContext = Depends(require_permission("chat:query")),
    db: Session = Depends(get_db),
):
    c = get_owned_conversation(db, ctx, uuid.UUID(conversation_id))
    db.delete(c)
    db.commit()
    return {"deleted": True}
