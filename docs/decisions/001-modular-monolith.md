# ADR-001: Modular Monolith Architecture

## Status
Accepted

## Context
The platform requires 21 distinct logical capabilities spanning auth, document management, parsing/OCR, chunking, embeddings, dual vector storage, BM25, reranking, RAG orchestration, Knowledge Graph, agentic workflows, MCP server, evaluation, analytics, and audit logging. Splitting these into premature microservices would introduce distributed-transaction failure modes, network latency overhead, deployment friction, and duplicated tenant/ACL logic.

## Decision
Build a **layered modular monolith** in `backend/app/` with explicit domain boundaries (`core`, `models`, `schemas`, `repositories`, `services`, `parsers`, `chunking`, `embeddings`, `vectorstores`, `retrieval`, `reranking`, `rag`, `agents`, `graph`, `mcp`, `evaluation`, `security`, `observability`, `workers`). Run background ingestion and evaluation jobs in a separate `Dramatiq` worker process sharing the same codebase and Redis broker.

## Consequences
- Strong transactional consistency across documents, versions, chunks, ACLs, and audit logs.
- Simplified local development, testing, and debugging.
- Clean interface boundaries allow extracting compute-heavy services (e.g., OCR/embedding worker pool) later without rewriting business logic.
