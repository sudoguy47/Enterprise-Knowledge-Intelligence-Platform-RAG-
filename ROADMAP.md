# Roadmap

## Completed
- [x] Layered modular-monolith FastAPI backend with 16 versioned REST API groups
- [x] Multi-tenant PostgreSQL 16 + `pgvector` schema (34 tables) & Alembic migration
- [x] Dual vector stores (`Qdrant` + `pgvector` HNSW) with `dual` write mode
- [x] 11-format upload validator, parsers, local `RapidOCR`, and 6 chunking strategies
- [x] 20-stage idempotent ingestion pipeline + Dramatiq worker module
- [x] Hybrid retrieval (`Dense` + `BM25` + `RRF`/`Weighted`) + Cross-Encoder reranking
- [x] Grounded RAG generation (`local_extractive`), conflict detection, citation verification, SSE streaming
- [x] Toggleable `CRAG`, `Self-RAG`, `Graph RAG`, and `Agentic RAG` orchestration modes
- [x] MCP JSON-RPC 2.0 server (`POST /mcp`) with 11 RBAC-guarded tools
- [x] Golden evaluation corpus (10 docs, 24 cases) and reproducible 11-way benchmark report
- [x] Dark-first 20-route React 18 + TypeScript + Vite workbench
- [x] Automated `unit`, `integration`, `e2e`, and `security` test suites (13/13 passing)
- [x] Architecture diagrams, documentation suite, GitHub templates, and CI workflows

## In Progress / Pending Owner Approval
- [ ] Select and add an explicit root `LICENSE` file (noting `PyMuPDF` AGPL-3.0/commercial dual license)
- [ ] Live validation of cloud LLM providers (`openai`, `anthropic`, `gemini`, `ollama`) once API keys are configured

## Planned
- [ ] SMTP/transactional email integration for production password-reset delivery
- [ ] Dedicated async worker pool load testing (`INGESTION_EXECUTION_MODE=dramatiq`)
- [ ] GPU or ONNX INT8 quantization for Cross-Encoder reranking to cut p95 latency below 250 ms
- [ ] Full Playwright E2E frontend test suite in CI
- [ ] Multi-region backup verification and automated restore drills

## Under Research
- [ ] Learned sparse retrieval (SPLADE) alongside `BM25Okapi`
- [ ] LLM-assisted knowledge graph entity resolution when external LLM credentials are available
- [ ] Semantic response caching gated by `acl_hash` and corpus version
