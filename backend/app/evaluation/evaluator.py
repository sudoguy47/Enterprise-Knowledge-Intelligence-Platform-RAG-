from __future__ import annotations

import time
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.evaluation.metrics import (
    compute_generation_metrics,
    hit_rate_at_k,
    mean_reciprocal_rank,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)
from app.models.documents import Document
from app.models.evaluation_audit import (
    EvaluationCase,
    EvaluationCaseResult,
    EvaluationDataset,
    EvaluationRun,
)
from app.rag.orchestrator import execute_rag_pipeline
from app.security.rbac import AccessScope


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def run_evaluation_experiment(
    db: Session,
    *,
    organization_id: uuid.UUID,
    workspace_id: uuid.UUID,
    dataset_id: uuid.UUID,
    scope: AccessScope,
    run_name: str,
    retrieval_mode: str = "hybrid",
    fusion_method: str = "rrf",
    vector_backend: str = "qdrant",
    rerank: bool = True,
    orchestration_mode: str = "baseline",
    top_k: int = 5,
) -> EvaluationRun:
    """Execute a live reproducible evaluation run against PostgreSQL + Qdrant/pgvector + BM25 + CrossEncoder."""
    dataset = db.get(EvaluationDataset, dataset_id)
    if not dataset:
        raise ValueError("Evaluation dataset not found")

    cases = list(
        db.scalars(select(EvaluationCase).where(EvaluationCase.dataset_id == dataset.id)).all()
    )
    docs = db.scalars(
        select(Document).where(Document.workspace_id == workspace_id, Document.is_deleted.is_(False))
    ).all()
    # Map doc UUID -> canonical filename stem (doc_key)
    doc_id_to_key = {str(d.id): (d.metadata_json.get("doc_key") or d.original_filename) for d in docs}

    run = EvaluationRun(
        organization_id=organization_id,
        workspace_id=workspace_id,
        dataset_id=dataset.id,
        name=run_name,
        config_json={
            "retrieval_mode": retrieval_mode,
            "fusion_method": fusion_method,
            "vector_backend": vector_backend,
            "rerank": rerank,
            "orchestration_mode": orchestration_mode,
            "top_k": top_k,
        },
        status="running",
        case_count=len(cases),
    )
    db.add(run)
    db.flush()

    ret_agg: dict[str, list[float]] = {
        "precision_at_3": [],
        "recall_at_3": [],
        "precision_at_5": [],
        "recall_at_5": [],
        "hit_rate_at_5": [],
        "mrr": [],
        "ndcg_at_5": [],
    }
    gen_agg: dict[str, list[float]] = {
        "faithfulness": [],
        "answer_relevancy": [],
        "context_precision": [],
        "context_recall": [],
        "citation_accuracy": [],
        "citation_coverage": [],
        "hallucination_rate": [],
    }
    latencies: list[float] = []

    for case in cases:
        t0 = time.perf_counter()
        rag_res = execute_rag_pipeline(
            db,
            case.question,
            scope,
            orchestration_mode=orchestration_mode,
            retrieval_mode=retrieval_mode,
            fusion_method=fusion_method,
            vector_backend=vector_backend,
            rerank=rerank,
            rerank_top_n=top_k,
            use_cache=False,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(elapsed_ms)

        retrieved_hits = rag_res.retrieval_trace.get("final_hits", [])
        retrieved_keys = _dedupe_preserve_order(
            [doc_id_to_key.get(str(h.get("document_id")), str(h.get("filename"))) for h in retrieved_hits]
        )
        relevant_set = set(case.relevant_doc_keys or [])
        is_unanswerable = case.difficulty == "unanswerable" or not relevant_set

        if not is_unanswerable:
            p3 = precision_at_k(retrieved_keys, relevant_set, 3)
            r3 = recall_at_k(retrieved_keys, relevant_set, 3)
            p5 = precision_at_k(retrieved_keys, relevant_set, 5)
            r5 = recall_at_k(retrieved_keys, relevant_set, 5)
            hr5 = hit_rate_at_k(retrieved_keys, relevant_set, 5)
            mrr_val = mean_reciprocal_rank(retrieved_keys, relevant_set)
            ndcg5 = ndcg_at_k(retrieved_keys, relevant_set, 5)
            ret_agg["precision_at_3"].append(p3)
            ret_agg["recall_at_3"].append(r3)
            ret_agg["precision_at_5"].append(p5)
            ret_agg["recall_at_5"].append(r5)
            ret_agg["hit_rate_at_5"].append(hr5)
            ret_agg["mrr"].append(mrr_val)
            ret_agg["ndcg_at_5"].append(ndcg5)
            case_ret = {"precision_at_3": p3, "recall_at_3": r3, "precision_at_5": p5, "recall_at_5": r5, "hit_rate_at_5": hr5, "mrr": mrr_val, "ndcg_at_5": ndcg5}
        else:
            case_ret = {"unanswerable": True}

        gen_m = compute_generation_metrics(
            question=case.question,
            expected_answer=case.expected_answer,
            generated_answer=rag_res.answer,
            retrieved_contexts=[e.content for e in rag_res.context.evidence_items],
            cited_count=len(rag_res.citations),
            verified_citation_count=sum(1 for c in rag_res.citations if c.verified),
            is_unanswerable=is_unanswerable,
            insufficient_evidence=rag_res.insufficient_evidence,
        )
        for k_name, v in gen_m.items():
            gen_agg[k_name].append(v)

        passed = (
            (rag_res.insufficient_evidence or "do not provide enough information" in rag_res.answer.lower())
            if is_unanswerable
            else (case_ret.get("hit_rate_at_5", 0.0) >= 1.0 and gen_m["citation_accuracy"] >= 0.8)
        )
        db.add(
            EvaluationCaseResult(
                run_id=run.id,
                case_id=case.id,
                retrieved_doc_keys=retrieved_keys[:10],
                generated_answer=rag_res.answer[:4000],
                metrics_json={**case_ret, **gen_m},
                latency_ms=round(elapsed_ms, 2),
                passed=passed,
            )
        )

    def _avg(lst: list[float]) -> float:
        return round(sum(lst) / len(lst), 4) if lst else 0.0

    run.retrieval_metrics = {k: _avg(v) for k, v in ret_agg.items()}
    run.generation_metrics = {k: _avg(v) for k, v in gen_agg.items()}
    run.avg_latency_ms = round(sum(latencies) / max(len(latencies), 1), 2)
    run.status = "completed"
    db.commit()
    db.refresh(run)
    return run
