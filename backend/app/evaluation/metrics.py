from __future__ import annotations

import math
import re


def precision_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if k <= 0:
        return 0.0
    top = retrieved[:k]
    if not top:
        return 0.0
    hits = sum(1 for item in top if item in relevant)
    return round(hits / k, 4)


def recall_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 1.0
    top = set(retrieved[:k])
    return round(len(top & relevant) / len(relevant), 4)


def hit_rate_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 1.0 if not retrieved else 1.0
    return 1.0 if any(item in relevant for item in retrieved[:k]) else 0.0


def mean_reciprocal_rank(retrieved: list[str], relevant: set[str]) -> float:
    if not relevant:
        return 1.0
    for rank, item in enumerate(retrieved, start=1):
        if item in relevant:
            return round(1.0 / rank, 4)
    return 0.0


def ndcg_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if not relevant or k <= 0:
        return 1.0 if not relevant else 0.0
    dcg = 0.0
    for i, item in enumerate(retrieved[:k]):
        if item in relevant:
            dcg += 1.0 / math.log2(i + 2)
    ideal_hits = min(len(relevant), k)
    idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_hits))
    return round(dcg / idcg, 4) if idcg > 0 else 0.0


def _content_tokens(text: str) -> set[str]:
    stop = {
        "the", "and", "for", "that", "this", "with", "are", "from", "will", "have",
        "not", "all", "can", "was", "were", "has", "been", "into", "more", "than",
        "also", "they", "their", "what", "when", "where", "which", "does", "about",
        "directly", "supported", "facts", "inferred", "conclusions", "conflicting",
        "evidence", "insufficient", "information", "none", "detected", "synthesized",
        "sources", "source", "document", "documents", "available",
    }
    return {t for t in re.findall(r"[a-z0-9][a-z0-9\-_]{2,}", text.lower()) if t not in stop}


def compute_generation_metrics(
    *,
    question: str,
    expected_answer: str,
    generated_answer: str,
    retrieved_contexts: list[str],
    cited_count: int,
    verified_citation_count: int,
    is_unanswerable: bool = False,
    insufficient_evidence: bool = False,
) -> dict[str, float]:
    """Compute transparent deterministic generation quality metrics."""
    if is_unanswerable:
        abstained = insufficient_evidence or ("do not provide enough information" in generated_answer.lower())
        return {
            "faithfulness": 1.0 if abstained else 0.0,
            "answer_relevancy": 1.0 if abstained else 0.0,
            "context_precision": 1.0 if abstained else 0.5,
            "context_recall": 1.0,
            "citation_accuracy": 1.0,
            "citation_coverage": 1.0,
            "hallucination_rate": 0.0 if abstained else 1.0,
        }

    ctx_tokens = _content_tokens(" ".join(retrieved_contexts))
    exp_tokens = _content_tokens(expected_answer)
    ans_tokens = _content_tokens(generated_answer)
    q_tokens = _content_tokens(question)

    # Faithfulness: fraction of answer factual tokens present in retrieved context
    faithfulness = round(len(ans_tokens & ctx_tokens) / max(len(ans_tokens), 1), 4) if ans_tokens else 0.0
    # Context recall: fraction of expected answer tokens present in retrieved context
    ctx_recall = round(len(exp_tokens & ctx_tokens) / max(len(exp_tokens), 1), 4) if exp_tokens else 1.0
    # Answer relevancy: overlap between answer and expected answer + question
    target = exp_tokens | q_tokens
    ans_rel = round(len(ans_tokens & target) / max(len(exp_tokens), 1), 4) if exp_tokens else 0.0
    ans_rel = min(1.0, ans_rel)

    # Context precision: fraction of retrieved chunks containing at least 15% of expected answer tokens
    if retrieved_contexts and exp_tokens:
        useful = sum(1 for c in retrieved_contexts if len(_content_tokens(c) & exp_tokens) >= max(1, int(0.15 * len(exp_tokens))))
        ctx_prec = round(useful / len(retrieved_contexts), 4)
    else:
        ctx_prec = 0.0

    cit_acc = round(verified_citation_count / cited_count, 4) if cited_count > 0 else 0.0
    claim_lines = [ln for ln in generated_answer.splitlines() if ln.lstrip().startswith("- ")]
    cited_lines = [ln for ln in claim_lines if re.search(r"\[S\d+\]", ln)]
    cit_cov = round(len(cited_lines) / len(claim_lines), 4) if claim_lines else (1.0 if cited_count > 0 else 0.0)
    hallucination = round(max(0.0, 1.0 - faithfulness), 4)

    return {
        "faithfulness": faithfulness,
        "answer_relevancy": ans_rel,
        "context_precision": ctx_prec,
        "context_recall": ctx_recall,
        "citation_accuracy": cit_acc,
        "citation_coverage": cit_cov,
        "hallucination_rate": hallucination,
    }
