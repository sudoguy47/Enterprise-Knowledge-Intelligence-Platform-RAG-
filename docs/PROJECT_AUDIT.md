# Project Audit — Enterprise Knowledge Intelligence Platform (RAG)

_Audit Date: 2026-12-30 | Audited Branch: pre-init local working tree (no existing `.git` history)_

## 1. Project Overview

The **Enterprise Knowledge Intelligence Platform (EKIP)** is a full-stack Retrieval-Augmented Generation (RAG) workbench built as a **layered modular monolith** (Python 3.12 + FastAPI + PostgreSQL 16/`pgvector` + Qdrant + Redis + Dramatiq) paired with a React 18 + TypeScript + Vite + Tailwind CSS frontend (20 routes). It runs **100% locally** out of the box using CPU neural models (`all-MiniLM-L6-v2` embeddings, `ms-marco-MiniLM-L-6-v2` cross-encoder reranker, `RapidOCR` ONNX Runtime) and a transparent zero-key grounded synthesizer (`local_extractive`).

## 2. Existing Architecture

- **Backend**: `backend/app/` (71 Python source files) organized into `api/v1`, `core`, `models`, `security`, `observability`, `parsers`, `chunking`, `embeddings`, `vectorstores`, `retrieval`, `reranking`, `ingestion`, `workers`, `rag`, `agents`, `graph`, `mcp`, `evaluation`, and `services`.
- **Database**: 34 PostgreSQL tables (33 domain tables + `alembic_version`) managed via SQLAlchemy 2.1.10 and Alembic `0001_initial_enterprise_schema`, with `pgvector` `1.0.0` HNSW cosine index on `document_chunks.embedding`.
- **Frontend**: `frontend/src/` (18 TypeScript/TSX source files) implementing a dark-first enterprise workbench with Vite proxying `/api`, `/mcp`, and `/health` to the backend (default port `8080`).
- **Infrastructure**: `docker-compose.yml` defining `postgres`, `redis`, `qdrant`, `backend`, `worker`, and `frontend`; Dockerfiles in `infra/docker/`; Prometheus config in `infra/monitoring/prometheus.yml`; helper scripts in `infra/scripts/`.
- **Evaluation**: Golden dataset (`evaluation/datasets/enterprise_golden_v1.json`, 10 documents / 24 cases), reproducible runner (`evaluation/benchmarks/run_benchmarks.py`), and measured results (`evaluation/experiments/BENCHMARK_REPORT.md`).

## 3. Technology Inventory (Verified From Actual Manifests & Environment)

### Backend (`backend/pyproject.toml` + installed venv)
- Python `3.12.10`, FastAPI `0.170.4`, Uvicorn `0.58.0`, Pydantic `2.14.4`, Pydantic Settings `2.16.4`
- SQLAlchemy `2.1.10`, Alembic `1.20.1`, `psycopg` `3.3.11`, `pgvector` `0.5.1`
- `qdrant-client` `1.21.0`, `redis` `5.3.1`, `dramatiq` `1.18.0`
- `argon2-cffi` `23.1.0`, `PyJWT` `2.15.1`, `structlog` `24.4.0`, `httpx` `0.29.0`
- Parsers & OCR: `PyMuPDF` `1.28.2`, `python-docx` `1.2.0`, `olefile` `0.47`, `openpyxl` `3.1.5`, `python-pptx` `1.0.2`, `beautifulsoup4` `4.15.0`, `defusedxml` `0.7.1`, `charset-normalizer` `3.5.3`, `Pillow` `11.3.0`, `rapidocr-onnxruntime` `1.4.4`, `pytesseract` `0.3.13`
- Retrieval & ML: `rank-bm25` `0.2.2`, `sentence-transformers` `3.4.1`, `torch` `2.16.0+cpu`, `transformers` `4.57.6`, `tiktoken` `0.14.0`, `numpy` `2.6.0`
- Testing: `pytest` `8.4.2`, `pytest-asyncio` `0.26.0`, `pytest-cov` `6.3.0`

### Frontend (`frontend/package.json`)
- React `^18.3.1`, React DOM `^18.3.1`, React Router DOM `^6.28.1`, `lucide-react` `^0.469.0`
- TypeScript `^5.7.2`, Vite `^6.0.6`, Tailwind CSS `^3.4.17`, PostCSS `^8.4.49`, Autoprefixer `^10.4.20`

### Backing Container Images (`docker-compose.yml`)
- `pgvector/pgvector:pg16`, `qdrant/qdrant:v1.12.6`, `redis:7-alpine`, `python:3.12-slim`, `node:22-alpine`, `nginx:1.27-alpine`

## 4. Feature Implementation Matrix

Classification key: `TESTED` (automated/live test passed), `IMPLEMENTED` (verified in source code), `CONFIGURED` (wired but external dependency/key not present), `PARTIALLY IMPLEMENTED`, `EXPERIMENTAL`, `PLANNED`, `NOT AVAILABLE`.

| Feature Area | Capability | Classification | Source Evidence |
| --- | --- | --- | --- |
| Auth & Tenancy | Argon2id hashing, JWT, refresh-token rotation + reuse detection | TESTED | `backend/app/services/auth_service.py`, `backend/tests/integration/test_e2e_platform.py` |
| Auth & Tenancy | Password reset request/confirm (`dev_reset_token` in dev) | TESTED | `backend/tests/e2e/test_full_workflows.py` |
| Auth & Tenancy | SMTP email delivery for password resets | NOT AVAILABLE | Not wired; dev token only when `APP_ENV=development` |
| Auth & Tenancy | Multi-tenant orgs, workspaces, teams, 5-role RBAC | TESTED | `backend/app/security/rbac.py`, `backend/app/api/v1/tenancy.py` |
| Auth & Tenancy | Document-level ACLs (`workspace`, `restricted`, `owner_only`) | TESTED | `backend/app/security/dependencies.py` |
| Ingestion | Upload validation (extension, magic bytes, PE/ELF, zip bomb, XXE, path traversal, SHA-256) | TESTED | `backend/app/parsers/validator.py`, `backend/tests/security/test_security_suite.py` |
| Ingestion | 11-format pluggable parsers (`PDF`, `DOCX`, `DOC`, `TXT`, `MD`, `HTML`, `CSV`, `XLSX`, `PPTX`, `JSON`, `XML`) | TESTED | `backend/app/parsers/implementations.py`, `backend/tests/unit/test_core_modules.py` |
| Ingestion | Local OCR (`rapidocr-onnxruntime`) on scanned image-only PDFs | TESTED | `backend/app/parsers/ocr.py` |
| Ingestion | `pytesseract` fallback OCR | CONFIGURED | Binary not in Windows PATH; installed in `Dockerfile.backend` |
| Ingestion | 6 chunkers (`fixed_size`, `recursive_character`, `sentence`, `semantic`, `structure_aware`, `parent_child`) | TESTED | `backend/app/chunking/strategies.py` |
| Ingestion | Pre-index chunk preview (`POST /api/v1/ingestion/preview-chunks`) | TESTED | `backend/app/api/v1/documents.py` |
| Ingestion | 20-stage idempotent ingestion pipeline (inline mode) | TESTED | `backend/app/ingestion/pipeline.py` |
| Ingestion | Async Dramatiq worker (`INGESTION_EXECUTION_MODE=dramatiq`) | IMPLEMENTED | `backend/app/workers/tasks.py` (inline mode used in tests/local dev) |
| Embeddings | Local CPU `all-MiniLM-L6-v2` (384d) + Redis cache + mismatch guard | TESTED | `backend/app/embeddings/providers.py`, `base.py` |
| Embeddings | OpenAI-compatible & Ollama embedding providers | CONFIGURED | No `OPENAI_API_KEY` or `OLLAMA_HOST` present |
| Embeddings | Controlled re-embedding migration | TESTED | `backend/app/embeddings/migration.py`, `backend/tests/e2e/test_full_workflows.py` |
| Vector Stores | Dual live `QdrantVectorStore` + `PgVectorStore` (HNSW cosine) | TESTED | `backend/app/vectorstores/` (82 == 82 vector parity verified) |
| Retrieval | Acronym/code-preserving `BM25Okapi` sparse search | TESTED | `backend/app/retrieval/bm25_index.py` |
| Retrieval | Query normalization, classification, expansion, multi-query, coreference rewrite | TESTED | `backend/app/retrieval/query_understanding.py` |
| Retrieval | Optional HyDE passage expansion | IMPLEMENTED | `build_hyde_passage` deterministic template |
| Retrieval | Hybrid RRF and Weighted score fusion + deduplication | TESTED | `backend/app/retrieval/fusion.py` |
| Reranking | Local CPU `cross-encoder/ms-marco-MiniLM-L-6-v2` | TESTED | `backend/app/reranking/reranker.py` |
| RAG Engine | Token-aware `tiktoken` context assembly + parent-child expansion + conflict detection | TESTED | `backend/app/rag/context_assembler.py` |
| RAG Engine | Zero-key `local_extractive` grounded synthesizer + SSE streaming | TESTED | `backend/app/rag/providers.py`, `backend/app/api/v1/search_chat.py` |
| RAG Engine | `openai`, `anthropic`, `gemini`, `ollama` LLM adapters | CONFIGURED | Honest `configured: false` status when keys unset |
| RAG Engine | Strict `[S#]` citation verifier (flags fabricated markers) | TESTED | `backend/app/rag/citation_verifier.py` |
| Advanced RAG | CRAG, Self-RAG, Agentic RAG (multi-step decomposition) | TESTED | `backend/app/rag/orchestrator.py`, `backend/app/agents/research_agent.py` |
| Advanced RAG | Knowledge Graph extraction + ACL-filtered multi-hop BFS (`Graph RAG`) | TESTED | `backend/app/graph/kg_service.py` |
| Long Context | Document summarize & cross-document compare | TESTED | `backend/app/agents/research_agent.py` |
| Memory | Multi-conversation CRUD, search, rolling summary, feedback | TESTED | `backend/app/services/conversation_service.py` |
| MCP | JSON-RPC 2.0 (`POST /mcp`) & REST (`/api/v1/mcp/*`), 11 tools + RBAC + `confirm=true` | TESTED | `backend/app/mcp/server.py` |
| Evaluation | Golden dataset (10 docs, 24 cases), retrieval/gen metrics, 11-way benchmark | TESTED | `backend/app/evaluation/`, `evaluation/benchmarks/run_benchmarks.py` |
| Observability | `structlog` JSON logs with redaction, correlation/trace IDs, Prometheus `/metrics`, `/health/live`, `/health/ready` | TESTED | `backend/app/observability/`, `backend/app/security/middleware.py` |
| Security | Prompt-injection scan/delimiters, SSRF helper, security headers, rate limiter, audit logs | TESTED | `backend/app/security/` |
| Frontend | 20-route dark-first React workbench | TESTED | `frontend/src/App.tsx`, `npm run build` + 7/7 live browser checks |
| CI/CD | GitHub Actions workflows & templates | PLANNED | To be added in this documentation pass |

## 5. External Integrations

- **Local Docker (Live & Verified)**: PostgreSQL 16 + `pgvector` `1.0.0`, Qdrant `v1.12.6`, Redis `7-alpine`.
- **Hugging Face Hub (Cached Locally)**: `sentence-transformers/all-MiniLM-L6-v2` and `cross-encoder/ms-marco-MiniLM-L-6-v2`.
- **External Cloud APIs (Unconfigured)**: OpenAI, Anthropic, Google Gemini, Ollama — no API keys or host endpoints are set.

## 6. Test Coverage & Results

- `pytest backend/tests -v`: **13 passed, 0 failed** in `23.02s` (`unit`: 6, `integration`: 2, `e2e`: 1, `security`: 4).
- `frontend`: `tsc -b && vite build` clean (`0` errors, `283.07 kB` JS bundle).
- Live browser verification (`http://localhost:5173`): **7/7 checks passed** (`0` console errors, `0` failed API calls).

## 7. Known Bugs & Fixed Issues

No critical open bugs remain. Four bugs were discovered and fixed during verification:
1. `QdrantVectorStore.ensure_collection()` non-reentrant `threading.Lock` deadlock → fixed with `threading.RLock()`.
2. `weighted_score_fusion` min-max tie on 2-item lists → fixed with max-value scaling.
3. Windows PyTorch/ONNXRuntime/tokenizers thread contention → fixed with `TOKENIZERS_PARALLELISM=false`, `OMP/MKL/OPENBLAS_NUM_THREADS=2`, `torch.set_num_threads(2)`.
4. Seeded `@acme-enterprise.local` email rejected by Pydantic `EmailStr` → migrated to `@acme-enterprise.io` and improved FastAPI 422 array formatting in `apiClient.ts`.

## 8. Security Observations

- Strong pre-retrieval ACL enforcement across Qdrant, `pgvector`, BM25, Knowledge Graph, and Redis cache keys (`acl_hash`).
- Development-only convenience: `password-reset/request` returns `dev_reset_token` when `APP_ENV=development`; must remain disabled in production.
- In-memory fallbacks exist for `CacheService` and `RateLimiter` if Redis is unreachable (keeps availability high, though multi-replica rate limits require live Redis).
- `backend/.env` is present locally and excluded via `.gitignore` (must never be committed).
- `PyMuPDF` uses **AGPL-3.0 / Commercial** dual licensing — enterprise commercial adopters distributing modified code should verify license compliance.

## 9. Technical Debt & Missing Documentation (Addressed in This Pass)

- Missing root `LICENSE` (flagging license selection for repository owner instead of assuming MIT), `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `CHANGELOG.md`, `ROADMAP.md`, `.editorconfig`.
- Missing `.github/` templates, Dependabot config, and CI/doc-validation workflows.
- Missing standalone `.mmd` Mermaid diagram files, comprehensive API guides, threat model, evaluation methodology, and `THIRD_PARTY_NOTICES.md`.
- Note: `docs/api/api_reference.md` and `docs/VERIFICATION_REPORT.md` reference default backend port `8000`; local `vite.config.ts` was updated to proxy to `8080` because `file1-api-1` occupies port `8000` on this host.
- Minor upstream warning: `fitz` deprecation notice in PyMuPDF (use `import pymupdf`) and `httpx2` warning from `starlette.testclient`.
