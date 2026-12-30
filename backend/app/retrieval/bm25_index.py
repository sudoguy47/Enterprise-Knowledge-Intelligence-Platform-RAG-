from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from rank_bm25 import BM25Okapi
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.documents import Document, DocumentChunk, DocumentVersion
from app.observability.metrics import metrics_registry
from app.security.rbac import AccessScope

# Preserve technical tokens, IDs, error codes, standards (ERR-4012, ISO-27001, v2.4.1, OAuth2)
_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:[-_.][A-Za-z0-9]+)*")


def tokenize_technical(text: str) -> list[str]:
    tokens: list[str] = []
    for match in _TOKEN_RE.findall(text.lower()):
        tokens.append(match)
        # Also emit sub-parts for hyphen/underscore codes so partial matches hit
        if "-" in match or "_" in match:
            for part in re.split(r"[-_]", match):
                if len(part) >= 2:
                    tokens.append(part)
    return tokens


@dataclass
class SparseSearchHit:
    chunk_id: str
    document_id: str
    version_id: str
    score: float
    bm25_score: float
    exact_phrase_match: bool
    content: str
    payload: dict[str, Any] = field(default_factory=dict)


def bm25_search(
    db: Session,
    query: str,
    scope: AccessScope,
    *,
    top_k: int = 20,
) -> list[SparseSearchHit]:
    """Run BM25 + exact-phrase + technical-term search strictly over authorized chunks."""
    if scope.restrict_all_docs or not scope.allowed_document_ids or not query.strip():
        return []

    t0 = time.perf_counter()
    org_uuid = uuid.UUID(scope.organization_id)
    ws_uuid = uuid.UUID(scope.workspace_id)
    doc_uuids = [uuid.UUID(d) for d in scope.allowed_document_ids]

    rows = db.execute(
        select(DocumentChunk, Document)
        .join(Document, DocumentChunk.document_id == Document.id)
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .where(
            DocumentChunk.organization_id == org_uuid,
            DocumentChunk.workspace_id == ws_uuid,
            DocumentChunk.document_id.in_(doc_uuids),
            DocumentChunk.is_parent.is_(False),
            Document.is_deleted.is_(False),
            DocumentVersion.is_current.is_(True),
        )
    ).all()

    if not rows:
        return []

    corpus_tokens = [
        tokenize_technical(f"{doc.title} {chunk.section_title} {chunk.content}")
        for chunk, doc in rows
    ]
    bm25 = BM25Okapi(corpus_tokens)
    q_tokens = tokenize_technical(query)
    if not q_tokens:
        return []

    raw_scores = bm25.get_scores(q_tokens)
    q_lower = query.strip().lower()
    tech_terms = re.findall(r"\b[A-Z]{2,}(?:[-_]\d+|\d+)\b|\b[A-Z]{2,6}-\d{2,}\b|\bv\d+\.\d+(?:\.\d+)?\b", query)

    hits: list[SparseSearchHit] = []
    for (chunk, doc), score in zip(rows, raw_scores):
        base = float(score)
        content_lower = chunk.content.lower()
        exact_match = len(q_lower) >= 5 and q_lower in content_lower
        tech_boost = 0.0
        for tt in tech_terms:
            if tt.lower() in content_lower:
                tech_boost += 1.25
        # Title/section match boost
        title_boost = 0.4 if any(t in doc.title.lower() or t in chunk.section_title.lower() for t in q_tokens if len(t) >= 3) else 0.0
        total = max(0.0, base) + (1.5 if exact_match else 0.0) + tech_boost + title_boost
        if total <= 0.0:
            continue
        hits.append(
            SparseSearchHit(
                chunk_id=str(chunk.id),
                document_id=str(chunk.document_id),
                version_id=str(chunk.version_id),
                score=round(total, 6),
                bm25_score=round(max(0.0, base), 6),
                exact_phrase_match=exact_match,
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
                    "exact_phrase_match": exact_match,
                },
            )
        )

    hits.sort(key=lambda h: h.score, reverse=True)
    metrics_registry.observe_ms("sparse_bm25", (time.perf_counter() - t0) * 1000.0)
    return hits[:top_k]
