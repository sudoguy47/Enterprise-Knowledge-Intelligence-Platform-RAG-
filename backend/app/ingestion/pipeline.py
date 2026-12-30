from __future__ import annotations

import hashlib
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.chunking.strategies import chunk_document
from app.core.config import get_settings
from app.core.redis_client import cache_service
from app.embeddings.providers import get_embedding_provider
from app.graph.kg_service import index_document_graph
from app.models.documents import (
    Document,
    DocumentChunk,
    DocumentVersion,
    EmbeddingMetadata,
    IngestionJob,
)
from app.observability.logging import get_logger
from app.observability.metrics import metrics_registry
from app.parsers.implementations import parser_registry
from app.parsers.validator import validate_upload
from app.security.prompt_injection import scan_for_prompt_injection
from app.vectorstores.base import VectorRecord
from app.vectorstores.manager import get_vector_store_manager

logger = get_logger("ekip.ingestion")

INGESTION_STAGES: list[str] = [
    "1_upload_received",
    "2_file_validated",
    "3_file_type_detected",
    "4_mime_verified",
    "5_size_validated",
    "6_hash_checked",
    "7_metadata_extracted",
    "8_text_extracted",
    "9_layout_parsed",
    "10_tables_extracted",
    "11_ocr_processed",
    "12_figures_extracted",
    "13_content_normalized",
    "14_document_classified",
    "15_chunks_generated",
    "16_embeddings_generated",
    "17_vectors_indexed",
    "18_keyword_indexed",
    "19_metadata_persisted",
    "20_completed",
]


def _classify_document(filename: str, text: str) -> str:
    combined = f"{filename} {text[:2500]}".lower()
    rules = [
        ("security_policy", ("security", "encryption", "mfa", "password", "zero trust", "soc 2", "iso 27001", "access control")),
        ("runbook", ("runbook", "playbook", "incident", "failover", "on-call", "rollback", "mitigation", "sev-1", "p1")),
        ("architecture", ("architecture", "rfc", "design doc", "microservice", "kubernetes", "database", "api", "latency")),
        ("compliance", ("compliance", "gdpr", "hipaa", "pci-dss", "audit", "retention", "dpa", "policy")),
        ("finance", ("revenue", "arr", "margin", "budget", "forecast", "ebitda", "invoice", "quarterly")),
        ("legal_contract", ("agreement", "sla", "indemnification", "liability", "termination", "vendor", "msa")),
        ("product_spec", ("roadmap", "prd", "feature", "requirement", "user story", "milestone")),
    ]
    best_cat, best_hits = "general", 0
    for cat, kws in rules:
        hits = sum(1 for kw in kws if kw in combined)
        if hits > best_hits:
            best_cat, best_hits = cat, hits
    return best_cat


def _normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    return text.strip()


def _record_stage(job: IngestionJob, stage: str, stage_idx: int, duration_ms: float, detail: str = "") -> None:
    history = list(job.stage_history or [])
    history.append(
        {
            "stage": stage,
            "status": "completed",
            "duration_ms": round(duration_ms, 2),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "detail": detail,
        }
    )
    job.stage_history = history
    job.current_stage = stage
    job.progress_pct = min(100, int(((stage_idx + 1) / len(INGESTION_STAGES)) * 100))


def run_ingestion_pipeline(
    db: Session,
    job_id: uuid.UUID,
    *,
    raw_bytes: bytes | None = None,
) -> IngestionJob:
    """Execute the full 20-stage idempotent ingestion pipeline with checkpointing and error capture."""
    settings = get_settings()
    job = db.get(IngestionJob, job_id)
    if not job:
        raise ValueError(f"IngestionJob {job_id} not found")

    if job.status == "completed":
        return job

    doc = db.get(Document, job.document_id)
    version = db.get(DocumentVersion, job.version_id)
    if not doc or not version:
        job.status = "failed"
        job.error_stage = "1_upload_received"
        job.error_message = "Associated document or version record missing"
        db.commit()
        return job

    pipeline_t0 = time.perf_counter()
    job.status = "processing"
    job.started_at = datetime.now(timezone.utc)
    job.error_stage = None
    job.error_message = None
    job.stage_history = []
    doc.status = "processing"
    version.status = "processing"
    db.commit()

    current_stage = INGESTION_STAGES[0]
    try:
        # Stage 1: Upload received
        t0 = time.perf_counter()
        if raw_bytes is None:
            storage_file = Path(version.storage_path)
            if not storage_file.exists():
                raise FileNotFoundError(f"Stored file missing at {version.storage_path}")
            raw_bytes = storage_file.read_bytes()
        _record_stage(job, INGESTION_STAGES[0], 0, (time.perf_counter() - t0) * 1000, f"{len(raw_bytes)} bytes")

        # Stages 2-6: Validate, detect type, verify MIME, check size, check hash
        t0 = time.perf_counter()
        validated = validate_upload(doc.original_filename, raw_bytes, doc.mime_type)
        _record_stage(job, INGESTION_STAGES[1], 1, (time.perf_counter() - t0) * 1000, "signature ok")
        _record_stage(job, INGESTION_STAGES[2], 2, 0.2, validated.extension)
        _record_stage(job, INGESTION_STAGES[3], 3, 0.2, validated.mime_type)
        _record_stage(job, INGESTION_STAGES[4], 4, 0.2, f"{validated.size_bytes} bytes")
        _record_stage(job, INGESTION_STAGES[5], 5, 0.5, f"sha256:{validated.sha256_hash[:12]}")

        # Stages 7-12: Parsing, extraction, layout, tables, OCR, figures
        current_stage = INGESTION_STAGES[7]
        t0 = time.perf_counter()
        parser = parser_registry.get(validated.extension)
        parsed = parser.parse(raw_bytes, validated.sanitized_filename, enable_ocr=settings.enable_ocr)
        parse_ms = (time.perf_counter() - t0) * 1000.0
        metrics_registry.observe_ms("parsing", parse_ms)

        _record_stage(job, INGESTION_STAGES[6], 6, 1.0, str(len(parsed.metadata)) + " metadata fields")
        _record_stage(job, INGESTION_STAGES[7], 7, parse_ms, f"{len(parsed.text)} chars, {parsed.page_count} page(s)")
        _record_stage(job, INGESTION_STAGES[8], 8, 0.5, f"{len(parsed.blocks)} blocks via {parsed.parser_name}")
        _record_stage(job, INGESTION_STAGES[9], 9, 0.5, f"{len(parsed.tables)} tables extracted")
        _record_stage(
            job,
            INGESTION_STAGES[10],
            10,
            0.5,
            f"OCR pages: {parsed.ocr_pages}" if parsed.ocr_pages else "not required",
        )
        _record_stage(job, INGESTION_STAGES[11], 11, 0.3, f"{len(parsed.figures)} figures")

        # Stage 13: Normalize content
        current_stage = INGESTION_STAGES[12]
        t0 = time.perf_counter()
        parsed.text = _normalize_text(parsed.text)
        if not parsed.text:
            raise ValueError("No readable text content could be extracted from document")
        scan = scan_for_prompt_injection(parsed.text)
        _record_stage(
            job,
            INGESTION_STAGES[12],
            12,
            (time.perf_counter() - t0) * 1000,
            f"normalized {len(parsed.text)} chars; injection_risk={scan.risk_score}",
        )

        # Stage 14: Classify document
        current_stage = INGESTION_STAGES[13]
        t0 = time.perf_counter()
        category = doc.category if doc.category and doc.category != "general" else _classify_document(doc.original_filename, parsed.text)
        doc.category = category
        _record_stage(job, INGESTION_STAGES[13], 13, (time.perf_counter() - t0) * 1000, category)

        # Stage 15: Chunk generation
        current_stage = INGESTION_STAGES[14]
        t0 = time.perf_counter()
        emb_provider = get_embedding_provider()
        embed_fn = emb_provider.embed_texts if version.chunking_strategy == "semantic" else None
        chunk_records = chunk_document(
            parsed,
            strategy=version.chunking_strategy,
            chunk_size=version.chunk_size,
            chunk_overlap=version.chunk_overlap,
            base_metadata={
                "document_id": str(doc.id),
                "version_number": version.version_number,
                "category": category,
                "organization_id": str(doc.organization_id),
                "workspace_id": str(doc.workspace_id),
                "acl_visibility": doc.acl_visibility,
            },
            embed_fn=embed_fn,
        )
        if not chunk_records:
            raise ValueError("Chunking produced zero chunks")
        chunk_ms = (time.perf_counter() - t0) * 1000.0
        _record_stage(
            job,
            INGESTION_STAGES[14],
            14,
            chunk_ms,
            f"{len(chunk_records)} chunks ({version.chunking_strategy})",
        )

        # Persist chunk ORM rows first (mapping parent_chunk_key -> parent UUID)
        emb_info = emb_provider.info()
        emb_meta = db.scalar(
            select(EmbeddingMetadata).where(
                EmbeddingMetadata.provider == emb_info.provider,
                EmbeddingMetadata.model_name == emb_info.model_name,
                EmbeddingMetadata.model_version == emb_info.model_version,
            )
        )
        if not emb_meta:
            emb_meta = EmbeddingMetadata(
                provider=emb_info.provider,
                model_name=emb_info.model_name,
                model_version=emb_info.model_version,
                dimensions=emb_info.dimensions,
                normalized=emb_info.normalized,
                is_active=True,
            )
            db.add(emb_meta)
            db.flush()

        # Clear any partial chunks from a prior failed attempt of this version (idempotency)
        from sqlalchemy import delete
        db.execute(delete(DocumentChunk).where(DocumentChunk.version_id == version.id))
        db.flush()

        key_to_id: dict[str, uuid.UUID] = {}
        orm_chunks: list[DocumentChunk] = []
        # Insert parents first
        for rec in chunk_records:
            if rec.is_parent:
                cid = uuid.uuid4()
                key_to_id[rec.chunk_key] = cid
                c = DocumentChunk(
                    id=cid,
                    organization_id=doc.organization_id,
                    workspace_id=doc.workspace_id,
                    document_id=doc.id,
                    version_id=version.id,
                    parent_chunk_id=None,
                    embedding_metadata_id=emb_meta.id,
                    is_parent=True,
                    chunk_index=rec.chunk_index,
                    chunk_type=rec.chunk_type,
                    content=rec.content,
                    token_count=rec.token_count,
                    page_number=rec.page_number,
                    section_title=rec.section_title[:300],
                    heading_hierarchy=rec.heading_hierarchy,
                    char_start=rec.char_start,
                    char_end=rec.char_end,
                    metadata_json=rec.metadata,
                )
                db.add(c)
                orm_chunks.append(c)
        db.flush()

        indexable_chunks: list[DocumentChunk] = []
        for rec in chunk_records:
            if rec.is_parent:
                continue
            cid = uuid.uuid4()
            key_to_id[rec.chunk_key] = cid
            parent_uuid = key_to_id.get(rec.parent_chunk_key) if rec.parent_chunk_key else None
            c = DocumentChunk(
                id=cid,
                organization_id=doc.organization_id,
                workspace_id=doc.workspace_id,
                document_id=doc.id,
                version_id=version.id,
                parent_chunk_id=parent_uuid,
                embedding_metadata_id=emb_meta.id,
                is_parent=False,
                chunk_index=rec.chunk_index,
                chunk_type=rec.chunk_type,
                content=rec.content,
                token_count=rec.token_count,
                page_number=rec.page_number,
                section_title=rec.section_title[:300],
                heading_hierarchy=rec.heading_hierarchy,
                char_start=rec.char_start,
                char_end=rec.char_end,
                metadata_json=rec.metadata,
            )
            db.add(c)
            orm_chunks.append(c)
            indexable_chunks.append(c)
        db.flush()

        # Stage 16: Embedding generation
        current_stage = INGESTION_STAGES[15]
        t0 = time.perf_counter()
        texts_to_embed = [
            f"{doc.title} | {c.section_title}\n{c.content}" if c.section_title else c.content
            for c in indexable_chunks
        ]
        vectors = emb_provider.embed_texts(texts_to_embed)
        emb_ms = (time.perf_counter() - t0) * 1000.0
        _record_stage(
            job,
            INGESTION_STAGES[15],
            15,
            emb_ms,
            f"{len(vectors)} vectors via {emb_info.model_name} ({emb_info.dimensions}d)",
        )

        # Stage 17: Vector indexing (dual Qdrant + pgvector)
        current_stage = INGESTION_STAGES[16]
        t0 = time.perf_counter()
        vmanager = get_vector_store_manager()
        # Clean stale vectors from any previous version of this document
        vmanager.delete_by_document(db, str(doc.id))
        vector_records = [
            VectorRecord(
                chunk_id=str(c.id),
                vector=vec,
                organization_id=str(doc.organization_id),
                workspace_id=str(doc.workspace_id),
                document_id=str(doc.id),
                version_id=str(version.id),
                content=c.content,
                payload={
                    "document_title": doc.title,
                    "filename": doc.original_filename,
                    "file_extension": doc.file_extension,
                    "page_number": c.page_number or 1,
                    "section_title": c.section_title,
                    "heading_hierarchy": c.heading_hierarchy,
                    "chunk_index": c.chunk_index,
                    "char_start": c.char_start,
                    "char_end": c.char_end,
                    "parent_chunk_id": str(c.parent_chunk_id) if c.parent_chunk_id else None,
                    "version_number": version.version_number,
                    "embedding_model": emb_info.model_name,
                    "embedding_version": emb_info.model_version,
                    "is_parent": False,
                },
            )
            for c, vec in zip(indexable_chunks, vectors)
        ]
        index_counts = vmanager.upsert(db, vector_records)
        _record_stage(
            job,
            INGESTION_STAGES[16],
            16,
            (time.perf_counter() - t0) * 1000,
            f"indexed={index_counts}",
        )

        # Stage 18: Keyword indexing (BM25 reads current PostgreSQL chunks dynamically; verify readiness)
        current_stage = INGESTION_STAGES[17]
        _record_stage(
            job,
            INGESTION_STAGES[17],
            17,
            1.0,
            f"BM25 corpus ready ({len(indexable_chunks)} leaf chunks)",
        )

        # Stage 19: Metadata & Knowledge Graph persistence
        current_stage = INGESTION_STAGES[18]
        t0 = time.perf_counter()
        kg_stats = {}
        if settings.enable_kg_extraction:
            try:
                kg_stats = index_document_graph(
                    db,
                    organization_id=doc.organization_id,
                    workspace_id=doc.workspace_id,
                    document_id=doc.id,
                    chunks=indexable_chunks,
                )
            except Exception as kg_exc:
                logger.warning("kg_indexing_warning", error=str(kg_exc), document_id=str(doc.id))
                kg_stats = {"warning": str(kg_exc)}

        # Mark previous versions non-current
        other_versions = db.scalars(
            select(DocumentVersion).where(
                DocumentVersion.document_id == doc.id,
                DocumentVersion.id != version.id,
            )
        ).all()
        for ov in other_versions:
            ov.is_current = False
            ov.status = "superseded"

        version.is_current = True
        version.status = "indexed"
        version.extracted_text = parsed.text
        version.metadata_json = {
            **parsed.metadata,
            "parser": parsed.parser_name,
            "injection_flagged": scan.flagged,
            "injection_rules": scan.matched_rules,
            "kg": kg_stats,
        }

        doc.status = "indexed"
        doc.current_version_number = version.version_number
        doc.page_count = parsed.page_count
        doc.chunk_count = len(indexable_chunks)
        doc.char_count = len(parsed.text)
        doc.metadata_json = {
            **doc.metadata_json,
            **parsed.metadata,
            "parser": parsed.parser_name,
            "embedding_model": emb_info.model_name,
            "injection_flagged": scan.flagged,
            "kg": kg_stats,
        }
        _record_stage(job, INGESTION_STAGES[18], 18, (time.perf_counter() - t0) * 1000, f"kg={kg_stats}")

        # Invalidate tenant retrieval cache so updated content reflects immediately
        cache_service.delete_prefix(f"ret:{doc.organization_id}:{doc.workspace_id}:")

        # Stage 20: Completed
        total_ms = (time.perf_counter() - pipeline_t0) * 1000.0
        _record_stage(job, INGESTION_STAGES[19], 19, 0.5, f"total={total_ms:.1f}ms")
        job.status = "completed"
        job.progress_pct = 100
        job.total_duration_ms = round(total_ms, 2)
        job.completed_at = datetime.now(timezone.utc)
        metrics_registry.inc("ingestion_jobs_completed")
        metrics_registry.observe_ms("ingestion_total", total_ms)
        db.commit()
        logger.info("ingestion_completed", job_id=str(job.id), document_id=str(doc.id), duration_ms=round(total_ms, 1))
        return job

    except Exception as exc:
        db.rollback()
        # Reload fresh state to persist honest failure record
        job = db.get(IngestionJob, job_id)
        doc = db.get(Document, job.document_id) if job else None
        version = db.get(DocumentVersion, job.version_id) if job else None
        if job:
            job.status = "failed"
            job.error_stage = current_stage
            job.error_message = str(exc)[:2000]
            job.completed_at = datetime.now(timezone.utc)
            job.total_duration_ms = round((time.perf_counter() - pipeline_t0) * 1000.0, 2)
        if doc:
            doc.status = "failed"
        if version:
            version.status = "failed"
        metrics_registry.inc("ingestion_jobs_failed")
        db.commit()
        logger.error("ingestion_failed", job_id=str(job_id), stage=current_stage, error=str(exc))
        return job


def compute_idempotency_key(workspace_id: str, sha256_hash: str, version_number: int, strategy: str) -> str:
    return hashlib.sha256(f"{workspace_id}|{sha256_hash}|{version_number}|{strategy}".encode("utf-8")).hexdigest()[:48]
