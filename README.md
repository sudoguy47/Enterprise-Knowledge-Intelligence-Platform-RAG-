# Enterprise Knowledge Intelligence Platform (RAG)

A full-stack, multi-tenant **Enterprise Knowledge Intelligence Platform** engineered for evidence-backed document intelligence, hybrid retrieval (`Dense` + `BM25` + `Cross-Encoder` reranking), verifiable citations, Knowledge Graph traversal, and Model Context Protocol (MCP) integration — running **100% locally** out of the box with zero external API keys required.

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.170-009688?logo=fastapi&logoColor=white)
![React 18](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)
![PostgreSQL pgvector](https://img.shields.io/badge/PostgreSQL_16-pgvector-4169E1?logo=postgresql&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-v1.12.6-DC244C)
![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)
![Status](https://img.shields.io/badge/Status-v1.0.0_Verified-10B981)

[Documentation](docs/README.md) · [Architecture & Diagrams](docs/architecture/README.md) · [API Reference](docs/api/api_reference.md) · [Benchmark Report](evaluation/experiments/BENCHMARK_REPORT.md) · [Project Audit](docs/PROJECT_AUDIT.md) · [Security Model](docs/security/security_model.md)

---

## Problem Statement

Organizations store critical knowledge across fragmented PDFs, Word specs, spreadsheets, slide decks, runbooks, and compliance policies. Standard keyword search misses semantic intent, while naive LLM chatbots suffer from:

- Unverified or hallucinated answers lacking traceable citations.
- Silent failure to detect conflicting policy versions across documents.
- Broken security boundaries where unauthorized documents leak into LLM prompts.
- Tight lock-in to a single vector database or paid cloud API.

This platform addresses those challenges with **pre-retrieval ACL enforcement**, **dual vector indexing (`Qdrant` + `pgvector`)**, **hybrid retrieval with neural reranking**, **explicit cross-document conflict detection**, **citation verification**, and **measurable retrieval/generation evaluation**.

---

## Key Features

### 1. Document Intelligence
- Upload validator enforcing 11-format allowlist, magic bytes, executable rejection (`MZ`/`ELF`/Mach-O), ZIP expansion-ratio bomb guard, `defusedxml` XXE guard, path-traversal protection, and SHA-256 duplicate detection (`reject` / `skip` / `new_version`).
- 20-stage idempotent ingestion pipeline with per-stage millisecond timing and retry recovery.
- Local OCR via `rapidocr-onnxruntime` for scanned PDF pages (`pytesseract` installed as Docker fallback).
- 6 chunking strategies (`fixed_size`, `recursive_character`, `sentence`, `semantic`, `structure_aware`, `parent_child`) with atomic table/code/list protection and a pre-index chunk preview API.

### 2. Knowledge Management & Multi-Tenancy
- Organizations, workspaces, teams, 5-role RBAC (`super_admin`, `org_admin`, `workspace_admin`, `editor`, `viewer`), and document-level ACLs (`workspace`, `restricted`, `owner_only`).
- Document collections, tags, version history, replacement, re-indexing, and cascading deletion across PostgreSQL, Qdrant, `pgvector`, Knowledge Graph, and Redis caches.

### 3. Hybrid Retrieval & Neural Reranking
- Dual live vector stores (`Qdrant` + `PostgreSQL pgvector` HNSW cosine) via a shared `VectorStore` abstraction.
- Acronym/code-preserving `BM25Okapi` sparse search (keeps `ERR-4012`, `ISO-27001`, `v2.4.1`, `OAuth2` intact) with exact-phrase boosts.
- Query understanding (normalization, classification, synonym expansion, multi-query, conversational coreference rewrite, optional HyDE).
- RRF and weighted score fusion + Jaccard deduplication + live CPU Cross-Encoder reranking (`cross-encoder/ms-marco-MiniLM-L-6-v2`).

### 4. Grounded RAG, Advanced Modes & Citations
- Token-aware `tiktoken` context assembly with parent-child expansion and cross-document numeric/polarity conflict detection.
- Answers structured into four epistemic tiers: **Directly Supported Facts**, **Inferred Conclusions**, **Conflicting Evidence**, and **Insufficient Information** (explicit abstention).
- Post-generation `[S#]` citation verifier flagging unverified or fabricated markers.
- Toggleable `CRAG`, `Self-RAG`, `Graph RAG` (ACL-filtered multi-hop BFS), and `Agentic RAG` orchestration modes, plus hierarchical summarization and cross-document comparison.
- SSE streaming (`retrieval_trace`, `token`, `citations`, `done`) and isolated conversation memory with feedback.

### 5. Security, MCP & Developer Tools
- **Pre-retrieval ACL enforcement**: `AccessScope` is computed *before* vector, BM25, Knowledge Graph, or cache lookups.
- Argon2id password hashing, JWT access tokens, rotating refresh tokens with reuse detection, Redis rate limiting, prompt-injection scanning/XML delimiters, SSRF guard, security headers, and immutable `audit_logs`.
- Authenticated **MCP JSON-RPC 2.0 server** (`POST /mcp`) exposing 9 read-only and 2 permission-gated mutating tools (`delete_document` requires `confirm=true`).
- Dark-first **20-route React workbench** including AI Chat with clickable citation inspector, RAG Playground, Evaluation Dashboard, Knowledge Graph Explorer, and System Health monitor.

### 6. Evaluation & Observability
- Golden enterprise corpus (10 interconnected documents, 24 cases including conflicts and unanswerable queries).
- Independent retrieval (`Precision@K`, `Recall@K`, `HitRate@K`, `MRR`, `NDCG@K`) and generation metrics (`Faithfulness`, `Answer Relevancy`, `Context Precision/Recall`, `Citation Accuracy/Coverage`, `Hallucination Rate`).
- `structlog` JSON logging with secret redaction, correlation/trace IDs, `/health/live`, `/health/ready`, and Prometheus metrics (`/api/v1/admin/metrics`).

---

## System Architecture

```mermaid
flowchart TB
    User["User / Browser"] --> FE["React 18 + Vite Workbench (20 Routes)"]
    MCPClient["External MCP Client"] --> MCP["MCP JSON-RPC 2.0 (POST /mcp)"]
    FE -->|/api/v1/* + SSE| API["FastAPI Modular Monolith"]
    MCP --> API
    API --> ACL["Pre-Retrieval AccessScope (RBAC + ACL)"]
    ACL --> Ret["Hybrid Retrieval (Qdrant / pgvector + BM25 + KG)"]
    Ret --> RR["Cross-Encoder Reranker (ms-marco-MiniLM-L-6-v2)"]
    RR --> RAG["RAG Orchestrator (Conflict Check + Citation Verifier)"]
    RAG --> LLM["LLM Provider (local_extractive | OpenAI | Anthropic | Gemini | Ollama)"]
    API --> PG[("PostgreSQL 16 + pgvector")]
    API --> QD[("Qdrant v1.12.6")]
    API --> RD[("Redis 7")]
```

Full editable Mermaid diagrams are maintained under [docs/architecture/README.md](docs/architecture/README.md):
[System Architecture](docs/diagrams/system-architecture.mmd) · [Ingestion Pipeline](docs/diagrams/ingestion-pipeline.mmd) · [Retrieval Pipeline](docs/diagrams/retrieval-pipeline.mmd) · [RAG Workflow](docs/diagrams/rag-workflow.mmd) · [Auth Flow](docs/diagrams/authentication-flow.mmd) · [Database ERD](docs/diagrams/database-erd.mmd) · [Deployment](docs/diagrams/deployment-architecture.mmd) · [Security Boundaries](docs/diagrams/security-boundaries.mmd) · [MCP Integration](docs/diagrams/mcp-integration.mmd) · [Evaluation Pipeline](docs/diagrams/evaluation-pipeline.mmd)

---

## Technology Stack

| Category | Technology | Version | Purpose |
| --- | --- | --- | --- |
| Backend | FastAPI, Uvicorn, Pydantic v2 | `0.170.4`, `0.58.0`, `2.14.4` | Versioned REST API, SSE streaming, MCP server |
| Frontend | React, TypeScript, Vite, Tailwind CSS | `18.3`, `5.7`, `6.0`, `3.4` | Dark-first 20-route enterprise workbench |
| Database | PostgreSQL 16 + SQLAlchemy + Alembic | `pg16`, `2.1.10`, `1.20.1` | Normalized relational store (34 tables) |
| Vector Stores | Qdrant + `pgvector` | `v1.12.6`, `1.0.0` (ext) | Dual vector indexing with HNSW cosine |
| Cache / Queue | Redis 7 + Dramatiq | `7-alpine`, `1.18.0` | Embedding/retrieval cache, rate limiting, async jobs |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` | `3.4.1` (384d CPU) | Local dense vector generation |
| Reranking | `cross-encoder/ms-marco-MiniLM-L-6-v2` | CPU | Pairwise passage relevance reranking |
| Sparse Search | `rank-bm25` (`BM25Okapi`) | `0.2.2` | Technical/acronym-preserving keyword search |
| LLM Layer | `local_extractive` (+ OpenAI/Anthropic/Gemini/Ollama adapters) | Built-in | Zero-key grounded synthesizer; cloud keys optional |
| OCR | `rapidocr-onnxruntime` (+ `pytesseract` in Docker) | `1.4.4`, `0.3.13` | Scanned PDF text extraction |
| Security | `argon2-cffi`, `PyJWT`, `defusedxml` | `23.1.0`, `2.15.1`, `0.7.1` | Password hashing, tokens, XXE protection |
| Testing | `pytest`, `pytest-asyncio`, `httpx` | `8.4.2`, `0.26.0`, `0.29.0` | Unit, integration, E2E, and security suites |

See [docs/THIRD_PARTY_NOTICES.md](docs/THIRD_PARTY_NOTICES.md) for the complete dependency and license inventory (including the `PyMuPDF` AGPL-3.0/commercial dual-license notice).

---

## Supported File Formats

| Format | Parser | Tables / Layout | OCR | Notes |
| --- | --- | --- | --- | --- |
| `.pdf` | `PyMuPDF` (`1.28.2`) | Markdown tables + heading hierarchy | Auto (`RapidOCR`) | Triggers OCR when page text < 40 chars |
| `.docx` | `python-docx` (`1.2.0`) | Paragraphs + tables in reading order | No | ZIP bomb & OOXML signature verified |
| `.doc` | `olefile` (`0.47`) | Best-effort text stream / RTF fallback | No | Complex legacy formatting not preserved |
| `.txt` | `charset-normalizer` | Form-feed page splitting | No | Auto-detects text encoding |
| `.md` | Custom Markdown AST | Headings, tables, code fences, lists | No | Atomic block protection during chunking |
| `.html` | `BeautifulSoup4` | Headings, tables, `<pre>`, lists | No | Strips `<script>`, `<style>`, `<svg>` |
| `.csv` | Stdlib `csv` | Batched Markdown table blocks | No | Preserves column header metadata |
| `.xlsx` | `openpyxl` (`3.1.5`) | Per-sheet Markdown tables | No | Read-only data evaluation mode |
| `.pptx` | `python-pptx` (`1.0.2`) | Slide titles, tables, speaker notes | No | Records picture shape metadata |
| `.json` | Stdlib `json` | JSONPath hierarchy blocks | No | Rejects malformed JSON with `422` |
| `.xml` | `defusedxml` (`0.7.1`) | Element path + attribute blocks | No | Blocks XXE and entity expansion attacks |

---

## RAG Techniques Status

| Technique | Purpose | Status |
| --- | --- | --- |
| Dense Retrieval (`Qdrant` / `pgvector`) | Semantic matching | **Tested** |
| Sparse Retrieval (`BM25Okapi`) | Exact & technical code matching | **Tested** |
| Hybrid Fusion (`RRF` & Weighted) | Rank/score combination | **Tested** |
| Cross-Encoder Reranking | Neural passage reranking | **Tested** |
| Query Rewriting & Expansion | Synonyms, multi-query, coreference | **Tested** |
| HyDE | Hypothetical passage expansion | **Implemented** (deterministic template) |
| Parent-Child Retrieval | Coarse parent context for fine hits | **Tested** |
| Corrective RAG (`CRAG`) | Confidence-gated fallback retrieval | **Tested** |
| Self-RAG | Per-claim support pruning | **Tested** |
| Agentic RAG | Sub-query decomposition & synthesis | **Tested** |
| Graph RAG | ACL-filtered multi-hop entity BFS | **Tested** |

---

## Quick Start (Local Development)

### Prerequisites
- Python `3.12+` (`uv` recommended)
- Node.js `20+` and `npm`
- Docker Engine / Desktop with Compose v2+

### 1. Clone & Configure Environment
```powershell
git clone https://github.com/sudoguy47/Enterprise-Knowledge-Intelligence-Platform-RAG-.git
cd Enterprise-Knowledge-Intelligence-Platform-RAG-
Copy-Item .env.example .env
```

### 2. Start PostgreSQL (`pgvector`), Redis & Qdrant
```powershell
docker compose up -d postgres redis qdrant
```

### 3. Backend Setup, Migration & Seed
```powershell
uv venv backend\.venv --python 3.12
uv pip install --python backend\.venv\Scripts\python.exe torch --index-url https://download.pytorch.org/whl/cpu
uv pip install --python backend\.venv\Scripts\python.exe -e "backend[dev]"

cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe ..\infra\scripts\seed_demo_enterprise.py
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8080
```

### 4. Frontend Setup
```powershell
cd frontend
npm install
npm run dev -- --host 0.0.0.0 --port 5173
```

Open **http://localhost:5173** (API docs: **http://localhost:8080/docs**).

Demo accounts (seeded by `seed_demo_enterprise.py`):
- **Admin:** `admin@acme-enterprise.io` / `AdminPassword!2026`
- **Editor:** `editor@acme-enterprise.io` / `EditorPassword!2026`
- **Viewer:** `viewer@acme-enterprise.io` / `ViewerPassword!2026`

### 5. Run Tests & Benchmarks
```powershell
.\backend\.venv\Scripts\pytest.exe backend/tests -v
.\backend\.venv\Scripts\python.exe evaluation/benchmarks/run_benchmarks.py
```

---

## Key Environment Variables

| Variable | Purpose | Required | Default / Placeholder |
| --- | --- | --- | --- |
| `SECRET_KEY` | JWT signing key (rotate in prod!) | Yes | `change-me-to-a-64-char-random-secret` |
| `DATABASE_URL` | PostgreSQL + `psycopg` DSN | Yes | `postgresql+psycopg://ekip:<password>@localhost:5432/ekip_rag` |
| `REDIS_URL` | Cache, rate limiter, Dramatiq broker | Yes | `redis://localhost:6379/0` |
| `QDRANT_URL` | Qdrant HTTP endpoint | Yes | `http://localhost:6333` |
| `VECTOR_STORE_MODE` | `qdrant` \| `pgvector` \| `dual` | No | `dual` |
| `VECTOR_STORE_READ_BACKEND` | Default read engine | No | `qdrant` |
| `EMBEDDING_MODEL` | SentenceTransformers model ID | No | `sentence-transformers/all-MiniLM-L6-v2` |
| `RERANKER_MODEL` | CrossEncoder model ID | No | `cross-encoder/ms-marco-MiniLM-L-6-v2` |
| `LLM_PROVIDER` | `local_extractive` \| `openai` \| `anthropic` \| `gemini` \| `ollama` | No | `local_extractive` |
| `OPENAI_API_KEY` | Optional OpenAI API key | No | _(blank)_ |
| `ANTHROPIC_API_KEY` | Optional Anthropic API key | No | _(blank)_ |
| `GEMINI_API_KEY` | Optional Google Gemini API key | No | _(blank)_ |
| `OLLAMA_HOST` | Optional Ollama server URL | No | _(blank)_ |
| `INGESTION_EXECUTION_MODE` | `inline` \| `dramatiq` | No | `inline` |

---

## Measured Evaluation Results

Run live on 2026-12-30 against PostgreSQL 16 + `pgvector`, Qdrant `v1.12.6`, `BM25Okapi`, CPU `all-MiniLM-L6-v2`, CPU `ms-marco-MiniLM-L-6-v2`, and `local_extractive` (10 documents, 24 golden cases including conflicts & unanswerable items). Full output: [evaluation/experiments/BENCHMARK_REPORT.md](evaluation/experiments/BENCHMARK_REPORT.md).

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

_Note: `P@3` is capped near `0.379` because most golden cases target 1 relevant document out of top 3 slots. Automated tests: `13 passed, 0 failed` (`23.02s`)._

---

## Screenshots

Verified live capture from the running application (`http://localhost:5173`):

### System Health & Readiness (`/admin/monitoring`)
![System Health and Readiness](assets/screenshots/system-health.png)

_(Additional screenshots for Dashboard, AI Chat, RAG Playground, Knowledge Graph, and Evaluations can be captured into `assets/screenshots/` and linked here.)_

---

## Known Limitations

- Default zero-key generation uses `local_extractive` rather than a generative cloud LLM.
- CPU Cross-Encoder reranking averages ~0.9–1.2s per query (GPU or ONNX quantization recommended in production).
- Legacy `.doc` extraction retrieves readable text streams without full layout/table fidelity.
- SMTP password-reset delivery is not yet wired (`dev_reset_token` is returned only when `APP_ENV=development`).
- See [docs/limitations.md](docs/limitations.md) for the complete list.

---

## License

This project is licensed under the **Apache License, Version 2.0** (`SPDX-License-Identifier: Apache-2.0`).

**Copyright 2026 Sreyas**

You may use, modify, and distribute this project's original source code subject to the terms and conditions of the license. See the [LICENSE](LICENSE) file for the complete official license text and [NOTICE](NOTICE) for attribution notices.

Third-party dependencies, pre-trained models, container images, fonts, and external APIs are subject to separate licensing terms — notably **`PyMuPDF` (`1.28.2`)**, which is dual-licensed under **GNU AGPL-3.0 / Artifex Commercial License**. See [docs/THIRD_PARTY_NOTICES.md](docs/THIRD_PARTY_NOTICES.md) for the complete compatibility audit.

- **Security:** See [SECURITY.md](SECURITY.md) and [docs/security/security_model.md](docs/security/security_model.md).
- **Contributing:** See [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
- **Maintainer:** Sreyas ([@sudoguy47](https://github.com/sudoguy47))
