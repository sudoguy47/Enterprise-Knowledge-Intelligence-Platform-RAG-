from __future__ import annotations

import re
import uuid
from collections import deque
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.models.documents import Document, DocumentChunk
from app.models.knowledge_graph import KGEntity, KGEntityMention, KGRelationship
from app.security.rbac import AccessScope

# Structured entity patterns for enterprise technical/policy knowledge graphs
_ENTITY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("STANDARD", re.compile(r"\b(ISO[- ]?27001|SOC\s?2(?:\s+Type\s+II)?|GDPR|HIPAA|PCI[- ]?DSS|NIST\s+CSF|FedRAMP)\b", re.I)),
    ("METRIC", re.compile(r"\b(RTO|RPO|SLA|SLO|MTTR|MTTD|P95|P99|ARR|MRR)\b")),
    ("PROTOCOL", re.compile(r"\b(OAuth\s?2(?:\.0)?|OIDC|SAML\s?2(?:\.0)?|TLS\s?1\.\d|AES-256|JWT|mTLS|gRPC|RBAC|MFA)\b", re.I)),
    ("SYSTEM", re.compile(r"\b([A-Z][a-zA-Z0-9]+(?:Service|Gateway|Engine|Cluster|DB|Database|API|Platform|Vault|Pipeline|Portal|Ledger|Index|Broker))\b")),
    ("CODE", re.compile(r"\b([A-Z]{2,5}-\d{3,5})\b")),
    ("ROLE", re.compile(r"\b(CISO|CTO|SRE(?:\s+Team)?|Security\s+Team|Org\s+Admin|Workspace\s+Admin|On-Call\s+Engineer|Data\s+Protection\s+Officer)\b", re.I)),
]

_REL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("DEPENDS_ON", re.compile(r"(.{3,60}?)\s+(?:depends on|relies on|requires|uses)\s+(.{3,60})", re.I)),
    ("GOVERNS", re.compile(r"(.{3,60}?)\s+(?:governs|enforces|mandates|regulates|supersedes|replaces)\s+(.{3,60})", re.I)),
    ("OWNED_BY", re.compile(r"(.{3,60}?)\s+(?:is owned by|managed by|maintained by|operated by)\s+(.{3,60})", re.I)),
    ("INTEGRATES_WITH", re.compile(r"(.{3,60}?)\s+(?:integrates with|connects to|syncs with|exports to)\s+(.{3,60})", re.I)),
    ("DEFINES", re.compile(r"(.{3,60}?)\s+(?:defines|specifies|establishes|targets)\s+(.{3,60})", re.I)),
]


def _canonicalize(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower()).strip(".,;:()[]{}")


def extract_entities_from_text(text: str) -> list[tuple[str, str]]:
    found: dict[tuple[str, str], str] = {}
    for etype, pat in _ENTITY_PATTERNS:
        for m in pat.finditer(text):
            raw = m.group(1).strip()
            canon = _canonicalize(raw)
            if 2 <= len(canon) <= 80:
                found[(canon, etype)] = raw
    return [(raw, etype) for (_canon, etype), raw in found.items()]


def _get_or_create_entity(
    db: Session,
    *,
    organization_id: uuid.UUID,
    workspace_id: uuid.UUID,
    name: str,
    entity_type: str,
) -> KGEntity:
    canon = _canonicalize(name)
    ent = db.scalar(
        select(KGEntity).where(
            KGEntity.workspace_id == workspace_id,
            KGEntity.canonical_name == canon,
            KGEntity.entity_type == entity_type,
        )
    )
    if ent is None:
        ent = KGEntity(
            organization_id=organization_id,
            workspace_id=workspace_id,
            name=name[:220],
            canonical_name=canon[:220],
            entity_type=entity_type,
            aliases=[name] if name else [],
            mention_count=1,
        )
        db.add(ent)
        db.flush()
    else:
        ent.mention_count += 1
        if name and name not in ent.aliases and len(ent.aliases) < 12:
            ent.aliases = [*ent.aliases, name]
    return ent


def index_document_graph(
    db: Session,
    *,
    organization_id: uuid.UUID,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    chunks: list[DocumentChunk],
) -> dict[str, int]:
    """Extract entities & relationships from document chunks into PostgreSQL Knowledge Graph."""
    # Clean prior graph rows for this document (idempotent re-index)
    db.execute(delete(KGRelationship).where(KGRelationship.document_id == document_id))
    db.execute(delete(KGEntityMention).where(KGEntityMention.document_id == document_id))
    db.flush()

    entities_seen = 0
    rels_created = 0

    for chunk in chunks:
        if chunk.is_parent:
            continue
        extracted = extract_entities_from_text(chunk.content)
        chunk_entities: list[KGEntity] = []
        for raw_name, etype in extracted[:20]:
            ent = _get_or_create_entity(
                db,
                organization_id=organization_id,
                workspace_id=workspace_id,
                name=raw_name,
                entity_type=etype,
            )
            chunk_entities.append(ent)
            db.add(
                KGEntityMention(
                    entity_id=ent.id,
                    document_id=document_id,
                    chunk_id=chunk.id,
                    surface_form=raw_name[:220],
                )
            )
            entities_seen += 1

        # Extract directional sentence-level relationships linking co-occurring entities
        for sent in re.split(r"(?<=[.!?])\s+|\n", chunk.content):
            s_low = sent.lower()
            matched_ents = [e for e in chunk_entities if e.canonical_name in s_low]
            if len(matched_ents) < 2:
                continue
            rel_type = "RELATED_TO"
            for rtype, rpat in _REL_PATTERNS:
                if rpat.search(sent):
                    rel_type = rtype
                    break
            # Link sequentially in sentence appearance order
            ordered = sorted(
                {e.id: e for e in matched_ents}.values(),
                key=lambda e: s_low.find(e.canonical_name),
            )
            for src, tgt in zip(ordered, ordered[1:]):
                if src.id == tgt.id:
                    continue
                exists = db.scalar(
                    select(KGRelationship.id).where(
                        KGRelationship.workspace_id == workspace_id,
                        KGRelationship.source_entity_id == src.id,
                        KGRelationship.target_entity_id == tgt.id,
                        KGRelationship.relation_type == rel_type,
                        KGRelationship.document_id == document_id,
                    )
                )
                if not exists:
                    db.add(
                        KGRelationship(
                            organization_id=organization_id,
                            workspace_id=workspace_id,
                            source_entity_id=src.id,
                            target_entity_id=tgt.id,
                            relation_type=rel_type,
                            document_id=document_id,
                            chunk_id=chunk.id,
                            evidence_text=sent.strip()[:400],
                            confidence=0.82 if rel_type != "RELATED_TO" else 0.55,
                        )
                    )
                    rels_created += 1

    db.flush()
    return {"mentions_indexed": entities_seen, "relationships_created": rels_created}


def retrieve_graph_context(
    db: Session,
    query: str,
    scope: AccessScope,
    *,
    max_hops: int = 2,
    limit: int = 10,
) -> dict[str, Any]:
    """ACL-filtered multi-hop BFS traversal over tenant Knowledge Graph."""
    if scope.restrict_all_docs or not scope.allowed_document_ids:
        return {"entities": [], "relationships": [], "chunks": []}

    ws_uuid = uuid.UUID(scope.workspace_id)
    allowed_doc_uuids = [uuid.UUID(d) for d in scope.allowed_document_ids]

    q_lower = query.lower()
    q_terms = {t for t in re.findall(r"[a-z0-9][a-z0-9\-_]{2,}", q_lower)}
    all_entities = db.scalars(
        select(KGEntity).where(KGEntity.workspace_id == ws_uuid).limit(500)
    ).all()

    seed_entities: list[KGEntity] = []
    for ent in all_entities:
        if ent.canonical_name in q_lower or any(t == ent.canonical_name or t in ent.canonical_name.split() for t in q_terms):
            seed_entities.append(ent)

    if not seed_entities:
        return {"entities": [], "relationships": [], "chunks": []}

    visited_entities: dict[uuid.UUID, KGEntity] = {e.id: e for e in seed_entities[:12]}
    frontier = deque((e.id, 0) for e in seed_entities[:12])
    collected_rels: list[KGRelationship] = []
    seen_rel_ids: set[uuid.UUID] = set()

    # Pre-retrieval ACL enforcement: ONLY traverse edges backed by authorized documents!
    while frontier:
        eid, depth = frontier.popleft()
        if depth >= max_hops:
            continue
        rels = db.scalars(
            select(KGRelationship).where(
                KGRelationship.workspace_id == ws_uuid,
                KGRelationship.document_id.in_(allowed_doc_uuids),
                or_(
                    KGRelationship.source_entity_id == eid,
                    KGRelationship.target_entity_id == eid,
                ),
            )
        ).all()
        for r in rels:
            if r.id not in seen_rel_ids:
                seen_rel_ids.add(r.id)
                collected_rels.append(r)
            neighbor_id = r.target_entity_id if r.source_entity_id == eid else r.source_entity_id
            if neighbor_id not in visited_entities and len(visited_entities) < 40:
                n_ent = db.get(KGEntity, neighbor_id)
                if n_ent:
                    visited_entities[n_ent.id] = n_ent
                    frontier.append((n_ent.id, depth + 1))

    # Collect authorized backing chunks scored by entity/edge overlap
    chunk_scores: dict[uuid.UUID, float] = {}
    for r in collected_rels:
        if r.chunk_id:
            chunk_scores[r.chunk_id] = chunk_scores.get(r.chunk_id, 0.0) + r.confidence

    mentions = db.scalars(
        select(KGEntityMention).where(
            KGEntityMention.entity_id.in_(list(visited_entities.keys())),
            KGEntityMention.document_id.in_(allowed_doc_uuids),
        )
    ).all()
    for m in mentions:
        chunk_scores[m.chunk_id] = chunk_scores.get(m.chunk_id, 0.0) + 0.3

    top_chunk_ids = [cid for cid, _ in sorted(chunk_scores.items(), key=lambda x: x[1], reverse=True)[:limit]]
    chunk_hits: list[dict[str, Any]] = []
    if top_chunk_ids:
        rows = db.execute(
            select(DocumentChunk, Document)
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(
                DocumentChunk.id.in_(top_chunk_ids),
                DocumentChunk.document_id.in_(allowed_doc_uuids),
                Document.is_deleted.is_(False),
            )
        ).all()
        for chunk, doc in rows:
            chunk_hits.append(
                {
                    "chunk_id": str(chunk.id),
                    "document_id": str(chunk.document_id),
                    "version_id": str(chunk.version_id),
                    "content": chunk.content,
                    "document_title": doc.title,
                    "filename": doc.original_filename,
                    "page_number": chunk.page_number or 1,
                    "section_title": chunk.section_title,
                    "heading_hierarchy": chunk.heading_hierarchy,
                    "chunk_index": chunk.chunk_index,
                    "char_start": chunk.char_start,
                    "char_end": chunk.char_end,
                    "graph_score": round(chunk_scores.get(chunk.id, 0.3), 4),
                    "metadata": {"source": "knowledge_graph"},
                }
            )
        chunk_hits.sort(key=lambda x: x["graph_score"], reverse=True)

    rel_dicts = [
        {
            "id": str(r.id),
            "source": visited_entities[r.source_entity_id].name if r.source_entity_id in visited_entities else str(r.source_entity_id),
            "target": visited_entities[r.target_entity_id].name if r.target_entity_id in visited_entities else str(r.target_entity_id),
            "relation_type": r.relation_type,
            "document_id": str(r.document_id),
            "evidence_text": r.evidence_text,
            "confidence": r.confidence,
        }
        for r in collected_rels[:40]
    ]
    ent_dicts = [
        {
            "id": str(e.id),
            "name": e.name,
            "entity_type": e.entity_type,
            "mention_count": e.mention_count,
            "aliases": e.aliases,
        }
        for e in visited_entities.values()
    ]
    return {"entities": ent_dicts, "relationships": rel_dicts, "chunks": chunk_hits}


def get_workspace_graph_overview(db: Session, scope: AccessScope, limit: int = 120) -> dict[str, Any]:
    """Return ACL-filtered graph nodes and edges for the Knowledge Base explorer UI."""
    if scope.restrict_all_docs or not scope.allowed_document_ids:
        return {"nodes": [], "edges": [], "stats": {"entity_count": 0, "relationship_count": 0}}
    ws_uuid = uuid.UUID(scope.workspace_id)
    allowed_doc_uuids = [uuid.UUID(d) for d in scope.allowed_document_ids]

    rels = db.scalars(
        select(KGRelationship)
        .where(
            KGRelationship.workspace_id == ws_uuid,
            KGRelationship.document_id.in_(allowed_doc_uuids),
        )
        .limit(limit)
    ).all()
    ent_ids = {r.source_entity_id for r in rels} | {r.target_entity_id for r in rels}
    entities = (
        db.scalars(select(KGEntity).where(KGEntity.id.in_(list(ent_ids)))).all()
        if ent_ids
        else db.scalars(select(KGEntity).where(KGEntity.workspace_id == ws_uuid).limit(limit)).all()
    )
    ent_map = {e.id: e for e in entities}
    return {
        "nodes": [
            {
                "id": str(e.id),
                "name": e.name,
                "entity_type": e.entity_type,
                "mention_count": e.mention_count,
            }
            for e in entities
        ],
        "edges": [
            {
                "id": str(r.id),
                "source": str(r.source_entity_id),
                "source_name": ent_map[r.source_entity_id].name if r.source_entity_id in ent_map else "",
                "target": str(r.target_entity_id),
                "target_name": ent_map[r.target_entity_id].name if r.target_entity_id in ent_map else "",
                "relation_type": r.relation_type,
                "document_id": str(r.document_id),
                "evidence_text": r.evidence_text,
            }
            for r in rels
        ],
        "stats": {"entity_count": len(entities), "relationship_count": len(rels)},
    }
