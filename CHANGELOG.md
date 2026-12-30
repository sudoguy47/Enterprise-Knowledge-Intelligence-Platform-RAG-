# Changelog

All notable changes to the **Enterprise Knowledge Intelligence Platform (RAG)** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.0.0] - 2026-12-30

### Added
- Full layered modular-monolith FastAPI backend (`backend/app/`) with 16 versioned REST API groups and `/health/live`, `/health/ready`.
- Normalized SQLAlchemy 2.x schema and Alembic migration `0001_initial_enterprise_schema` (34 PostgreSQL tables with `pgvector` HNSW cosine index).
- Argon2id password hashing, JWT access tokens, rotating refresh tokens with family-wide reuse detection, password reset workflow, Redis rate limiting, RBAC (5 roles, 14 permissions), and document-level ACLs.
- Upload validator supporting 11 formats (`PDF`, `DOCX`, `DOC`, `TXT`, `MD`, `HTML`, `CSV`, `XLSX`, `PPTX`, `JSON`, `XML`) with magic-byte, PE/ELF, XXE, zip-bomb, path-traversal, and SHA-256 duplicate checks.
- Local OCR via `rapidocr-onnxruntime` (plus `pytesseract` fallback in Docker) and 6 configurable chunking strategies with atomic table/code/list protection.
- 20-stage idempotent ingestion pipeline with Dramatiq worker (`backend/app/workers/tasks.py`).
- Provider-independent embeddings (`sentence-transformers/all-MiniLM-L6-v2` 384d CPU), Redis caching, compatibility guard, and controlled re-embedding migration.
- Dual live vector stores (`QdrantVectorStore` + `PgVectorStore`), acronym-preserving `BM25Okapi`, query understanding, RRF/weighted fusion, and `cross-encoder/ms-marco-MiniLM-L-6-v2` reranking.
- Token-aware context assembly with parent-child expansion, cross-document conflict detection, prompt-injection scanning/XML delimiters, transparent zero-key `local_extractive` grounded synthesizer, cloud LLM adapters (`openai`, `anthropic`, `gemini`, `ollama`), SSE streaming, and citation verifier.
- Toggleable `CRAG`, `Self-RAG`, `Graph RAG` (ACL-filtered multi-hop BFS), `Agentic RAG`, document summarize, and cross-document compare.
- Authenticated MCP JSON-RPC 2.0 server (`POST /mcp`) exposing 9 read-only and 2 permission-gated mutating tools.
- Evaluation framework with golden enterprise dataset (10 docs, 24 cases) and reproducible 11-way benchmark runner.
- Dark-first 20-route React 18 + TypeScript + Vite + Tailwind CSS enterprise workbench (`frontend/`).
- Automated `pytest` suites across `unit/`, `integration/`, `e2e/`, and `security/` (13 passing tests).
- Comprehensive repository documentation, 10 Mermaid architecture diagrams, GitHub templates, and CI workflows.

### Fixed
- Resolved non-reentrant `threading.Lock` deadlock in `QdrantVectorStore.ensure_collection()` by switching to `threading.RLock()`.
- Improved `weighted_score_fusion` normalization to scale by max value instead of min-max crushing the lower candidate in 2-item inputs.
- Pinned PyTorch/OpenMP/tokenizers thread limits (`TOKENIZERS_PARALLELISM=false`, `OMP/MKL/OPENBLAS_NUM_THREADS=2`, `torch.set_num_threads(2)`) to prevent Windows CPU threadpool deadlocks.
- Migrated seeded demo user emails from `.local` (rejected by Pydantic `EmailStr`) to `@acme-enterprise.io` and improved FastAPI 422 validation error display in `apiClient.ts`.
- Updated Vite dev proxy target default to `http://127.0.0.1:8080` (configurable via `VITE_API_TARGET`) to avoid port `8000` conflicts.

### Security
- Enforced pre-retrieval tenant and document ACL filtering across Qdrant, `pgvector`, BM25, Knowledge Graph, and Redis cache keys (`acl_hash`).
- Separated mutating MCP tools behind explicit `mcp:write` / `documents:delete` permissions and `confirm=true` guard.
