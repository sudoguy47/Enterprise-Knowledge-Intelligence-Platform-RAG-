# Architecture Documentation & Diagram Index

Editable Mermaid (`.mmd`) diagram sources live under `docs/diagrams/` and reflect the **actual verified implementation**.

| Diagram | Source File | Purpose |
| --- | --- | --- |
| High-Level System Architecture | [system-architecture.mmd](../diagrams/system-architecture.mmd) | Full-stack components, middleware, RAG pipeline, and backing Docker services |
| 20-Stage Ingestion Pipeline | [ingestion-pipeline.mmd](../diagrams/ingestion-pipeline.mmd) | Upload validation, 11-format parsing, OCR branch, chunking, dual indexing, retry |
| Hybrid Retrieval Pipeline | [retrieval-pipeline.mmd](../diagrams/retrieval-pipeline.mmd) | Pre-retrieval ACL scoping, query understanding, dense/sparse/graph, fusion, reranking |
| RAG Answer Generation Workflow | [rag-workflow.mmd](../diagrams/rag-workflow.mmd) | CRAG/Agentic/Self-RAG orchestration, conflict check, abstention, citation verifier |
| Authentication & Authorization Flow | [authentication-flow.mmd](../diagrams/authentication-flow.mmd) | Rate-limited Argon2id login, JWT issuance, RBAC, and `AccessScope` resolution |
| Database Entity Relationship Diagram | [database-erd.mmd](../diagrams/database-erd.mmd) | Normalized PostgreSQL 16 schema across all 33 domain tables |
| Deployment Architecture | [deployment-architecture.mmd](../diagrams/deployment-architecture.mmd) | Local dev (`:5173` → `:8080`) vs containerized `docker-compose.yml` deployment |
| Security Boundaries | [security-boundaries.mmd](../diagrams/security-boundaries.mmd) | Untrusted input, application, tenant/ACL, storage, and external provider boundaries |
| MCP Integration | [mcp-integration.mmd](../diagrams/mcp-integration.mmd) | JSON-RPC 2.0 `POST /mcp` lifecycle, RBAC, rate limit, and audit logging |
| Evaluation Pipeline | [evaluation-pipeline.mmd](../diagrams/evaluation-pipeline.mmd) | Golden dataset execution, retrieval/generation metrics, and benchmark persistence |

## Architecture Decision Records (ADRs)
- [ADR-001: Modular Monolith Architecture](../decisions/001-modular-monolith.md)
- [ADR-002: Dual Vector Store Abstraction (Qdrant + pgvector)](../decisions/002-dual-vectorstore-abstraction.md)
- [ADR-003: Pre-Retrieval Tenant and Document ACL Enforcement](../decisions/003-pre-retrieval-acl-enforcement.md)
