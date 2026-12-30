from __future__ import annotations

from typing import Any


def reciprocal_rank_fusion(
    ranked_lists: list[list[dict[str, Any]]],
    *,
    k: int = 60,
    list_weights: list[float] | None = None,
) -> list[dict[str, Any]]:
    """Combine multiple ranked candidate lists via Reciprocal Rank Fusion (RRF)."""
    weights = list_weights or [1.0] * len(ranked_lists)
    merged: dict[str, dict[str, Any]] = {}
    scores: dict[str, float] = {}

    for lst, weight in zip(ranked_lists, weights):
        for rank, item in enumerate(lst, start=1):
            cid = item["chunk_id"]
            scores[cid] = scores.get(cid, 0.0) + weight * (1.0 / (k + rank))
            if cid not in merged:
                merged[cid] = dict(item)
            else:
                # Preserve individual dense/sparse scores across lists
                for key in ("dense_score", "sparse_score", "graph_score", "exact_phrase_match"):
                    if key in item and item[key] is not None:
                        existing = merged[cid].get(key)
                        if existing is None or (isinstance(item[key], (int, float)) and item[key] > existing):
                            merged[cid][key] = item[key]

    results = []
    for cid, item in merged.items():
        item["fusion_score"] = round(scores[cid], 6)
        item["fusion_method"] = "rrf"
        results.append(item)
    results.sort(key=lambda x: x["fusion_score"], reverse=True)
    return results


def weighted_score_fusion(
    dense_hits: list[dict[str, Any]],
    sparse_hits: list[dict[str, Any]],
    *,
    alpha: float = 0.6,
    graph_hits: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Min-max normalized weighted fusion: alpha * dense + (1 - alpha) * sparse."""
    def _normalize(hits: list[dict[str, Any]], key: str) -> dict[str, float]:
        if not hits:
            return {}
        vals = [max(0.0, float(h.get(key, h.get("score", 0.0)))) for h in hits]
        hi = max(vals)
        if hi <= 1e-9:
            return {h["chunk_id"]: 0.0 for h in hits}
        return {h["chunk_id"]: max(0.0, float(h.get(key, h.get("score", 0.0)))) / hi for h in hits}

    d_norm = _normalize(dense_hits, "dense_score")
    s_norm = _normalize(sparse_hits, "sparse_score")
    g_norm = _normalize(graph_hits or [], "graph_score")

    merged: dict[str, dict[str, Any]] = {}
    for h in dense_hits + sparse_hits + (graph_hits or []):
        cid = h["chunk_id"]
        if cid not in merged:
            merged[cid] = dict(h)
        else:
            for k_name in ("dense_score", "sparse_score", "graph_score", "exact_phrase_match"):
                if k_name in h and h[k_name] is not None:
                    merged[cid][k_name] = h[k_name]

    results = []
    for cid, item in merged.items():
        d_s = d_norm.get(cid, 0.0)
        s_s = s_norm.get(cid, 0.0)
        g_s = g_norm.get(cid, 0.0)
        score = alpha * d_s + (1.0 - alpha) * s_s + (0.15 * g_s if g_s > 0 else 0.0)
        item["fusion_score"] = round(score, 6)
        item["fusion_method"] = "weighted"
        results.append(item)
    results.sort(key=lambda x: x["fusion_score"], reverse=True)
    return results


def deduplicate_chunks(candidates: list[dict[str, Any]], jaccard_threshold: float = 0.88) -> list[dict[str, Any]]:
    """Remove exact and near-duplicate chunks while preserving highest-ranked instance."""
    kept: list[dict[str, Any]] = []
    kept_token_sets: list[set[str]] = []
    for item in candidates:
        tokens = set(item.get("content", "").lower().split())
        if not tokens:
            continue
        is_dup = False
        for prev in kept_token_sets:
            union = len(tokens | prev)
            if union and (len(tokens & prev) / union) >= jaccard_threshold:
                is_dup = True
                break
        if not is_dup:
            kept.append(item)
            kept_token_sets.append(tokens)
    return kept
