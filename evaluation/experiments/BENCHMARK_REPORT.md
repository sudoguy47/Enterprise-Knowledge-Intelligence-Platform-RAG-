# Enterprise RAG Live Benchmark Report

- **Generated**: `2026-12-30T05:49:59.701096+00:00`
- **Dataset**: `Enterprise Knowledge Intelligence Golden v1` (10 documents, 24 golden cases including conflicts & unanswerable items)
- **Embedding Model**: `sentence-transformers/all-MiniLM-L6-v2 (384d CPU)`
- **Reranker Model**: `cross-encoder/ms-marco-MiniLM-L-6-v2 (CPU)`
- **Generator**: `local_extractive (zero-key grounded synthesizer)`

## 1. Retrieval, Reranking & Orchestration Comparison

| Experiment | P@3 | R@5 | HitRate@5 | MRR | NDCG@5 | Faithfulness | CitAcc | Hallucination | Avg Latency (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1_Dense_Qdrant_NoRerank | 0.379 | 1.000 | 1.000 | 1.000 | 0.996 | 0.719 | 1.000 | 0.281 | 585.1 |
| 2_Dense_PgVector_NoRerank | 0.379 | 1.000 | 1.000 | 1.000 | 0.996 | 0.719 | 1.000 | 0.281 | 169.7 |
| 3_Sparse_BM25_NoRerank | 0.379 | 1.000 | 1.000 | 0.977 | 0.983 | 0.704 | 1.000 | 0.296 | 159.4 |
| 4_Hybrid_RRF_NoRerank | 0.379 | 1.000 | 1.000 | 1.000 | 1.000 | 0.593 | 0.750 | 0.407 | 201.7 |
| 5_Hybrid_Weighted_NoRerank | 0.379 | 1.000 | 1.000 | 1.000 | 0.996 | 0.684 | 1.000 | 0.316 | 235.5 |
| 6_Hybrid_RRF_CrossEncoder | 0.379 | 1.000 | 1.000 | 1.000 | 1.000 | 0.749 | 0.958 | 0.252 | 1233.8 |
| 7_GraphRAG_Hybrid_CrossEncoder | 0.379 | 1.000 | 1.000 | 1.000 | 1.000 | 0.749 | 0.958 | 0.252 | 1062.1 |
| 8_CRAG_Hybrid_CrossEncoder | 0.379 | 1.000 | 1.000 | 1.000 | 1.000 | 0.752 | 0.958 | 0.248 | 945.7 |

## 2. Chunking Strategy Comparison (Hybrid RRF + CrossEncoder)

| Strategy | P@3 | R@5 | HitRate@5 | MRR | NDCG@5 | Faithfulness | CitAcc | Avg Latency (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed_size | 0.379 | 1.000 | 1.000 | 1.000 | 1.000 | 0.799 | 1.000 | 848.9 |
| structure_aware | 0.379 | 1.000 | 1.000 | 1.000 | 1.000 | 0.749 | 0.958 | 1055.6 |
| parent_child | 0.379 | 1.000 | 1.000 | 1.000 | 1.000 | 0.717 | 0.917 | 1063.3 |

## Notes on Methodology
- All metrics were computed live against PostgreSQL 16 + pgvector, Qdrant v1.12.6, BM25Okapi, local SentenceTransformers, and local CrossEncoder on Windows CPU.
- No cloud LLM API keys were configured during this run; generation metrics reflect the transparent zero-key `local_extractive` grounded synthesizer.
