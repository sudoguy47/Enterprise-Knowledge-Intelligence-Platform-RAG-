# Final Verification Report — Enterprise Knowledge Intelligence Platform (RAG)

_Verified: 2026-12-30 on Windows 11 / PowerShell 5.1 / Python 3.12.10 / Node.js v26.15.0 / Docker 29.10.2_

## 1. Automated Test Suite Results

Command: `.\backend\.venv\Scripts\pytest.exe backend/tests -v`

| Suite | File | Tests | Result |
| --- | --- | ---: | --- |
| Unit | `backend/tests/unit/test_core_modules.py` | 6 | **6 passed** |
| Integration | `backend/tests/integration/test_e2e_platform.py` | 2 | **2 passed** |
| End-to-End | `backend/tests/e2e/test_full_workflows.py` | 1 | **1 passed** |
| Security | `backend/tests/security/test_security_suite.py` | 4 | **4 passed** |
| **Total** | | **13** | **13 passed, 0 failed (23.02s)** |

_One upstream deprecation warning: `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.`_

### Key Behaviors Verified Automatically
- Argon2id password hashing, JWT access tokens, rotating refresh tokens with family-wide reuse detection, password reset request/confirm.
- All **11 document formats** parsed (`PDF`, `DOCX`, `DOC`, `TXT`, `MD`, `HTML`, `CSV`, `XLSX`, `PPTX`, `JSON`, `XML`) plus real **RapidOCR ONNX Runtime** extraction on an image-only scanned PDF.
- All **6 chunking strategies** (`fixed_size`, `recursive_character`, `sentence`, `semantic`, `structure_aware`, `parent_child`) with atomic table/code/list protection and pre-index chunk preview API.
- **20-stage idempotent ingestion pipeline** writing to **both** Qdrant (`v1.12.6`) and PostgreSQL `pgvector` (`1.0.0`, HNSW cosine index), plus `BM25Okapi` and Knowledge Graph extraction.
- Cross-document numeric conflict detection (`90 days` vs `365 days`), abstention on unanswerable questions, citation verification flagging fabricated `[S9]` markers, SSE streaming (`retrieval_trace`, `token`, `citations`, `done`).
- Pre-retrieval ACL & multi-tenant isolation: cross-tenant searches return `[]`; viewer cannot retrieve `owner_only` documents; IDOR probes return `404`; viewer privilege-escalation probes return `403`.
- Malicious upload rejection: spoofed `.pdf` (`MZ` header), spoofed `.docx` (non-ZIP), path traversal (`../../evil.md`), XXE XML payload, disallowed `.exe`.
- Prompt-injection neutralization inside retrieved documents; SSRF guard blocking `localhost` / link-local `169.254.169.254`.
- Login brute-force rate limiting returning `429`.
- MCP JSON-RPC 2.0 server (`POST /mcp`): 11 tools (`9` read-only + `2` mutating), RBAC enforcement, `confirm=true` guard on `delete_document`.
- Document v2 replacement and cascading deletion verified across both Qdrant and `pgvector`.
- Controlled re-embedding migration (`POST /api/v1/models/migrate-embeddings`) and embedding model-mismatch guard.

## 2. Live RAG Comparative Benchmarks

Source: `evaluation/experiments/BENCHMARK_REPORT.md` (10 documents, 24 golden cases including conflicts & unanswerable items; CPU `all-MiniLM-L6-v2` 384d + CPU `ms-marco-MiniLM-L-6-v2` + `local_extractive`):

| Experiment | P@3 | R@5 | HitRate@5 | MRR | NDCG@5 | Faithfulness | CitAcc | Hallucination | Avg Latency (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `1_Dense_Qdrant_NoRerank` | 0.379 | 1.000 | 1.000 | 1.000 | 0.996 | 0.719 | 1.000 | 0.281 | 585.1 |
| `2_Dense_PgVector_NoRerank` | 0.379 | 1.000 | 1.000 | 1.000 | 0.996 | 0.719 | 1.000 | 0.281 | 169.7 |
| `3_Sparse_BM25_NoRerank` | 0.379 | 1.000 | 1.000 | 0.977 | 0.983 | 0.704 | 1.000 | 0.296 | 159.4 |
| `4_Hybrid_RRF_NoRerank` | 0.379 | 1.000 | 1.000 | 1.000 | 1.000 | 0.593 | 0.750 | 0.407 | 201.7 |
| `5_Hybrid_Weighted_NoRerank` | 0.379 | 1.000 | 1.000 | 1.000 | 0.996 | 0.684 | 1.000 | 0.316 | 235.5 |
| `6_Hybrid_RRF_CrossEncoder` | 0.379 | 1.000 | 1.000 | 1.000 | 1.000 | 0.749 | 0.958 | 0.252 | 1233.8 |
| `7_GraphRAG_Hybrid_CrossEncoder` | 0.379 | 1.000 | 1.000 | 1.000 | 1.000 | 0.749 | 0.958 | 0.252 | 1062.1 |
| `8_CRAG_Hybrid_CrossEncoder` | 0.379 | 1.000 | 1.000 | 1.000 | 1.000 | 0.752 | 0.958 | 0.248 | 945.7 |

### Chunking Comparison (Hybrid RRF + CrossEncoder)

| Strategy | P@3 | R@5 | HitRate@5 | MRR | NDCG@5 | Faithfulness | CitAcc | Avg Latency (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `fixed_size` | 0.379 | 1.000 | 1.000 | 1.000 | 1.000 | 0.799 | 1.000 | 848.9 |
| `structure_aware` | 0.379 | 1.000 | 1.000 | 1.000 | 1.000 | 0.749 | 0.958 | 1055.6 |
| `parent_child` | 0.379 | 1.000 | 1.000 | 1.000 | 1.000 | 0.717 | 0.917 | 1063.3 |

## 3. Live Browser Verification (20-Page React Workbench)

Verified on `http://localhost:5173` against live FastAPI (`127.0.0.1:8000`), PostgreSQL 16 + `pgvector`, Qdrant `v1.12.6`, and Redis 7 (**0 console errors, 0 failed API requests**):
- **Login (`/login`)**: Admin quick-fill (`admin@acme-enterprise.io`) redirected to `/dashboard`.
- **Dashboard (`/dashboard`)**: `10/10` indexed docs, `14` leaf chunks, `32` KG entities (`20` relationships), `5` citations, `6` completed ingestion jobs, latest eval `8_CRAG_Hybrid_CrossEncoder` (`HitRate@5: 100.0%`, `MRR: 1.000`, `CitAcc: 95.8%`).
- **Knowledge Graph (`/knowledge-base`)**: Live extracted entities (`OAuth2`, `OIDC`, `AES-256`, `TLS 1.3`, `AuthGateway`, `KeyVaultService`, `ISO-27001`) and relationship triples.
- **AI Chat (`/chat`)**: Streaming grounded answer with 4 epistemic sections, conflict banner (`90 day vs 365 day`), and clickable amber `S1` citation pill opening the Evidence Inspector (`score 0.997`, `verified`).
- **RAG Playground (`/playground`)**: Live Query Understanding, Latency Waterfall, and Dense/BM25/Fused/Selected score tabs.
- **Evaluations (`/evaluations`)**: All 8 live benchmark runs rendered with full metric columns.
- **System Health (`/admin/monitoring`)**: PostgreSQL 16 + `pgvector v1.0.0` (`82` vectors), Qdrant `ekip_chunks_v1` (`82` points), Redis (`healthy`), `all-MiniLM-L6-v2` (`ready`), `ms-marco-MiniLM-L-6-v2` (`loaded`), `rapidocr_onnxruntime` (`true`).

## 4. Bugs Caught & Fixed During Verification
1. **`weighted_score_fusion` normalization tie (`backend/app/retrieval/fusion.py`)**: Changed min-max normalization to max-value scaling so the lower-scoring hit in a 2-item list retains its non-zero relative weight.
2. **Non-reentrant lock deadlock (`backend/app/vectorstores/qdrant_store.py`)**: `ensure_collection()` held `threading.Lock` while calling `_get_client()`, deadlocking whenever an upload ran before `/health/ready`. Fixed with `threading.RLock()` and resolving `_get_client()` prior to locking.
3. **Windows PyTorch/tokenizers thread contention (`backend/app/core/config.py`, `providers.py`, `reranker.py`)**: Added `TOKENIZERS_PARALLELISM=false`, `OMP_NUM_THREADS=2`, `MKL_NUM_THREADS=2`, `OPENBLAS_NUM_THREADS=2`, and `torch.set_num_threads(2)`.
4. **Demo email `.local` TLD rejected by Pydantic `EmailStr`**: Migrated seeded demo users and quick-fill buttons from `@acme-enterprise.local` to `@acme-enterprise.io` and improved FastAPI 422 array formatting in `frontend/src/services/apiClient.ts`.

## 5. Honest Integration Disclosure & Remaining Production Risks
- **Unconfigured External Cloud LLM APIs**: `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, and `OLLAMA_HOST` are not set in this environment. Those provider classes are fully implemented and honestly report `configured: false` in `/api/v1/models`; live generative synthesis was not run against external paid APIs. Out-of-the-box synthesis uses the transparent zero-key `local_extractive` grounded synthesizer.
- **Production Hardening Still Required Before Public Deployment**:
  - Replace dev `SECRET_KEY`, `POSTGRES_PASSWORD`, and local `CORS_ORIGINS` with production secrets and TLS 1.3 reverse proxy termination.
  - Switch `INGESTION_EXECUTION_MODE=dramatiq` and run the `worker` service for horizontally scaled async ingestion.
  - Configure SMTP delivery for password reset tokens (`dev_reset_token` is only returned when `APP_ENV=development`).
  - Add `tesseract` only if needed outside Docker (`RapidOCR` ONNX Runtime handles local OCR on Windows CPU; `Dockerfile.backend` already installs `tesseract-ocr`).
  - Note: First-query cold latency on CPU with Cross-Encoder reranking is ~0.9–1.2s; GPU inference or ONNX quantization of the reranker would cut latency significantly.
