from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.chunking.base import count_tokens
from app.models.documents import DocumentChunk
from app.retrieval.fusion import deduplicate_chunks
from app.security.prompt_injection import scan_for_prompt_injection, wrap_untrusted_evidence


@dataclass
class AssembledEvidence:
    marker: str  # S1, S2, ...
    chunk_id: str
    document_id: str
    version_id: str
    document_title: str
    filename: str
    page_number: int
    section_title: str
    content: str
    original_excerpt: str
    char_start: int
    char_end: int
    version_number: int
    relevance_score: float
    token_count: int
    injection_flagged: bool = False
    injection_rules: list[str] = field(default_factory=list)


@dataclass
class ContextConflict:
    topic: str
    source_a: str
    snippet_a: str
    source_b: str
    snippet_b: str
    reason: str


@dataclass
class AssembledContext:
    formatted_context: str
    evidence_items: list[AssembledEvidence]
    conflicts: list[ContextConflict]
    total_tokens: int
    budget_tokens: int
    dropped_count: int
    injection_flagged: bool


def _extract_numeric_claims(text: str) -> list[tuple[str, str, str]]:
    """Extract (unit/label, number, sentence) tuples to catch cross-document numeric conflicts."""
    claims: list[tuple[str, str, str]] = []
    for sent in re.split(r"(?<=[.!?])\s+|\n", text):
        if len(sent) < 12 or len(sent) > 260:
            continue
        for m in re.finditer(
            r"\b(\d{1,5}(?:\.\d+)?)\s*(%|days?|hours?|hrs?|minutes?|mins?|seconds?|secs?|months?|years?|ms|GB|TB|USD|\$)\b",
            sent,
            re.I,
        ):
            num = m.group(1)
            unit = m.group(2).lower().rstrip("s")
            claims.append((unit, num, sent.strip()))
    return claims


def detect_conflicts(items: list[AssembledEvidence]) -> list[ContextConflict]:
    """Identify numeric/date/policy conflicts across distinct retrieved documents."""
    conflicts: list[ContextConflict] = []
    seen_pairs: set[tuple[str, str, str]] = set()
    keywords = (
        "retention",
        "rto",
        "rpo",
        "sla",
        "uptime",
        "rotation",
        "timeout",
        "session",
        "backup",
        "latency",
        "notice",
        "penalty",
        "mfa",
        "expiry",
        "expire",
        "encryption",
        "window",
        "budget",
    )

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            if a.document_id == b.document_id:
                continue
            claims_a = _extract_numeric_claims(a.content)
            claims_b = _extract_numeric_claims(b.content)
            for unit_a, num_a, sent_a in claims_a:
                for unit_b, num_b, sent_b in claims_b:
                    if unit_a != unit_b or num_a == num_b:
                        continue
                    shared = [kw for kw in keywords if kw in sent_a.lower() and kw in sent_b.lower()]
                    if not shared:
                        continue
                    topic = shared[0]
                    sig = tuple(sorted([a.marker, b.marker]) + [topic])
                    if sig in seen_pairs:
                        continue
                    seen_pairs.add(sig)
                    conflicts.append(
                        ContextConflict(
                            topic=topic,
                            source_a=f"{a.marker} ({a.document_title}, p.{a.page_number})",
                            snippet_a=sent_a,
                            source_b=f"{b.marker} ({b.document_title}, p.{b.page_number})",
                            snippet_b=sent_b,
                            reason=f"Divergent '{topic}' value: {num_a} {unit_a} vs {num_b} {unit_b}",
                        )
                    )
                    if len(conflicts) >= 5:
                        return conflicts

            # Polarity conflict check (must vs must not on shared policy keyword)
            for kw in keywords:
                sa = re.findall(rf"[^.!?\n]*\b{kw}\b[^.!?\n]*", a.content, re.I)
                sb = re.findall(rf"[^.!?\n]*\b{kw}\b[^.!?\n]*", b.content, re.I)
                if not sa or not sb:
                    continue
                if (
                    re.search(r"\b(must|shall|required|mandatory)\b", sa[0], re.I)
                    and re.search(r"\b(must not|shall not|prohibited|forbidden|not required|optional)\b", sb[0], re.I)
                ) or (
                    re.search(r"\b(must|shall|required|mandatory)\b", sb[0], re.I)
                    and re.search(r"\b(must not|shall not|prohibited|forbidden|not required|optional)\b", sa[0], re.I)
                ):
                    sig = tuple(sorted([a.marker, b.marker]) + [f"pol:{kw}"])
                    if sig not in seen_pairs:
                        seen_pairs.add(sig)
                        conflicts.append(
                            ContextConflict(
                                topic=kw,
                                source_a=f"{a.marker} ({a.document_title}, p.{a.page_number})",
                                snippet_a=sa[0].strip(),
                                source_b=f"{b.marker} ({b.document_title}, p.{b.page_number})",
                                snippet_b=sb[0].strip(),
                                reason=f"Opposing policy directives detected regarding '{kw}'",
                            )
                        )
    return conflicts


def assemble_context(
    db: Session,
    candidates: list[dict[str, Any]],
    *,
    budget_tokens: int = 2600,
    expand_parents: bool = True,
) -> AssembledContext:
    """Deduplicate, expand parent-child context, scan prompt injection, budget tokens, and detect conflicts."""
    deduped = deduplicate_chunks(candidates, jaccard_threshold=0.85)
    evidence: list[AssembledEvidence] = []
    formatted_parts: list[str] = []
    seen_parent_ids: set[str] = set()
    total_tokens = 0
    dropped = 0
    any_injection = False

    for hit in deduped:
        content = hit["content"]
        excerpt = content[:280].strip()
        parent_id = hit.get("parent_chunk_id")
        if expand_parents and parent_id:
            if parent_id in seen_parent_ids:
                continue
            try:
                parent_row = db.get(DocumentChunk, uuid.UUID(str(parent_id)))
                if parent_row and parent_row.content and len(parent_row.content) <= 2600:
                    content = parent_row.content
                    seen_parent_ids.add(parent_id)
            except Exception:
                pass

        marker = f"S{len(evidence) + 1}"
        meta_hdr = (
            f"doc={hit.get('document_title') or hit.get('filename')} | "
            f"file={hit.get('filename')} | ver=v{hit.get('version_number', 1)} | "
            f"page={hit.get('page_number', 1)} | section={hit.get('section_title') or 'Body'}"
        )
        block_text = wrap_untrusted_evidence(marker, meta_hdr, content)
        toks = count_tokens(block_text)

        if evidence and (total_tokens + toks > budget_tokens):
            dropped += 1
            continue

        scan = scan_for_prompt_injection(content)
        if scan.flagged:
            any_injection = True

        score = hit.get("rerank_prob", hit.get("fusion_score", hit.get("dense_score", 0.0)))
        evidence.append(
            AssembledEvidence(
                marker=marker,
                chunk_id=str(hit["chunk_id"]),
                document_id=str(hit["document_id"]),
                version_id=str(hit.get("version_id", "")),
                document_title=str(hit.get("document_title") or hit.get("filename") or "Document"),
                filename=str(hit.get("filename") or "unknown"),
                page_number=int(hit.get("page_number") or 1),
                section_title=str(hit.get("section_title") or ""),
                content=content,
                original_excerpt=excerpt,
                char_start=int(hit.get("char_start") or 0),
                char_end=int(hit.get("char_end") or len(excerpt)),
                version_number=int(hit.get("version_number") or 1),
                relevance_score=round(float(score or 0.0), 4),
                token_count=toks,
                injection_flagged=scan.flagged,
                injection_rules=scan.matched_rules,
            )
        )
        formatted_parts.append(block_text)
        total_tokens += toks

    conflicts = detect_conflicts(evidence)
    return AssembledContext(
        formatted_context="\n\n".join(formatted_parts),
        evidence_items=evidence,
        conflicts=conflicts,
        total_tokens=total_tokens,
        budget_tokens=budget_tokens,
        dropped_count=dropped,
        injection_flagged=any_injection,
    )
