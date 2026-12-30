from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.redis_client import cache_service
from app.embeddings.base import assert_embedding_compatibility
from app.embeddings.providers import get_embedding_provider
from app.models.documents import EmbeddingMetadata
from app.observability.metrics import metrics_registry
from app.reranking.reranker import get_reranker
from app.retrieval.bm25_index import bm25_search
from app.retrieval.fusion import deduplicate_chunks, reciprocal_rank_fusion, weighted_score_fusion
from app.retrieval.query_understanding import QueryUnderstandingResult, understand_query
from app.security.rbac import AccessScope


@dataclass
class RetrievalTrace:
    query: str
    understanding: dict[str, Any]
    vector_backend: str
    fusion_method: str
    mode: str
    dense_hits: list[dict[str, Any]] = field(default_factory=list)
    sparse_hits: list[dict[str, Any]] = field(default_factory=list)
    graph_hits: list[dict[str, Any]] = field(default_factory=list)
    fused_hits: list[dict[str, Any]] = field(default_factory=list)
    reranked_hits: list[dict[str, Any]] = field(default_factory=list)
    final_hits: list[dict[str, Any]] = field(default_factory=list)
    latency_ms: dict[str, float] = field(default_factory=dict)
    cache_hit: bool = False
    acl_allowed_doc_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "understanding": self.understanding,
            "vector_backend": self.vector_backend,
            "fusion_method": self.fusion_method,
            "mode": self.mode,
            "dense_hits": self.dense_hits,
            "sparse_hits": self.sparse_hits,
            "graph_hits": self.graph_hits,
            "fused_hits": self.fused_hits,
            "reranked_hits": self.reranked_hits,
            "final_hits": self.final_hits,
            "latency_ms": self.latency_ms,
            "cache_hit": self.cache_hit,
            "acl_allowed_doc_count": self.acl_allowed_doc_count,
        }


def _hit_to_dict(hit_id: str, doc_id: str, ver_id: str, content: str, payload: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {
        "chunk_id": hit_id,
        "document_id": doc_id,
        "version_id": ver_id,
        "content": content,
        "document_title": payload.get("document_title", ""),
        "filename": payload.get("filename", ""),
        "file_extension": payload.get("file_extension", ""),
        "page_number": payload.get("page_number", 1),
        "section_title": payload.get("section_title", ""),
        "heading_hierarchy": payload.get("heading_hierarchy", []),
        "chunk_index": payload.get("chunk_index", 0),
        "char_start": payload.get("char_start", 0),
        "char_end": payload.get("char_end", 0),
        "parent_chunk_id": payload.get("parent_chunk_id"),
        "version_number": payload.get("version_number", 1),
        "metadata": payload,
        **extra,
    }


def retrieve_hybrid(
    db: Session,
    query: str,
    scope: AccessScope,
    *,
    mode: str = "hybrid",  # dense | sparse | hybrid
    fusion_method: str | None = None,
    vector_backend: str | None = None,
    dense_top_k: int | None = None,
    sparse_top_k: int | None = None,
    rerank: bool = True,
    rerank_top_n: int | None = None,
    alpha: float | None = None,
    rrf_k: int | None = None,
    enable_expansion: bool = True,
    enable_multi_query: bool = True,
    enable_hyde: bool = False,
    enable_graph: bool = False,
    conversation_history: list[dict[str, str]] | None = None,
    use_cache: bool = True,
) -> RetrievalTrace:
    """Multi-stage ACL-enforced retrieval pipeline with dense + sparse + graph + fusion + reranking."""
    settings = get_settings()
    t_total = time.perf_counter()
    latencies: dict[str, float] = {}

    fusion_algo = fusion_method or settings.default_fusion_method
    backend = vector_backend or settings.vector_store_read_backend
    d_k = dense_top_k or settings.default_dense_top_k
    s_k = sparse_top_k or settings.default_sparse_top_k
    top_n = rerank_top_n or settings.reranker_top_n
    fusion_alpha = settings.hybrid_alpha if alpha is None else alpha
    fusion_rrf_k = settings.rrf_k if rrf_k is None else rrf_k

    t_qu = time.perf_counter()
    qu: QueryUnderstandingResult = understand_query(
        query,
        conversation_history=conversation_history,
        enable_expansion=enable_expansion,
        enable_multi_query=enable_multi_query,
        enable_hyde=enable_hyde,
    )
    latencies["query_understanding_ms"] = round((time.perf_counter() - t_qu) * 1000.0, 2)

    if scope.restrict_all_docs or not scope.allowed_document_ids:
        latencies["total_ms"] = round((time.perf_counter() - t_total) * 1000.0, 2)
        return RetrievalTrace(
            query=query,
            understanding=qu.__dict__,
            vector_backend=backend,
            fusion_method=fusion_algo,
            mode=mode,
            latency_ms=latencies,
            acl_allowed_doc_count=0,
        )

    cache_key = ""
    if use_cache and not conversation_history:
        sig = f"{scope.acl_hash}|{qu.rewritten_query}|{mode}|{fusion_algo}|{backend}|{d_k}|{s_k}|{rerank}|{top_n}|{enable_graph}|{enable_hyde}"
        cache_key = f"ret:{scope.organization_id}:{scope.workspace_id}:{hashlib.sha256(sig.encode()).hexdigest()}"
        cached = cache_service.get_json(cache_key)
        if cached is not None:
            metrics_registry.inc("cache_hits")
            cached["cache_hit"] = True
            return RetrievalTrace(**cached)
        metrics_registry.inc("cache_misses")

    # Embedding model compatibility guard
    emb_provider = get_embedding_provider()
    emb_info = emb_provider.info()
    active_meta = db.scalar(select(EmbeddingMetadata).where(EmbeddingMetadata.is_active.is_(True)))
    if active_meta:
        assert_embedding_compatibility(
            emb_info, active_meta.provider, active_meta.model_name, active_meta.dimensions
        )

    dense_hits: list[dict[str, Any]] = []
    sparse_hits: list[dict[str, Any]] = []
    graph_hits: list[dict[str, Any]] = []

    from app.vectorstores.manager import get_vector_store_manager

    vmanager = get_vector_store_manager()

    # 1. Dense Retrieval
    if mode in {"dense", "hybrid"}:
        t_dense = time.perf_counter()
        query_texts = list(qu.sub_queries)
        if qu.hyde_document:
            query_texts.append(qu.hyde_document)
        q_vecs = emb_provider.embed_texts(query_texts)

        seen_dense: dict[str, dict[str, Any]] = {}
        for qv in q_vecs:
            hits = vmanager.search(
                db, qv, scope, top_k=d_k, backend_override=backend
            )
            for h in hits:
                d_item = _hit_to_dict(
                    h.chunk_id,
                    h.document_id,
                    h.version_id,
                    h.content,
                    h.payload,
                    dense_score=round(h.score, 6),
                    backend=h.backend,
                )
                prev = seen_dense.get(h.chunk_id)
                if prev is None or d_item["dense_score"] > prev["dense_score"]:
                    seen_dense[h.chunk_id] = d_item
        dense_hits = sorted(seen_dense.values(), key=lambda x: x["dense_score"], reverse=True)[:d_k]
        latencies["dense_ms"] = round((time.perf_counter() - t_dense) * 1000.0, 2)
        metrics_registry.observe_ms(f"dense_{backend}", latencies["dense_ms"])

    # 2. Sparse BM25 Retrieval
    if mode in {"sparse", "hybrid"}:
        t_sparse = time.perf_counter()
        seen_sparse: dict[str, dict[str, Any]] = {}
        for sq in qu.sub_queries[:3]:
            for sh in bm25_search(db, sq, scope, top_k=s_k):
                s_item = _hit_to_dict(
                    sh.chunk_id,
                    sh.document_id,
                    sh.version_id,
                    sh.content,
                    sh.payload,
                    sparse_score=round(sh.score, 6),
                    bm25_score=sh.bm25_score,
                    exact_phrase_match=sh.exact_phrase_match,
                )
                prev = seen_sparse.get(sh.chunk_id)
                if prev is None or s_item["sparse_score"] > prev["sparse_score"]:
                    seen_sparse[sh.chunk_id] = s_item
        sparse_hits = sorted(seen_sparse.values(), key=lambda x: x["sparse_score"], reverse=True)[:s_k]
        latencies["sparse_ms"] = round((time.perf_counter() - t_sparse) * 1000.0, 2)

    # 3. Optional Graph RAG multi-hop retrieval
    if enable_graph:
        t_graph = time.perf_counter()
        from app.graph.kg_service import retrieve_graph_context

        kg_res = retrieve_graph_context(db, qu.rewritten_query, scope, max_hops=2, limit=10)
        graph_hits = kg_res["chunks"]
        latencies["graph_ms"] = round((time.perf_counter() - t_graph) * 1000.0, 2)

    # 4. Fusion + Deduplication
    t_fuse = time.perf_counter()
    if mode == "dense":
        fused = [dict(h, fusion_score=h["dense_score"], fusion_method="dense_only") for h in dense_hits]
    elif mode == "sparse":
        fused = [dict(h, fusion_score=h["sparse_score"], fusion_method="sparse_only") for h in sparse_hits]
    else:
        if fusion_algo == "weighted":
            fused = weighted_score_fusion(dense_hits, sparse_hits, alpha=fusion_alpha, graph_hits=graph_hits)
        else:
            lists = [dense_hits, sparse_hits]
            weights = [1.0, 0.9]
            if graph_hits:
                lists.append(graph_hits)
                weights.append(0.65)
            fused = reciprocal_rank_fusion(lists, k=fusion_rrf_k, list_weights=weights)

    fused = deduplicate_chunks(fused)
    latencies["fusion_ms"] = round((time.perf_counter() - t_fuse) * 1000.0, 2)

    # 5. Cross-Encoder Reranking
    reranked: list[dict[str, Any]] = []
    if rerank and fused:
        t_rr = time.perf_counter()
        cand_k = max(top_n, settings.reranker_candidate_top_k)
        reranked = get_reranker().rerank(qu.rewritten_query, fused[:cand_k], top_n=top_n)
        latencies["rerank_ms"] = round((time.perf_counter() - t_rr) * 1000.0, 2)
        final = reranked
    else:
        final = fused[:top_n]

    latencies["total_ms"] = round((time.perf_counter() - t_total) * 1000.0, 2)
    metrics_registry.inc("retrieval_queries")
    metrics_registry.observe_ms("retrieval_total", latencies["total_ms"])

    trace = RetrievalTrace(
        query=query,
        understanding=qu.__dict__,
        vector_backend=backend,
        fusion_method=fusion_algo if mode == "hybrid" else f"{mode}_only",
        mode=mode,
        dense_hits=dense_hits[:15],
        sparse_hits=sparse_hits[:15],
        graph_hits=graph_hits[:10],
        fused_hits=fused[:20],
        reranked_hits=reranked,
        final_hits=final,
        latency_ms=latencies,
        cache_hit=False,
        acl_allowed_doc_count=len(scope.allowed_document_ids),
    )
    if cache_key:
        cache_service.set_json(cache_key, trace.to_dict(), ttl_seconds=settings.cache_ttl_seconds)
    return trace
