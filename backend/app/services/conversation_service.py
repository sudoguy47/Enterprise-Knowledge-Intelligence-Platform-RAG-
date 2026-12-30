from __future__ import annotations

import uuid

from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.models.chat import Citation, Conversation, Feedback, Message
from app.rag.orchestrator import RAGResponse
from app.security.dependencies import AuthContext


def list_conversations(
    db: Session, ctx: AuthContext, *, search: str | None = None, limit: int = 50
) -> list[Conversation]:
    stmt = (
        select(Conversation)
        .where(
            Conversation.organization_id == ctx.organization_id,
            Conversation.workspace_id == ctx.workspace_id,
            Conversation.user_id == ctx.user.id,
        )
        .order_by(desc(Conversation.updated_at))
        .limit(limit)
    )
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Conversation.title.ilike(like), Conversation.summary.ilike(like)))
    return list(db.scalars(stmt).all())


def get_owned_conversation(db: Session, ctx: AuthContext, conversation_id: uuid.UUID) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if (
        not conv
        or conv.organization_id != ctx.organization_id
        or conv.workspace_id != ctx.workspace_id
        or conv.user_id != ctx.user.id
    ):
        raise NotFoundError("Conversation not found")
    return conv


def create_conversation(
    db: Session,
    ctx: AuthContext,
    *,
    title: str = "New Conversation",
    collection_ids: list[str] | None = None,
    orchestration_mode: str = "baseline",
) -> Conversation:
    conv = Conversation(
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        title=title[:240],
        collection_ids=collection_ids or [],
        orchestration_mode=orchestration_mode,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def get_recent_history(db: Session, conversation_id: uuid.UUID) -> list[dict[str, str]]:
    window = get_settings().memory_window_messages
    msgs = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(desc(Message.created_at))
            .limit(window)
        ).all()
    )
    msgs.reverse()
    return [{"role": m.role, "content": m.content[:1200]} for m in msgs]


def persist_rag_turn(
    db: Session,
    ctx: AuthContext,
    conv: Conversation,
    *,
    user_query: str,
    rag_response: RAGResponse,
) -> tuple[Message, Message, list[Citation]]:
    if conv.title == "New Conversation":
        conv.title = user_query.strip()[:80]

    u_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=user_query,
    )
    db.add(u_msg)
    db.flush()

    a_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=rag_response.answer,
        structured_json={
            **rag_response.structured_json,
            "conflicts": rag_response.conflicts,
            "follow_up_questions": rag_response.follow_up_questions,
            "verification": rag_response.verification,
            "agent_steps": rag_response.agent_steps,
            "orchestration_mode": rag_response.orchestration_mode,
        },
        retrieval_trace=rag_response.retrieval_trace,
        provider_used=rag_response.provider,
        model_used=rag_response.model,
        prompt_tokens=rag_response.prompt_tokens,
        completion_tokens=rag_response.completion_tokens,
        latency_ms=rag_response.latency_ms.get("rag_total_ms", 0.0),
        insufficient_evidence=rag_response.insufficient_evidence,
        injection_flagged=rag_response.injection_flagged,
    )
    db.add(a_msg)
    db.flush()

    cit_rows: list[Citation] = []
    for c in rag_response.citations:
        doc_uuid = None
        chunk_uuid = None
        try:
            doc_uuid = uuid.UUID(c.document_id)
            chunk_uuid = uuid.UUID(c.chunk_id)
        except ValueError:
            pass
        row = Citation(
            message_id=a_msg.id,
            document_id=doc_uuid,
            chunk_id=chunk_uuid,
            marker=c.marker,
            document_title=c.document_title[:300],
            filename=c.filename[:300],
            page_number=c.page_number,
            section_title=c.section_title[:300],
            quote_excerpt=c.quote_excerpt,
            char_start=c.char_start,
            char_end=c.char_end,
            relevance_score=c.relevance_score,
            verified=c.verified,
            verification_note=c.verification_note,
        )
        db.add(row)
        cit_rows.append(row)

    # Refresh rolling summary concisely
    prev_summary = conv.summary.strip()
    snippet = f"Q: {user_query[:90]} ({len(cit_rows)} citations)"
    conv.summary = (f"{prev_summary} | {snippet}" if prev_summary else snippet)[-800:]
    db.commit()
    db.refresh(a_msg)
    return u_msg, a_msg, cit_rows


def submit_feedback(
    db: Session,
    ctx: AuthContext,
    message_id: uuid.UUID,
    *,
    rating: int,
    reason: str = "",
    comment: str = "",
) -> Feedback:
    msg = db.get(Message, message_id)
    if not msg:
        raise NotFoundError("Message not found")
    get_owned_conversation(db, ctx, msg.conversation_id)
    fb = Feedback(
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        message_id=msg.id,
        user_id=ctx.user.id,
        rating=1 if rating >= 0 else -1,
        reason=reason[:120],
        comment=comment[:1000],
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return fb
