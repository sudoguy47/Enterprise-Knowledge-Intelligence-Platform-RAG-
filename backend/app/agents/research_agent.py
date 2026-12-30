from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.documents import Document, DocumentChunk
from app.security.dependencies import AuthContext, assert_document_access


def decompose_research_query(query: str) -> list[str]:
    """Decompose complex multi-part/multi-hop enterprise queries into focused sub-queries."""
    parts: list[str] = []
    # Split on explicit conjunctions, semicolons, or numbered clauses
    for seg in re.split(r"[;?]\s+|\b(?:and also|additionally|furthermore|as well as)\b|\s+and\s+(?=(?:how|what|which|who|when|where|why|compare))", query, flags=re.I):
        cleaned = seg.strip(" ,.;:?")
        if len(cleaned) >= 12 and cleaned.lower() != query.lower().strip(" ?."):
            parts.append(cleaned)
    if not parts and " vs " in query.lower():
        lhs, rhs = re.split(r"\bvs\.?\b|\bversus\b", query, maxsplit=1, flags=re.I)
        parts.extend([lhs.strip(), rhs.strip()])
    return parts[:4]


def summarize_document(db: Session, ctx: AuthContext, document_id: uuid.UUID) -> dict[str, Any]:
    """Hierarchical section-aware document summarization without needing external API keys."""
    doc = db.get(Document, document_id)
    if not doc:
        from app.core.exceptions import NotFoundError
        raise NotFoundError("Document not found")
    assert_document_access(db, ctx, doc)

    chunks = db.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == doc.id, DocumentChunk.is_parent.is_(False))
        .order_by(DocumentChunk.chunk_index.asc())
        .limit(40)
    ).all()

    sections: dict[str, list[str]] = {}
    for c in chunks:
        sec = c.section_title or f"Page {c.page_number or 1}"
        sections.setdefault(sec, []).append(c.content)

    section_summaries: list[dict[str, str]] = []
    key_bullets: list[str] = []
    for sec, texts in list(sections.items())[:10]:
        joined = " ".join(texts)
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", joined) if len(s.strip()) >= 25]
        lead = sents[0][:280] if sents else joined[:280]
        section_summaries.append({"section": sec, "summary": lead})
        if len(key_bullets) < 6:
            key_bullets.append(f"**{sec}**: {lead}")

    return {
        "document_id": str(doc.id),
        "title": doc.title,
        "filename": doc.original_filename,
        "category": doc.category,
        "page_count": doc.page_count,
        "chunk_count": doc.chunk_count,
        "summary_markdown": "\n".join(f"- {b}" for b in key_bullets) if key_bullets else "Document has no indexed text.",
        "sections": section_summaries,
        "provider": "local_extractive",
    }


def compare_documents(
    db: Session, ctx: AuthContext, document_id_a: uuid.UUID, document_id_b: uuid.UUID
) -> dict[str, Any]:
    """Cross-document comparison extracting shared topics, unique topics, and numeric divergences."""
    doc_a = db.get(Document, document_id_a)
    doc_b = db.get(Document, document_id_b)
    if not doc_a or not doc_b:
        from app.core.exceptions import NotFoundError
        raise NotFoundError("One or both documents not found")
    assert_document_access(db, ctx, doc_a)
    assert_document_access(db, ctx, doc_b)

    chunks_a = db.scalars(
        select(DocumentChunk).where(DocumentChunk.document_id == doc_a.id, DocumentChunk.is_parent.is_(False))
    ).all()
    chunks_b = db.scalars(
        select(DocumentChunk).where(DocumentChunk.document_id == doc_b.id, DocumentChunk.is_parent.is_(False))
    ).all()

    text_a = "\n".join(c.content for c in chunks_a)
    text_b = "\n".join(c.content for c in chunks_b)

    stop = {"the", "and", "for", "that", "this", "with", "are", "from", "will", "must", "shall", "have", "not", "all", "can", "per"}
    terms_a = {t for t in re.findall(r"[a-z0-9][a-z0-9\-_]{3,}", text_a.lower()) if t not in stop}
    terms_b = {t for t in re.findall(r"[a-z0-9][a-z0-9\-_]{3,}", text_b.lower()) if t not in stop}
    shared = sorted(terms_a & terms_b)[:20]
    only_a = sorted(terms_a - terms_b)[:15]
    only_b = sorted(terms_b - terms_a)[:15]

    from app.rag.context_assembler import AssembledEvidence, detect_conflicts

    ev_a = AssembledEvidence(
        marker="S1",
        chunk_id=str(chunks_a[0].id) if chunks_a else "",
        document_id=str(doc_a.id),
        version_id="",
        document_title=doc_a.title,
        filename=doc_a.original_filename,
        page_number=1,
        section_title="Full",
        content=text_a[:5000],
        original_excerpt=text_a[:200],
        char_start=0,
        char_end=200,
        version_number=doc_a.current_version_number,
        relevance_score=1.0,
        token_count=0,
    )
    ev_b = AssembledEvidence(
        marker="S2",
        chunk_id=str(chunks_b[0].id) if chunks_b else "",
        document_id=str(doc_b.id),
        version_id="",
        document_title=doc_b.title,
        filename=doc_b.original_filename,
        page_number=1,
        section_title="Full",
        content=text_b[:5000],
        original_excerpt=text_b[:200],
        char_start=0,
        char_end=200,
        version_number=doc_b.current_version_number,
        relevance_score=1.0,
        token_count=0,
    )
    conflicts = [c.__dict__ for c in detect_conflicts([ev_a, ev_b])]

    union = len(terms_a | terms_b) or 1
    return {
        "document_a": {"id": str(doc_a.id), "title": doc_a.title, "category": doc_a.category, "chunk_count": doc_a.chunk_count, "version": doc_a.current_version_number},
        "document_b": {"id": str(doc_b.id), "title": doc_b.title, "category": doc_b.category, "chunk_count": doc_b.chunk_count, "version": doc_b.current_version_number},
        "jaccard_similarity": round(len(terms_a & terms_b) / union, 4),
        "shared_terms": shared,
        "unique_to_a": only_a,
        "unique_to_b": only_b,
        "conflicts": conflicts,
        "provider": "local_extractive",
    }
