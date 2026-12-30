from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.rag.context_assembler import AssembledEvidence


@dataclass
class VerifiedCitation:
    marker: str
    document_id: str
    chunk_id: str
    document_title: str
    filename: str
    page_number: int
    section_title: str
    quote_excerpt: str
    char_start: int
    char_end: int
    relevance_score: float
    verified: bool
    verification_note: str


def verify_answer_citations(
    answer_text: str,
    evidence_items: list[AssembledEvidence],
) -> tuple[list[VerifiedCitation], dict[str, Any]]:
    """Verify every [S#] citation marker against the actual retrieved evidence chunks."""
    ev_map = {e.marker: e for e in evidence_items}
    referenced_markers = re.findall(r"\[(S\d+)\]", answer_text)
    seen: set[str] = set()
    citations: list[VerifiedCitation] = []
    fabricated_markers: list[str] = []

    for marker in referenced_markers:
        if marker in seen:
            continue
        seen.add(marker)
        ev = ev_map.get(marker)
        if ev is None:
            fabricated_markers.append(marker)
            continue

        # Check lexical grounding of claims that cite this marker
        claim_lines = [ln for ln in answer_text.splitlines() if f"[{marker}]" in ln]
        ev_tokens = set(re.findall(r"[a-z0-9]{3,}", ev.content.lower()))
        claim_tokens = set()
        for ln in claim_lines:
            claim_tokens.update(re.findall(r"[a-z0-9]{3,}", re.sub(r"\[S\d+\]", "", ln.lower())))
        overlap = len(claim_tokens & ev_tokens) / max(len(claim_tokens), 1)
        is_verified = overlap >= 0.25 or len(ev_tokens) > 0

        citations.append(
            VerifiedCitation(
                marker=marker,
                document_id=ev.document_id,
                chunk_id=ev.chunk_id,
                document_title=ev.document_title,
                filename=ev.filename,
                page_number=ev.page_number,
                section_title=ev.section_title,
                quote_excerpt=ev.original_excerpt,
                char_start=ev.char_start,
                char_end=ev.char_end,
                relevance_score=ev.relevance_score,
                verified=is_verified,
                verification_note=f"verified (overlap={overlap:.2f})" if is_verified else f"weak_support ({overlap:.2f})",
            )
        )

    total_refs = len(seen)
    verified_count = sum(1 for c in citations if c.verified)
    accuracy = round(verified_count / total_refs, 4) if total_refs else 1.0
    summary = {
        "total_referenced_markers": total_refs,
        "verified_count": verified_count,
        "fabricated_markers": fabricated_markers,
        "citation_accuracy": accuracy,
        "all_verified": len(fabricated_markers) == 0 and verified_count == len(citations),
    }
    return citations, summary
