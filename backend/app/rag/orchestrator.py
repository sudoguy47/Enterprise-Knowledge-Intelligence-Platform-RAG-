from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.graph.kg_service import retrieve_graph_context
from app.observability.metrics import metrics_registry
from app.rag.citation_verifier import VerifiedCitation, verify_answer_citations
from app.rag.context_assembler import AssembledContext, assemble_context
from app.rag.providers import get_llm_provider
from app.retrieval.hybrid import RetrievalTrace, retrieve_hybrid
from app.security.rbac import AccessScope


@dataclass
class RAGResponse:
    query: str
    answer: str
    orchestration_mode: str
    provider: str
    model: str
    citations: list[VerifiedCitation]
    verification: dict[str, Any]
    context: AssembledContext
    retrieval_trace: dict[str, Any]
    conflicts: list[dict[str, Any]]
    follow_up_questions: list[str]
    insufficient_evidence: bool
    injection_flagged: bool
    prompt_tokens: int
    completion_tokens: int
    latency_ms: dict[str, float]
    structured_json: dict[str, Any] = field(default_factory=dict)
    agent_steps: list[dict[str, Any]] = field(default_factory=list)


def _generate_follow_ups(query: str, context: AssembledContext) -> list[str]:
    follow_ups: list[str] = []
    if context.conflicts:
        follow_ups.append(
            f"Which document version takes precedence regarding {context.conflicts[0].topic}?"
        )
    titles = list(dict.fromkeys(e.document_title for e in context.evidence_items))
    if len(titles) >= 2:
        follow_ups.append(f"Compare {titles[0]} and {titles[1]} side by side.")
    if titles:
        follow_ups.append(f"Summarize the key requirements and owners in {titles[0]}.")
    follow_ups.append("What compliance risks or exceptions apply to this policy?")
    return follow_ups[:3]


def _self_rag_filter(answer: str, context: AssembledContext) -> tuple[str, dict[str, Any]]:
    """Evaluate per-bullet factual support against cited evidence and prune unsupported lines."""
    ev_map = {e.marker: e.content.lower() for e in context.evidence_items}
    kept_lines: list[str] = []
    pruned = 0
    checked = 0
    for line in answer.splitlines():
        if line.lstrip().startswith("- ") and "[" in line:
            checked += 1
            markers = re.findall(r"\[(S\d+)\]", line)
            if not markers:
                kept_lines.append(line)
                continue
            combined_ev = " ".join(ev_map.get(m, "") for m in markers)
            tokens = [
                t for t in re.findall(r"[a-z0-9]{4,}", re.sub(r"\(.*?\)|\[S\d+\]", "", line.lower()))
            ]
            if not tokens:
                kept_lines.append(line)
                continue
            supported = sum(1 for t in tokens if t in combined_ev) / len(tokens)
            if supported >= 0.30:
                kept_lines.append(line)
            else:
                pruned += 1
        else:
            kept_lines.append(line)
    score = round((checked - pruned) / max(checked, 1), 3) if checked else 1.0
    return "\n".join(kept_lines), {
        "claims_checked": checked,
        "claims_pruned": pruned,
        "support_score": score,
    }


def execute_rag_pipeline(
    db: Session,
    query: str,
    scope: AccessScope,
    *,
    orchestration_mode: str = "baseline",  # baseline | crag | self_rag | agentic | graph_rag
    retrieval_mode: str = "hybrid",
    fusion_method: str | None = None,
    vector_backend: str | None = None,
    rerank: bool = True,
    rerank_top_n: int | None = None,
    enable_hyde: bool = False,
    output_format: str = "markdown",
    llm_provider_override: str | None = None,
    conversation_history: list[dict[str, str]] | None = None,
    use_cache: bool = True,
) -> RAGResponse:
    settings = get_settings()
    t_all = time.perf_counter()
    agent_steps: list[dict[str, Any]] = []
    enable_graph = orchestration_mode in {"graph_rag", "agentic"}

    trace: RetrievalTrace = retrieve_hybrid(
        db,
        query,
        scope,
        mode=retrieval_mode,
        fusion_method=fusion_method,
        vector_backend=vector_backend,
        rerank=rerank,
        rerank_top_n=rerank_top_n or settings.reranker_top_n,
        enable_hyde=enable_hyde,
        enable_graph=enable_graph,
        conversation_history=conversation_history,
        use_cache=use_cache,
    )
    final_hits = list(trace.final_hits)
    latencies = dict(trace.latency_ms)

    # Corrective RAG (CRAG): inspect relevance confidence and trigger broadened fallback retrieval
    if orchestration_mode in {"crag", "agentic"}:
        max_prob = max((h.get("rerank_prob", h.get("fusion_score", 0.0)) for h in final_hits), default=0.0)
        if not final_hits or max_prob < 0.35:
            t_crag = time.perf_counter()
            alt_query = f"{query} policy standard guideline procedure requirement overview"
            fallback_trace = retrieve_hybrid(
                db,
                alt_query,
                scope,
                mode="hybrid",
                fusion_method="weighted",
                vector_backend=vector_backend,
                rerank=rerank,
                rerank_top_n=rerank_top_n or settings.reranker_top_n,
                enable_expansion=True,
                enable_multi_query=True,
                enable_hyde=True,
                enable_graph=True,
                use_cache=False,
            )
            seen_ids = {h["chunk_id"] for h in final_hits}
            added = 0
            for fh in fallback_trace.final_hits:
                if fh["chunk_id"] not in seen_ids:
                    final_hits.append(fh)
                    seen_ids.add(fh["chunk_id"])
                    added += 1
            agent_steps.append(
                {
                    "step": "crag_corrective_retrieval",
                    "initial_confidence": round(max_prob, 3),
                    "fallback_query": alt_query,
                    "chunks_added": added,
                    "latency_ms": round((time.perf_counter() - t_crag) * 1000.0, 2),
                }
            )
            latencies["crag_ms"] = agent_steps[-1]["latency_ms"]

    # Agentic RAG: decompose complex multi-part questions and merge sub-query evidence
    if orchestration_mode == "agentic":
        from app.agents.research_agent import decompose_research_query

        sub_qs = decompose_research_query(query)
        seen_ids = {h["chunk_id"] for h in final_hits}
        for sq in sub_qs[:3]:
            t_sub = time.perf_counter()
            sub_trace = retrieve_hybrid(
                db,
                sq,
                scope,
                mode="hybrid",
                vector_backend=vector_backend,
                rerank=rerank,
                rerank_top_n=4,
                enable_graph=True,
                use_cache=False,
            )
            added = 0
            for sh in sub_trace.final_hits:
                if sh["chunk_id"] not in seen_ids:
                    final_hits.append(sh)
                    seen_ids.add(sh["chunk_id"])
                    added += 1
            agent_steps.append(
                {
                    "step": "agent_sub_query",
                    "sub_query": sq,
                    "hits_found": len(sub_trace.final_hits),
                    "chunks_merged": added,
                    "latency_ms": round((time.perf_counter() - t_sub) * 1000.0, 2),
                }
            )

    # Graph RAG explicit entity summary step
    if enable_graph:
        kg_info = retrieve_graph_context(db, query, scope, max_hops=2, limit=6)
        if kg_info["relationships"]:
            agent_steps.append(
                {
                    "step": "graph_rag_traversal",
                    "entities_visited": len(kg_info["entities"]),
                    "relationships_traversed": len(kg_info["relationships"]),
                    "sample_triples": [
                        f"{r['source']} -[{r['relation_type']}]-> {r['target']}"
                        for r in kg_info["relationships"][:5]
                    ],
                }
            )

    # Context Assembly (token budgeting, parent-child expansion, injection scan, conflict detection)
    t_ctx = time.perf_counter()
    ctx = assemble_context(
        db,
        final_hits[: max(8, rerank_top_n or settings.reranker_top_n)],
        budget_tokens=min(2800, settings.llm_context_window_tokens - 900),
        expand_parents=True,
    )
    latencies["context_assembly_ms"] = round((time.perf_counter() - t_ctx) * 1000.0, 2)

    # Grounded LLM Synthesis
    t_gen = time.perf_counter()
    llm = get_llm_provider(llm_provider_override)
    gen = llm.generate(
        query,
        ctx,
        conversation_history=conversation_history,
        output_format=output_format,
    )
    answer_text = gen.answer_markdown
    latencies["generation_ms"] = round((time.perf_counter() - t_gen) * 1000.0, 2)

    # Optional Self-RAG claim support gate
    if orchestration_mode == "self_rag" and output_format == "markdown" and not gen.insufficient_evidence:
        answer_text, self_rag_stats = _self_rag_filter(answer_text, ctx)
        agent_steps.append({"step": "self_rag_verification", **self_rag_stats})

    # Post-generation Citation Verification
    citations, verification = verify_answer_citations(answer_text, ctx.evidence_items)
    if orchestration_mode == "agentic":
        agent_steps.append({"step": "agent_citation_verify", **verification})

    latencies["rag_total_ms"] = round((time.perf_counter() - t_all) * 1000.0, 2)
    metrics_registry.record_tokens(gen.prompt_tokens, gen.completion_tokens)
    metrics_registry.inc("rag_answers_generated")
    metrics_registry.observe_ms("rag_total", latencies["rag_total_ms"])

    return RAGResponse(
        query=query,
        answer=answer_text,
        orchestration_mode=orchestration_mode,
        provider=gen.provider,
        model=gen.model,
        citations=citations,
        verification=verification,
        context=ctx,
        retrieval_trace=trace.to_dict(),
        conflicts=[c.__dict__ for c in ctx.conflicts],
        follow_up_questions=_generate_follow_ups(query, ctx),
        insufficient_evidence=gen.insufficient_evidence,
        injection_flagged=ctx.injection_flagged,
        prompt_tokens=gen.prompt_tokens,
        completion_tokens=gen.completion_tokens,
        latency_ms=latencies,
        structured_json=gen.structured_json,
        agent_steps=agent_steps,
    )
