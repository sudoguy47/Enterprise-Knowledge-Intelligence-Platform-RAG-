# Implementation Roadmap

## Phase 1 — Repository Audit & Architecture
- [x] Audit repository contents, toolchain, Docker daemon, free ports, OCR options, and external API key presence.
- [x] Produce `ARCHITECTURE.md`, `IMPLEMENTATION_ROADMAP.md`, `PROJECT_STATUS.md`, `.env.example`, `.gitignore`, and ADRs (`docs/decisions/001..003`).
- **Gate**: Complete baseline documentation with honest environment findings.

## Phase 2 — Foundation (Infrastructure, Database, Auth, Security, Scaffold)
- Docker Compose (`pgvector/pgvector:pg16`, `redis:7-alpine`, `qdrant/qdrant:v1.12.6`, `backend`, `worker`, `frontend`).
- Python 3.12 virtualenv (`uv`) with CPU PyTorch and pinned dependencies.
- Normalized SQLAlchemy 2.x schema + Alembic migration `0001_initial_enterprise_schema.py` (`CREATE EXTENSION vector`).
- Argon2id auth, JWT + rotating refresh tokens, password reset, Redis brute-force/rate limits, RBAC seed, security middleware, `structlog`, `/health/live`, `/health/ready`.
- React 18 + TypeScript + Vite + Tailwind CSS scaffold (`npm run build` green).
- **Gate**: Postgres/pgvector, Redis, and Qdrant healthy; Alembic upgraded; unit & auth/health integration tests passing.

## Phase 3 — Document Intelligence
- Upload validator (allowlist, magic bytes, zip-bomb ratio, path traversal, XXE guard, SHA-256 hash).
- Pluggable parsers for all 11 formats: PDF, DOCX, DOC, TXT, Markdown, HTML, CSV, XLSX, PPTX, JSON, XML.
- Local OCR via `RapidOCR` (ONNX Runtime) + `pytesseract` fallback on image-heavy PDF pages.
- 6 configurable chunking strategies (`fixed_size`, `recursive_character`, `sentence`, `semantic`, `structure_aware`, `parent_child`) with structural protection + chunk preview API.
- 20-stage idempotent ingestion pipeline with Dramatiq worker + inline mode.
- **Gate**: All 11 formats + scanned image-only PDF OCR + all 6 chunkers + duplicate detection + stage recovery verified.

## Phase 4 — Retrieval Infrastructure
- Embedding interface with live `all-MiniLM-L6-v2` (384-dim CPU), Redis+LRU cache, dimension validation, model-mismatch guard, and controlled re-embedding migration.
- Dual live vector stores (`QdrantVectorStore` + `PgVectorStore` HNSW) with `dual` write mode.
- Acronym/code-preserving `BM25Okapi` sparse index with exact phrase & technical boosts.
- Query understanding (normalization, classification, expansion, multi-query, HyDE, conversational rewrite).
- Hybrid fusion (`RRF` and weighted) + live `cross-encoder/ms-marco-MiniLM-L-6-v2` reranking.
- **Gate**: Live Qdrant, pgvector, BM25, fusion, and Cross-Encoder integration tests passing.

## Phase 5 — RAG Engine & Conversations
- Token-aware `tiktoken` context assembler with parent-child expansion, dedup, and cross-document conflict detection.
- LLM provider abstraction (`openai`, `anthropic`, `gemini`, `ollama`, `local_extractive`).
- Grounded answers (4 epistemic sections), SSE streaming, structured JSON mode, strict `CitationVerifier`.
- Multi-conversation management, sliding memory, summaries, search, feedback, user/org isolation.
- **Gate**: Conflict detection, abstention, SSE stream, citation verification, and follow-up rewriting verified.

## Phase 6 — Advanced Intelligence
- Independently toggleable `CRAG`, `Self-RAG`, `Graph RAG` (entity/relationship extraction, alias resolution, ACL-filtered multi-hop BFS), and `Agentic RAG`.
- Long-context workflows: hierarchical document summarization, cross-document comparison, section analysis.
- **Gate**: CRAG recovery, Self-RAG filtering, multi-hop KG traversal, and comparison matrix verified.

## Phase 7 — Enterprise Features & MCP
- Complete multi-tenancy, RBAC, document-level ACLs, and consistent update/delete index cascading.
- MCP JSON-RPC 2.0 server (`POST /mcp`) + REST endpoints exposing all 9 read-only tools + gated destructive tools.
- All 16 versioned REST API groups (`/api/v1/*`) + audit logging + analytics.
- **Gate**: Tenant isolation, pre-retrieval ACL proof, cascade cleanup, and MCP protocol tests passing.

## Phase 8 — Evaluation & Real Benchmarking
- Golden enterprise corpus (10 interconnected documents including a revision conflict + unanswerable items) and 24 curated golden cases.
- Independent retrieval & generation metric calculators.
- Reproducible live benchmarks comparing Dense(Qdrant), Dense(pgvector), BM25, RRF, Weighted, Reranking, Chunking strategies, and Baseline vs. CRAG vs. Graph RAG.
- **Gate**: Actual measured benchmark report persisted to DB and `evaluation/experiments/`.

## Phase 9 — Frontend Completion (All 20 Required Pages)
- Full dark-first Slate & Amber Precision Workbench implementing all 20 required pages wired to live backend APIs.
- Seeded demo enterprise dataset via `infra/scripts/seed_demo_enterprise.py`.
- **Gate**: `npm run build` + Vitest pass + live browser inspection of key pages & flows.

## Phase 10 — Production Readiness & Final Verification
- Full unit, integration, e2e, and security test suite (tenant isolation, IDOR, prompt injection, malicious uploads, brute force).
- Complete documentation suite, backup script, `docker compose config` validation, and final `VERIFICATION_REPORT.md`.
- **Gate**: All critical tests pass and every claim in `PROJECT_STATUS.md` matches measured evidence.
