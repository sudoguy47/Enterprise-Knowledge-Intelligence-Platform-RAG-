from __future__ import annotations

import re
from dataclasses import dataclass, field

_SYNONYM_MAP: dict[str, list[str]] = {
    "rto": ["recovery time objective", "failover time"],
    "rpo": ["recovery point objective", "data loss window"],
    "sla": ["service level agreement", "uptime commitment"],
    "mfa": ["multi-factor authentication", "two-factor"],
    "rbac": ["role-based access control", "permissions"],
    "pii": ["personally identifiable information", "personal data"],
    "jwt": ["json web token", "bearer token"],
    "sso": ["single sign-on", "saml", "oidc"],
    "dr": ["disaster recovery", "failover"],
    "soc2": ["soc 2", "trust services criteria"],
    "retention": ["data retention", "storage period", "archival"],
    "rotation": ["key rotation", "credential rotation", "secret rotation"],
    "cost": ["pricing", "budget", "spend", "expense"],
    "incident": ["outage", "sev-1", "p1", "postmortem"],
    "encrypt": ["encryption", "aes-256", "tls 1.3", "kms"],
}

_PRONOUN_RE = re.compile(r"\b(it|its|they|them|their|that|this|these|those|same|previous|above)\b", re.I)


@dataclass
class QueryUnderstandingResult:
    original_query: str
    normalized_query: str
    rewritten_query: str
    query_type: str  # factual | comparison | summarization | multi_hop | procedural | temporal
    expanded_terms: list[str] = field(default_factory=list)
    sub_queries: list[str] = field(default_factory=list)
    hyde_document: str | None = None
    coreference_resolved: bool = False


def normalize_query(query: str) -> str:
    cleaned = re.sub(r"\s+", " ", query.strip())
    return cleaned


def classify_query(query: str) -> str:
    q = query.lower()
    if any(w in q for w in ("compare", "difference between", "versus", " vs ", "contrast", "conflict")):
        return "comparison"
    if any(w in q for w in ("summarize", "summary", "overview", "tl;dr", "key takeaways")):
        return "summarization"
    if any(w in q for w in ("how do i", "steps to", "runbook", "procedure", "playbook", "mitigate")):
        return "procedural"
    if any(w in q for w in ("when", "updated", "revision", "version", "effective date", "deadline")):
        return "temporal"
    if q.count(" and ") >= 1 and ("depend" in q or "affect" in q or "both" in q or "across" in q):
        return "multi_hop"
    if len(re.findall(r"\b(which|how)\b", q)) >= 2:
        return "multi_hop"
    return "factual"


def expand_query_terms(query: str) -> list[str]:
    q_low = query.lower()
    additions: list[str] = []
    for key, synonyms in _SYNONYM_MAP.items():
        if re.search(rf"\b{re.escape(key)}\b", q_low):
            for syn in synonyms:
                if syn not in q_low and syn not in additions:
                    additions.append(syn)
    return additions[:8]


def generate_multi_queries(query: str, query_type: str, expanded_terms: list[str]) -> list[str]:
    variants = [query]
    if expanded_terms:
        variants.append(f"{query} {' '.join(expanded_terms[:3])}")
    if query_type == "comparison":
        m = re.search(r"(?:compare|difference between)\s+(.+?)\s+(?:and|vs\.?|versus)\s+(.+)", query, re.I)
        if m:
            variants.append(m.group(1).strip(" ?.,"))
            variants.append(m.group(2).strip(" ?.,"))
    elif query_type == "multi_hop" and " and " in query.lower():
        parts = re.split(r"\s+and\s+", query, flags=re.I)
        for p in parts[:3]:
            p_clean = p.strip(" ?.,")
            if len(p_clean) >= 10:
                variants.append(p_clean)
    # Deduplicate preserving order
    seen: set[str] = set()
    unique: list[str] = []
    for v in variants:
        key = v.lower().strip()
        if key and key not in seen:
            seen.add(key)
            unique.append(v)
    return unique[:4]


def resolve_conversational_reference(
    query: str, conversation_history: list[dict[str, str]] | None
) -> tuple[str, bool]:
    if not conversation_history or not _PRONOUN_RE.search(query):
        return query, False
    # Pull salient topic from most recent user turn
    last_user = next(
        (m["content"] for m in reversed(conversation_history) if m.get("role") == "user" and m.get("content", "").strip()),
        "",
    )
    if not last_user:
        return query, False
    topic_words = [
        w for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-_]{2,}", last_user)
        if w.lower() not in {"what", "when", "where", "which", "does", "have", "about", "that", "this", "from", "with", "tell", "give", "show", "explain"}
    ]
    if not topic_words:
        return query, False
    context_hint = " ".join(topic_words[:6])
    return f"{query} (context: {context_hint})", True


def build_hyde_passage(query: str, query_type: str, expanded_terms: list[str]) -> str:
    """Zero-key deterministic hypothetical document expansion template."""
    extra = f" Related concepts: {', '.join(expanded_terms)}." if expanded_terms else ""
    return (
        f"Enterprise documentation section ({query_type}) answering: {query}. "
        f"Specifies policy requirements, numeric thresholds, owners, procedures, and compliance controls.{extra}"
    )


def understand_query(
    query: str,
    *,
    conversation_history: list[dict[str, str]] | None = None,
    enable_expansion: bool = True,
    enable_multi_query: bool = True,
    enable_hyde: bool = False,
) -> QueryUnderstandingResult:
    norm = normalize_query(query)
    rewritten, resolved = resolve_conversational_reference(norm, conversation_history)
    qtype = classify_query(rewritten)
    expanded = expand_query_terms(rewritten) if enable_expansion else []
    sub_qs = generate_multi_queries(rewritten, qtype, expanded) if enable_multi_query else [rewritten]
    hyde = build_hyde_passage(rewritten, qtype, expanded) if enable_hyde else None
    return QueryUnderstandingResult(
        original_query=query,
        normalized_query=norm,
        rewritten_query=rewritten,
        query_type=qtype,
        expanded_terms=expanded,
        sub_queries=sub_qs,
        hyde_document=hyde,
        coreference_resolved=resolved,
    )
