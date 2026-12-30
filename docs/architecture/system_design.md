# System Design Overview

See root [ARCHITECTURE.md](../../ARCHITECTURE.md) for the complete 21-component layered modular-monolith architecture, data flows, database ERD, and security trust boundaries.

## Key Engineering Highlights
- **Dual Vector Store**: Every indexed leaf chunk is written to both `Qdrant` (cosine payload-indexed) and `PostgreSQL pgvector` (`vector(384)` HNSW cosine) when `VECTOR_STORE_MODE=dual`.
- **Pre-Retrieval ACL**: `resolve_access_scope()` computes exact allowed document IDs from RBAC, ownership, teams, and `document_acls` before any dense, sparse, graph, or cache lookup.
- **20-Stage Idempotent Pipeline**: All stages are recorded with millisecond durations in `ingestion_jobs.stage_history` and support safe retry/resume without leaving orphaned chunks.
- **Local Neural Intelligence**: Runs CPU `sentence-transformers/all-MiniLM-L6-v2` (384d), CPU `cross-encoder/ms-marco-MiniLM-L-6-v2`, and `RapidOCR` ONNX Runtime out of the box with zero external API keys required.
- **Transparent Provider Integrity**: Cloud LLM providers (`openai`, `anthropic`, `gemini`, `ollama`) are fully implemented and honestly report `configured: false` until credentials are provided.
