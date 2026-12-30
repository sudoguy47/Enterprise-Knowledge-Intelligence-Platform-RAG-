# Local Development Guide

## Prerequisites
- Python 3.12+ (with `uv` recommended)
- Node.js 20+ and npm
- Docker Desktop / Docker Engine with Compose v2+

## Services & Ports
| Service | Port | Notes |
| --- | --- | --- |
| Frontend (Vite) | `5173` | Proxies `/api`, `/mcp`, `/health` to backend |
| Backend (FastAPI) | `8000` | OpenAPI docs at `/docs` |
| PostgreSQL 16 + pgvector | `5432` | User `ekip`, DB `ekip_rag` |
| Qdrant | `6333` / `6334` | HTTP & gRPC vector store |
| Redis 7 | `6379` | Cache, rate limits, Dramatiq broker |

## Optional Cloud LLM Providers
Set any of the following in `.env` and switch `LLM_PROVIDER` accordingly:
- `OPENAI_API_KEY` (`LLM_PROVIDER=openai`)
- `ANTHROPIC_API_KEY` (`LLM_PROVIDER=anthropic`)
- `GEMINI_API_KEY` (`LLM_PROVIDER=gemini`)
- `OLLAMA_HOST` (`LLM_PROVIDER=ollama`)

Without external keys, the platform runs 100% locally with real CPU `all-MiniLM-L6-v2` embeddings, real CPU `ms-marco-MiniLM-L-6-v2` reranking, real `RapidOCR`, and the transparent `local_extractive` grounded synthesizer.
