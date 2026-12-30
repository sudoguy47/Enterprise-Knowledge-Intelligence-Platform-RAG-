from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import check_db_health, get_db
from app.core.exceptions import NotFoundError
from app.core.redis_client import check_redis_health
from app.embeddings.migration import run_reembedding_migration
from app.embeddings.providers import (
    OllamaEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
    get_embedding_provider,
)
from app.evaluation.evaluator import run_evaluation_experiment
from app.mcp.server import invoke_mcp_tool, list_mcp_tools
from app.models.chat import Citation, Conversation, Feedback, Message
from app.models.documents import Collection, Document, DocumentChunk, EmbeddingMetadata, IndexMigrationJob, IngestionJob
from app.models.evaluation_audit import (
    AuditLog,
    EvaluationCase,
    EvaluationCaseResult,
    EvaluationDataset,
    EvaluationRun,
)
from app.models.knowledge_graph import KGEntity, KGRelationship
from app.observability.metrics import metrics_registry
from app.parsers.ocr import ocr_engine
from app.rag.providers import list_llm_providers
from app.reranking.reranker import get_reranker
from app.security.audit import record_audit_event
from app.security.dependencies import AuthContext, get_auth_context, require_permission, resolve_access_scope
from app.vectorstores.manager import get_vector_store_manager

evaluations_router = APIRouter(prefix="/evaluations", tags=["evaluations"])
analytics_router = APIRouter(prefix="/analytics", tags=["analytics"])
models_router = APIRouter(prefix="/models", tags=["models"])
admin_router = APIRouter(prefix="/admin", tags=["admin"])
audit_router = APIRouter(prefix="/audit", tags=["audit"])
mcp_rest_router = APIRouter(prefix="/mcp", tags=["mcp"])


# ----------------- Evaluations -----------------
class EvalCaseIn(BaseModel):
    case_key: str
    question: str
    expected_answer: str
    relevant_doc_keys: list[str] = Field(default_factory=list)
    relevant_chunk_anchors: list[str] = Field(default_factory=list)
    expected_citations: list[str] = Field(default_factory=list)
    difficulty: str = "medium"
    tags: list[str] = Field(default_factory=list)


class CreateDatasetRequest(BaseModel):
    name: str
    description: str = ""
    version: str = "1.0"
    cases: list[EvalCaseIn] = Field(default_factory=list)


class TriggerEvalRunRequest(BaseModel):
    dataset_id: str
    name: str
    retrieval_mode: str = Field(default="hybrid", pattern="^(hybrid|dense|sparse)$")
    fusion_method: str = Field(default="rrf", pattern="^(rrf|weighted)$")
    vector_backend: str = Field(default="qdrant", pattern="^(qdrant|pgvector)$")
    rerank: bool = True
    orchestration_mode: str = Field(default="baseline", pattern="^(baseline|crag|self_rag|agentic|graph_rag)$")
    top_k: int = Field(default=5, ge=1, le=20)


@evaluations_router.get("/datasets")
def list_datasets(
    ctx: AuthContext = Depends(require_permission("evaluations:read")),
    db: Session = Depends(get_db),
):
    datasets = db.scalars(
        select(EvaluationDataset).where(EvaluationDataset.workspace_id == ctx.workspace_id).order_by(desc(EvaluationDataset.created_at))
    ).all()
    items = []
    for ds in datasets:
        cnt = db.scalar(select(func.count(EvaluationCase.id)).where(EvaluationCase.dataset_id == ds.id)) or 0
        items.append(
            {
                "id": str(ds.id),
                "name": ds.name,
                "description": ds.description,
                "version": ds.version,
                "case_count": int(cnt),
                "created_at": ds.created_at.isoformat(),
            }
        )
    return {"items": items}


@evaluations_router.post("/datasets", status_code=201)
def create_dataset(
    payload: CreateDatasetRequest,
    ctx: AuthContext = Depends(require_permission("evaluations:run")),
    db: Session = Depends(get_db),
):
    ds = EvaluationDataset(
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        name=payload.name,
        description=payload.description,
        version=payload.version,
    )
    db.add(ds)
    db.flush()
    for c in payload.cases:
        db.add(
            EvaluationCase(
                dataset_id=ds.id,
                case_key=c.case_key,
                question=c.question,
                expected_answer=c.expected_answer,
                relevant_doc_keys=c.relevant_doc_keys,
                relevant_chunk_anchors=c.relevant_chunk_anchors,
                expected_citations=c.expected_citations,
                difficulty=c.difficulty,
                tags=c.tags,
            )
        )
    db.commit()
    return {"id": str(ds.id), "name": ds.name, "case_count": len(payload.cases)}


@evaluations_router.get("/runs")
def list_eval_runs(
    ctx: AuthContext = Depends(require_permission("evaluations:read")),
    db: Session = Depends(get_db),
):
    runs = db.scalars(
        select(EvaluationRun).where(EvaluationRun.workspace_id == ctx.workspace_id).order_by(desc(EvaluationRun.created_at)).limit(50)
    ).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "dataset_id": str(r.dataset_id),
                "name": r.name,
                "config_json": r.config_json,
                "retrieval_metrics": r.retrieval_metrics,
                "generation_metrics": r.generation_metrics,
                "avg_latency_ms": r.avg_latency_ms,
                "status": r.status,
                "case_count": r.case_count,
                "created_at": r.created_at.isoformat(),
            }
            for r in runs
        ]
    }


@evaluations_router.get("/runs/{run_id}")
def get_eval_run(
    run_id: str,
    ctx: AuthContext = Depends(require_permission("evaluations:read")),
    db: Session = Depends(get_db),
):
    run = db.get(EvaluationRun, uuid.UUID(run_id))
    if not run or run.workspace_id != ctx.workspace_id:
        raise NotFoundError("Evaluation run not found")
    rows = db.execute(
        select(EvaluationCaseResult, EvaluationCase)
        .join(EvaluationCase, EvaluationCaseResult.case_id == EvaluationCase.id)
        .where(EvaluationCaseResult.run_id == run.id)
    ).all()
    return {
        "id": str(run.id),
        "name": run.name,
        "config_json": run.config_json,
        "retrieval_metrics": run.retrieval_metrics,
        "generation_metrics": run.generation_metrics,
        "avg_latency_ms": run.avg_latency_ms,
        "case_results": [
            {
                "case_key": c.case_key,
                "question": c.question,
                "difficulty": c.difficulty,
                "expected_doc_keys": c.relevant_doc_keys,
                "retrieved_doc_keys": res.retrieved_doc_keys,
                "metrics": res.metrics_json,
                "latency_ms": res.latency_ms,
                "passed": res.passed,
            }
            for res, c in rows
        ],
    }


@evaluations_router.post("/runs", status_code=201)
def trigger_eval_run(
    payload: TriggerEvalRunRequest,
    ctx: AuthContext = Depends(require_permission("evaluations:run")),
    db: Session = Depends(get_db),
):
    scope = resolve_access_scope(db, ctx)
    run = run_evaluation_experiment(
        db,
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        dataset_id=uuid.UUID(payload.dataset_id),
        scope=scope,
        run_name=payload.name,
        retrieval_mode=payload.retrieval_mode,
        fusion_method=payload.fusion_method,
        vector_backend=payload.vector_backend,
        rerank=payload.rerank,
        orchestration_mode=payload.orchestration_mode,
        top_k=payload.top_k,
    )
    return {
        "id": str(run.id),
        "name": run.name,
        "status": run.status,
        "retrieval_metrics": run.retrieval_metrics,
        "generation_metrics": run.generation_metrics,
        "avg_latency_ms": run.avg_latency_ms,
        "case_count": run.case_count,
    }


# ----------------- Analytics -----------------
@analytics_router.get("/overview")
def analytics_overview(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ws_id = ctx.workspace_id
    doc_count = db.scalar(select(func.count(Document.id)).where(Document.workspace_id == ws_id, Document.is_deleted.is_(False))) or 0
    indexed_docs = db.scalar(select(func.count(Document.id)).where(Document.workspace_id == ws_id, Document.is_deleted.is_(False), Document.status == "indexed")) or 0
    chunk_count = db.scalar(select(func.count(DocumentChunk.id)).where(DocumentChunk.workspace_id == ws_id, DocumentChunk.is_parent.is_(False))) or 0
    collection_count = db.scalar(select(func.count(Collection.id)).where(Collection.workspace_id == ws_id)) or 0
    conv_count = db.scalar(select(func.count(Conversation.id)).where(Conversation.workspace_id == ws_id)) or 0
    msg_count = db.scalar(
        select(func.count(Message.id)).join(Conversation, Message.conversation_id == Conversation.id).where(Conversation.workspace_id == ws_id, Message.role == "assistant")
    ) or 0
    cit_count = db.scalar(
        select(func.count(Citation.id)).join(Message, Citation.message_id == Message.id).join(Conversation, Message.conversation_id == Conversation.id).where(Conversation.workspace_id == ws_id)
    ) or 0
    kg_entities = db.scalar(select(func.count(KGEntity.id)).where(KGEntity.workspace_id == ws_id)) or 0
    kg_rels = db.scalar(select(func.count(KGRelationship.id)).where(KGRelationship.workspace_id == ws_id)) or 0
    jobs_failed = db.scalar(select(func.count(IngestionJob.id)).where(IngestionJob.workspace_id == ws_id, IngestionJob.status == "failed")) or 0
    jobs_done = db.scalar(select(func.count(IngestionJob.id)).where(IngestionJob.workspace_id == ws_id, IngestionJob.status == "completed")) or 0
    fb_pos = db.scalar(select(func.count(Feedback.id)).where(Feedback.workspace_id == ws_id, Feedback.rating > 0)) or 0
    fb_neg = db.scalar(select(func.count(Feedback.id)).where(Feedback.workspace_id == ws_id, Feedback.rating < 0)) or 0

    cat_rows = db.execute(
        select(Document.category, func.count(Document.id))
        .where(Document.workspace_id == ws_id, Document.is_deleted.is_(False))
        .group_by(Document.category)
    ).all()
    ext_rows = db.execute(
        select(Document.file_extension, func.count(Document.id))
        .where(Document.workspace_id == ws_id, Document.is_deleted.is_(False))
        .group_by(Document.file_extension)
    ).all()
    latest_eval = db.scalar(
        select(EvaluationRun).where(EvaluationRun.workspace_id == ws_id).order_by(desc(EvaluationRun.created_at)).limit(1)
    )
    snap = metrics_registry.snapshot()
    return {
        "corpus": {
            "documents_total": int(doc_count),
            "documents_indexed": int(indexed_docs),
            "chunks_indexed": int(chunk_count),
            "collections": int(collection_count),
            "kg_entities": int(kg_entities),
            "kg_relationships": int(kg_rels),
            "ingestion_completed": int(jobs_done),
            "ingestion_failed": int(jobs_failed),
        },
        "usage": {
            "conversations": int(conv_count),
            "assistant_answers": int(msg_count),
            "citations_issued": int(cit_count),
            "feedback_positive": int(fb_pos),
            "feedback_negative": int(fb_neg),
            "feedback_satisfaction": round(fb_pos / (fb_pos + fb_neg), 3) if (fb_pos + fb_neg) else None,
        },
        "categories": [{"name": k, "count": int(v)} for k, v in cat_rows],
        "file_types": [{"extension": k, "count": int(v)} for k, v in ext_rows],
        "latest_evaluation": (
            {
                "name": latest_eval.name,
                "retrieval_metrics": latest_eval.retrieval_metrics,
                "generation_metrics": latest_eval.generation_metrics,
                "avg_latency_ms": latest_eval.avg_latency_ms,
            }
            if latest_eval
            else None
        ),
        "observability": snap,
    }


# ----------------- Models & Migration -----------------
@models_router.get("")
def list_models_status(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    s = get_settings()
    active_emb = get_embedding_provider().info()
    oai_emb = OpenAICompatibleEmbeddingProvider().info()
    oll_emb = OllamaEmbeddingProvider().info()
    emb_records = db.scalars(select(EmbeddingMetadata)).all()
    migrations = db.scalars(
        select(IndexMigrationJob).where(IndexMigrationJob.organization_id == ctx.organization_id).order_by(desc(IndexMigrationJob.created_at)).limit(10)
    ).all()
    return {
        "active": {
            "embedding_provider": s.embedding_provider,
            "embedding_model": s.embedding_model,
            "embedding_dimension": active_emb.dimensions,
            "reranker_provider": s.reranker_provider,
            "reranker_model": s.reranker_model,
            "llm_provider": s.llm_provider,
            "llm_model": s.llm_model,
            "vector_store_mode": s.vector_store_mode,
            "vector_store_read_backend": s.vector_store_read_backend,
        },
        "embedding_providers": [
            active_emb.__dict__,
            oai_emb.__dict__,
            oll_emb.__dict__,
        ],
        "llm_providers": list_llm_providers(),
        "reranker": {
            "provider": s.reranker_provider,
            "model": s.reranker_model,
            "loaded": get_reranker().is_loaded(),
            "configured": True,
        },
        "ocr": ocr_engine.status(),
        "embeddings_metadata": [
            {
                "id": str(em.id),
                "provider": em.provider,
                "model_name": em.model_name,
                "model_version": em.model_version,
                "dimensions": em.dimensions,
                "is_active": em.is_active,
            }
            for em in emb_records
        ],
        "migrations": [
            {
                "id": str(m.id),
                "source_model": m.source_model,
                "target_model": m.target_model,
                "status": m.status,
                "total_chunks": m.total_chunks,
                "migrated_chunks": m.migrated_chunks,
                "error_message": m.error_message,
                "created_at": m.created_at.isoformat(),
            }
            for m in migrations
        ],
    }


@models_router.post("/migrate-embeddings")
def trigger_embedding_migration(
    target_provider: str | None = None,
    ctx: AuthContext = Depends(require_permission("models:configure")),
    db: Session = Depends(get_db),
):
    job = run_reembedding_migration(
        db,
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        target_provider=target_provider,
    )
    record_audit_event(
        db,
        action="models.embedding_migrated",
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        organization_id=ctx.organization_id,
        workspace_id=ctx.workspace_id,
        resource_type="index_migration_job",
        resource_id=str(job.id),
        details={"target_model": job.target_model, "migrated_chunks": job.migrated_chunks},
    )
    db.commit()
    return {
        "id": str(job.id),
        "status": job.status,
        "source_model": job.source_model,
        "target_model": job.target_model,
        "total_chunks": job.total_chunks,
        "migrated_chunks": job.migrated_chunks,
    }


# ----------------- Admin & Monitoring -----------------
@admin_router.get("/system-status")
def system_status(ctx: AuthContext = Depends(get_auth_context)):
    s = get_settings()
    return {
        "environment": s.app_env,
        "ingestion_execution_mode": s.ingestion_execution_mode,
        "database": check_db_health(),
        "redis": check_redis_health(),
        "vector_stores": get_vector_store_manager().health_check(),
        "embedding_model": get_embedding_provider().info().__dict__,
        "reranker": {"model": get_reranker().model_name, "loaded": get_reranker().is_loaded()},
        "ocr": ocr_engine.status(),
        "metrics": metrics_registry.snapshot(),
    }


@admin_router.get("/metrics", response_class=PlainTextResponse)
def prometheus_metrics():
    return PlainTextResponse(metrics_registry.to_prometheus(), media_type="text/plain; version=0.0.4")


# ----------------- Audit Logs -----------------
@audit_router.get("")
def list_audit_logs(
    action: str | None = None,
    outcome: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=200),
    ctx: AuthContext = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog).where(AuditLog.organization_id == ctx.organization_id)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action.strip()}%"))
    if outcome:
        stmt = stmt.where(AuditLog.outcome == outcome)
    total = len(list(db.scalars(stmt).all()))
    rows = db.scalars(stmt.order_by(desc(AuditLog.created_at)).offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "actor_email": r.actor_email,
                "action": r.action,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "outcome": r.outcome,
                "ip_address": r.ip_address,
                "correlation_id": r.correlation_id,
                "details_json": r.details_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


# ----------------- MCP REST Discovery & Execution -----------------
class MCPInvokeRequest(BaseModel):
    tool_name: str
    arguments: dict = Field(default_factory=dict)


@mcp_rest_router.get("/tools")
def mcp_list_tools(ctx: AuthContext = Depends(get_auth_context)):
    return {
        "protocol_version": "2024-11-05",
        "jsonrpc_endpoint": "/mcp",
        "tools": list_mcp_tools(),
    }


@mcp_rest_router.post("/call")
def mcp_call_tool(
    payload: MCPInvokeRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else ""
    result = invoke_mcp_tool(db, ctx, payload.tool_name, payload.arguments, ip_address=ip)
    return {"tool_name": payload.tool_name, "result": result}
