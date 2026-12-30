# ADR-002: Dual Vector Store Abstraction (Qdrant + pgvector)

## Status
Accepted

## Context
Enterprise deployments differ on whether they prefer a dedicated vector engine (`Qdrant`) or consolidated relational-plus-vector infrastructure (`PostgreSQL + pgvector`). Tight coupling to either engine risks vendor lock-in and prevents direct retrieval benchmarking.

## Decision
Define a strict `VectorStore` ABC in `backend/app/vectorstores/base.py` supporting `upsert`, `delete_by_document`, `delete_by_version`, `search`, `count`, and `health_check`, with two full live implementations:
1. `QdrantVectorStore` (`qdrant/qdrant:v1.12.6`) with payload indexes on tenant/workspace/document/collection IDs.
2. `PgVectorStore` (`pgvector/pgvector:pg16`) using a `vector(384)` column with HNSW cosine indexing on `document_chunks`.

Support `VECTOR_STORE_MODE=qdrant|pgvector|dual`. In `dual` mode, ingestion writes consistently to both engines, and queries/benchmarks can dynamically select either read backend to measure latency and recall side by side.

## Consequences
- Zero lock-in to a single vector database.
- Side-by-side live comparison in the RAG Playground and Evaluation Dashboard.
- Slight additional write work during ingestion when `dual` mode is active.
