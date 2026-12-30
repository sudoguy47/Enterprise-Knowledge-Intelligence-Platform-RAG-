# Project Status — Enterprise Knowledge Intelligence Platform (RAG)

_Last updated: Phase 10 final verification (2026-12-30)_

## Audit Baseline

- **Workspace**: `d:\Windows\AI_Engineering\RAG\anti_rag` (greenfield at audit time; no `.git` repository; no commits/pushes made).
- **Host**: Windows, PowerShell 5.1, 8 logical CPU cores, 19.7 GB RAM, 348.6 GB free on `D:`.
- **Toolchain**: Python 3.12.10, `uv` 0.14.0, Node.js v26.15.0, npm 11.21.3, Docker 29.10.2, Docker Compose v5.8.1.
- **External API Keys Present**: None (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `GROQ_API_KEY`, `COHERE_API_KEY`, `HF_TOKEN`, `OLLAMA_HOST` all unset).

## Phase Checklist

- **Completed**
  - Phase 1: Repository audit, `ARCHITECTURE.md`, `IMPLEMENTATION_ROADMAP.md`, `PROJECT_STATUS.md`, `.env.example`, `.gitignore`, ADRs 001–003.
  - Phase 2: Docker Compose (`postgres` + `pgvector`, `redis`, `qdrant`, `backend`, `worker`, `frontend`), `uv` Python 3.12 venv + CPU PyTorch, Alembic `0001_initial_enterprise_schema` (34 tables + `vector` + HNSW), Argon2id/JWT/rotating refresh tokens, RBAC seed, security middleware, `structlog`, `/health/live`, `/health/ready`.
  - Phase 3: Upload validator, 11-format parsers + `RapidOCR`, 6 chunking strategies + atomic protectors + chunk preview API, 20-stage idempotent ingestion pipeline + Dramatiq worker.
  - Phase 4: `all-MiniLM-L6-v2` (384d CPU) embeddings + Redis cache + mismatch guard + migration, dual live vector stores (`Qdrant` + `pgvector`), acronym-preserving `BM25Okapi`, query understanding, RRF/weighted fusion, `ms-marco-MiniLM-L-6-v2` Cross-Encoder reranking.
  - Phase 5: `tiktoken` context assembler + conflict detection, LLM provider abstraction (`local_extractive`, `openai`, `anthropic`, `gemini`, `ollama`), SSE streaming, citation verifier, conversation memory/feedback.
  - Phase 6: Toggleable `CRAG`, `Self-RAG`, `Graph RAG` (ACL-filtered multi-hop BFS), `Agentic RAG`, hierarchical summarization, cross-document comparison.
  - Phase 7: Multi-tenancy, RBAC, document-level ACLs, update/delete cascade, MCP JSON-RPC 2.0 server (11 tools), all 16 REST API groups, audit logs, analytics.
  - Phase 8: Golden corpus (10 docs, 24 cases), independent retrieval & generation metrics, 11-way live benchmark suite persisted to DB and `evaluation/experiments/BENCHMARK_REPORT.md`.
  - Phase 9: Complete 20-page dark-first React workbench (`npm run build` green), seeded demo workspace (`admin@acme-enterprise.io` / `AdminPassword!2026`), live browser verification (7/7 checks passed, 0 console/API errors).
  - Phase 10: 13/13 `pytest` tests passing across `unit/`, `integration/`, `e2e/`, `security/`; `docker compose config` valid; docs suite + `docs/VERIFICATION_REPORT.md` complete.
- **In Progress**: None.
- **Pending (Requires External Credentials / Production Infra)**:
  - Live verification of external cloud LLM APIs (`openai`, `anthropic`, `gemini`, `ollama`) once API keys are supplied.
  - Production TLS termination, secrets rotation, SMTP password-reset delivery, and load testing on dedicated Linux/GPU infrastructure.

## Integration Status

| Component | Mode | Status |
|---|---|---|
| PostgreSQL 16 + `pgvector` v1.0.0 | Local Docker (`ekip-postgres`) | Verified healthy (`82` vectors indexed) |
| Qdrant v1.12.6 | Local Docker (`ekip-qdrant`) | Verified healthy (`82` points in `ekip_chunks_v1`) |
| Redis 7 | Local Docker (`ekip-redis`) | Verified healthy |
| `all-MiniLM-L6-v2` (384d) | Local CPU | Verified live & cached |
| `ms-marco-MiniLM-L-6-v2` Cross-Encoder | Local CPU | Verified live |
| `RapidOCR` ONNX Runtime | Local CPU | Verified live on scanned image-only PDF |
| `LocalExtractiveGroundedProvider` | Built-in zero-key | Verified live (transparently labeled `local_extractive`) |
| OpenAI / Anthropic / Gemini / Ollama | External HTTP/SDK | Implemented; unconfigured (no API keys in env) |

## Test Results

- `pytest backend/tests -v`: **13 passed, 0 failed** (`23.02s`) — `unit` (6), `integration` (2), `e2e` (1), `security` (4).
- `frontend`: `tsc -b && vite build` clean (0 errors).
- `docker compose config --quiet`: valid.
- Live browser verification (`http://localhost:5173`): **7/7 checks passed**, 0 console errors, 0 failed API calls.

## Performance Measurements

- Measured CPU benchmark averages (24 golden cases):
  - `2_Dense_PgVector_NoRerank`: `169.7 ms` avg (`NDCG@5=0.996`, `MRR=1.000`, `CitAcc=1.000`)
  - `3_Sparse_BM25_NoRerank`: `159.4 ms` avg (`NDCG@5=0.983`, `MRR=0.977`, `CitAcc=1.000`)
  - `6_Hybrid_RRF_CrossEncoder`: `1233.8 ms` avg (`NDCG@5=1.000`, `MRR=1.000`, `Faith=0.749`, `CitAcc=0.958`)
  - `8_CRAG_Hybrid_CrossEncoder`: `945.7 ms` avg (`NDCG@5=1.000`, `MRR=1.000`, `Faith=0.752`, `CitAcc=0.958`)
- Single-doc warm ingestion (20 stages, dual Qdrant + pgvector + KG): ~`50–235 ms`.

## Known Bugs / Risks

- No open bugs after fixing `weighted_score_fusion` normalization, `QdrantVectorStore` `RLock` deadlock, Windows PyTorch/tokenizers thread caps, and `.local` demo email domain validation.
- See [docs/VERIFICATION_REPORT.md](docs/VERIFICATION_REPORT.md) for full details and production hardening notes.
