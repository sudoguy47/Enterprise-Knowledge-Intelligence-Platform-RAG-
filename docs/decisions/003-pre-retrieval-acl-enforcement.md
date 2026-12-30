# ADR-003: Pre-Retrieval Tenant and Document ACL Enforcement

## Status
Accepted

## Context
Post-filtering vector or keyword search results after retrieval creates three severe vulnerabilities: (1) cross-tenant/unauthorized data leakage if a filter step is bypassed, (2) empty or degraded top-K results when unauthorized high-scoring chunks displace authorized ones, and (3) side-channel inference via LLM context contamination or cache hits.

## Decision
Compute the caller's exact `AccessScope` (`organization_id`, `workspace_id`, `user_id`, `role`, `team_ids`, `allowed_document_ids`, `acl_hash`) once per request **before** any retrieval operation. Pass this scope into:
- Qdrant `Filter(must=[...])` payload predicates,
- PostgreSQL `pgvector` SQL `WHERE` joins,
- BM25 candidate document masks,
- Knowledge Graph BFS node/edge document joins, and
- Redis retrieval cache keys (via `acl_hash`).

Never retrieve unauthorized chunks and ask an LLM to redact them.

## Consequences
- Provable zero cross-tenant or unauthorized document leakage.
- Consistent top-K quality regardless of how many restricted documents exist in a workspace.
- Cache entries are mathematically isolated per effective permission scope.
