# Enterprise Knowledge Intelligence Platform — Architecture

## 1. Architectural Style

This platform is implemented as a **layered modular monolith** in Python 3.12 + FastAPI (`backend/app/`) with a dedicated background worker process (`Dramatiq` over `Redis`), paired with a React 18 + TypeScript + Vite + Tailwind CSS workbench (`frontend/`). All domain logic is isolated from storage, queue, vector database, embedding, reranking, and LLM provider adapters via clean abstract interfaces.

## 2. Logical Components (21 Required Subsystems)

1. **Frontend Application** (`frontend/src/`): Dark-first enterprise SaaS workbench with 20 operational pages covering knowledge management, AI chat, RAG playground, evaluations, monitoring, and administration.
2. **API Gateway** (`backend/app/main.py`, `backend/app/api/v1/`): Versioned REST API (`/api/v1/*`) + MCP JSON-RPC endpoint (`/mcp`) with CORS, correlation/trace IDs, security headers, rate limiting, and OpenAPI schema generation.
3. **Authentication & Authorization** (`backend/app/security/`): Argon2id password hashing, JWT access tokens, rotating refresh tokens with reuse detection, password reset tokens, Redis-backed brute-force protection, RBAC (`super_admin`, `org_admin`, `workspace_admin`, `editor`, `viewer`), and document-level ACLs.
4. **Document Management Service** (`backend/app/services/document_service.py`): Full lifecycle CRUD, versioning, replacement, collections, tags, ownership, ACL updates, and cascading cleanup across PostgreSQL, Qdrant, pgvector, BM25, KG, and Redis caches.
5. **Document Ingestion Pipeline** (`backend/app/ingestion/pipeline.py`): 20-stage identifiable, checkpointed, retryable, idempotent pipeline supporting async Dramatiq execution and inline deterministic mode.
6. **Parsing & Extraction Engine** (`backend/app/parsers/`): Pluggable `ParserRegistry` supporting PDF, DOCX, DOC, TXT, Markdown, HTML, CSV, XLSX, PPTX, JSON, and XML with magic-byte/XXE/zip-bomb validation, table extraction to Markdown, figure metadata extraction, and local OCR (`RapidOCR` ONNX Runtime + optional `pytesseract`).
7. **Document Processing & Chunking Engine** (`backend/app/chunking/`): Structure-protecting chunkers supporting `fixed_size`, `recursive_character`, `sentence`, `semantic`, `structure_aware`, and `parent_child` strategies with pre-indexing preview inspection.
8. **Embedding Service** (`backend/app/embeddings/`): Provider-independent interface (`sentence-transformers/all-MiniLM-L6-v2` 384-dim CPU local default, plus OpenAI-compatible and Ollama providers), batching, Redis+LRU caching, dimension validation, model-version tracking, compatibility guard, and controlled re-embedding migration.
9. **Vector Database Abstraction** (`backend/app/vectorstores/`): `VectorStore` ABC with dual live backends: **Qdrant** (`qdrant/qdrant:v1.12.6`) and **PostgreSQL + pgvector** (`vector(384)` with HNSW cosine index). Supports `qdrant`, `pgvector`, or `dual` write mode with selectable read backend.
10. **Keyword Search Engine** (`backend/app/retrieval/bm25_index.py`): Acronym/code-preserving tokenizer + `BM25Okapi` scoring with exact-phrase and technical-term boosts strictly scoped to authorized tenant documents.
11. **Hybrid Retrieval Engine** (`backend/app/retrieval/hybrid.py`): Query understanding (normalization, classification, expansion, multi-query, optional HyDE, conversational rewriting) + RRF and weighted score fusion + deduplication + metadata-aware ranking.
12. **Reranking Engine** (`backend/app/reranking/`): Live local neural Cross-Encoder (`cross-encoder/ms-marco-MiniLM-L-6-v2`) scoring `(query, chunk)` pairs with relevance thresholding and top-N selection.
13. **Context Assembly Engine** (`backend/app/rag/context_assembler.py`): `tiktoken`-based token budgeting, parent-child expansion, near-duplicate pruning, source metadata attribution, and cross-document conflict detection.
14. **RAG Orchestration Engine** (`backend/app/rag/orchestrator.py`): Grounded synthesis separating *Directly Supported Facts*, *Inferred Conclusions*, *Conflicting Evidence*, and *Insufficient Information*, SSE streaming, structured JSON output, and post-generation citation verification.
15. **LLM Provider Abstraction** (`backend/app/rag/providers/`): Production adapters for `openai` (OpenAI-compatible), `anthropic`, `gemini`, `ollama`, and a transparent zero-key `local_extractive` grounded synthesizer that never fabricates external LLM calls.
16. **Knowledge Graph Module** (`backend/app/graph/`): Entity/relationship extraction, canonical tenant alias resolution, PostgreSQL persistence (`kg_entities`, `kg_relationships`, `kg_entity_mentions`), and ACL-filtered multi-hop BFS subgraph retrieval.
17. **Agentic Workflow Engine** (`backend/app/agents/research_agent.py`): Configurable `CRAG`, `Self-RAG`, `Graph RAG`, and `Agentic RAG` multi-step decomposition/verification workflows plus hierarchical summarization and cross-document comparison.
18. **Evaluation Framework** (`backend/app/evaluation/`): Independent retrieval metrics (`Precision@K`, `Recall@K`, `HitRate@K`, `MRR`, `NDCG@K`) and generation metrics (`Faithfulness`, `Answer Relevancy`, `Context Precision`, `Context Recall`, `Citation Accuracy`, `Citation Coverage`, `Hallucination Rate`) with golden datasets and regression tracking.
19. **Observability & Monitoring** (`backend/app/observability/`): `structlog` JSON logging, correlation/trace IDs, per-stage latency histograms/counters, token tracking, cache hit ratios, and `/health/live` + `/health/ready` dependency probes.
20. **Background Job Processing** (`backend/app/workers/`): Dramatiq tasks backed by Redis for async ingestion, re-indexing, embedding migration, and evaluation runs.
21. **Audit & Security Layer** (`backend/app/security/`): Prompt-injection scanner/delimiters, SSRF/path-traversal/XXE/zip-bomb guards, pre-retrieval ACL filter builder, rate limiters, and immutable `audit_logs`.

## 3. Core Data Flows

### 3.1 Pre-Retrieval Security & Hybrid RAG Flow

```mermaid
flowchart LR
    U["User / MCP Client"] --> GW["FastAPI Gateway + Auth/RBAC"]
    GW --> ACL["Pre-Retrieval ACL Resolver\n(org_id, workspace_id, allowed_doc_ids)"]
    ACL --> QU["Query Understanding\n(Rewrite / Classify / Expand / Multi-Query)"]
    QU --> D["Dense Search\n(Qdrant or pgvector + Pre-Filter)"]
    QU --> S["Sparse Search\n(BM25 + Exact Phrase + ACL Mask)"]
    QU --> KG["Optional Graph RAG\n(ACL-Filtered Multi-Hop BFS)"]
    D --> F["Hybrid Fusion\n(RRF / Weighted + Dedup)"]
    S --> F
    KG --> F
    F --> RR["Cross-Encoder Reranker\n(ms-marco-MiniLM-L-6-v2)"]
    RR --> CRAG["Optional CRAG / Self-RAG\nConfidence & Retry Gate"]
    CRAG --> CA["Context Assembler\n(tiktoken Budget + Parent-Child + Conflict Check)"]
    CA --> LLM["LLM Provider\n(Untrusted Evidence Delimiters)"]
    LLM --> CV["Citation Verifier\n(Document / Chunk / Page / Quote Check)"]
    CV --> OUT["SSE Stream / Structured JSON\n+ Verifiable Citations"]
```

### 3.2 20-Stage Document Ingestion Flow

`1_upload_received` → `2_file_validated` → `3_file_type_detected` → `4_mime_verified` → `5_size_validated` → `6_hash_checked` → `7_metadata_extracted` → `8_text_extracted` → `9_layout_parsed` → `10_tables_extracted` → `11_ocr_processed` → `12_figures_extracted` → `13_content_normalized` → `14_document_classified` → `15_chunks_generated` → `16_embeddings_generated` → `17_vectors_indexed` → `18_keyword_indexed` → `19_metadata_persisted` → `20_completed`

(Knowledge graph entity/relationship extraction hooks into stage 19 metadata persistence when enabled.)

## 4. Database Entity Overview

```mermaid
erDiagram
    organizations ||--o{ workspaces : contains
    organizations ||--o{ memberships : grants
    users ||--o{ memberships : holds
    roles ||--o{ memberships : assigns
    roles ||--o{ role_permissions : maps
    permissions ||--o{ role_permissions : defines
    workspaces ||--o{ collections : organizes
    workspaces ||--o{ documents : stores
    documents ||--o{ document_versions : versions
    documents ||--o{ document_acls : restricts
    document_versions ||--o{ document_chunks : splits_into
    documents ||--o{ ingestion_jobs : tracks
    embeddings_metadata ||--o{ document_chunks : describes
    workspaces ||--o{ kg_entities : hosts
    kg_entities ||--o{ kg_relationships : links
    kg_entities ||--o{ kg_entity_mentions : references
    document_chunks ||--o{ kg_entity_mentions : anchors
    workspaces ||--o{ conversations : scopes
    conversations ||--o{ messages : contains
    messages ||--o{ citations : cites
    document_chunks ||--o{ citations : backs
    messages ||--o{ feedback : collects
    workspaces ||--o{ audit_logs : records
```

## 5. Security Trust Boundaries

1. **Unauthenticated boundary**: Only `/health/*`, `/api/v1/auth/login`, `/api/v1/auth/register`, `/api/v1/auth/refresh`, and password reset endpoints are reachable without a valid Bearer JWT.
2. **Tenant & ACL boundary**: Every repository query, vector search (`Qdrant` payload filter and `pgvector` SQL `WHERE`), BM25 index lookup, knowledge graph traversal, and retrieval cache key is explicitly scoped by `organization_id`, `workspace_id`, and `allowed_document_ids` **before** ranking or LLM invocation.
3. **Untrusted content boundary**: All retrieved document chunks are wrapped inside `<untrusted_evidence>` XML delimiters and scanned for prompt-injection patterns before entering prompt construction. Tool invocation is never delegated to raw retrieved text.
4. **External provider transparency**: When cloud LLM API keys are absent, providers report `configured: false` and the system explicitly uses `local_extractive` without ever spoofing an external model response.
