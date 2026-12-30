# Third-Party Notices & License Inventory

_Project license status: **Not yet selected by repository owner** (`LICENSE` file intentionally omitted until owner approves a license)._

## Important Compliance Notice

> **`PyMuPDF` (1.28.2)** is dual-licensed under **GNU Affero General Public License v3.0 (AGPL-3.0)** or a commercial license from Artifex Software. Review your distribution model before commercial deployment.

## Backend Python Dependencies (Verified via `importlib.metadata`)

| Package | Installed Version | License | Required | External Data? |
| --- | --- | --- | --- | --- |
| `fastapi` | `0.170.4` | MIT | Yes | No |
| `uvicorn` | `0.58.0` | BSD-3-Clause | Yes | No |
| `pydantic` | `2.14.4` | MIT | Yes | No |
| `pydantic-settings` | `2.16.4` | MIT | Yes | No |
| `sqlalchemy` | `2.1.10` | MIT | Yes | No |
| `alembic` | `1.20.1` | MIT | Yes | No |
| `psycopg` | `3.3.11` | LGPL-3.0-only | Yes | No |
| `pgvector` | `0.5.1` | MIT | Yes | No |
| `qdrant-client` | `1.21.0` | Apache-2.0 | Yes | No (local Docker) |
| `redis` | `5.3.1` | MIT | Yes | No (local Docker) |
| `dramatiq` | `1.18.0` | LGPL-3.0-only (upstream) | Optional (async) | No |
| `argon2-cffi` | `23.1.0` | MIT | Yes | No |
| `PyJWT` | `2.15.1` | MIT | Yes | No |
| `structlog` | `24.4.0` | MIT OR Apache-2.0 | Yes | No |
| `httpx` | `0.29.0` | BSD-3-Clause | Yes | Only when cloud LLM enabled |
| `PyMuPDF` | `1.28.2` | **AGPL-3.0 / Commercial** | Yes | No |
| `python-docx` | `1.2.0` | MIT | Yes | No |
| `olefile` | `0.47` | BSD | Yes | No |
| `openpyxl` | `3.1.5` | MIT | Yes | No |
| `python-pptx` | `1.0.2` | MIT | Yes | No |
| `beautifulsoup4` | `4.15.0` | MIT | Yes | No |
| `defusedxml` | `0.7.1` | PSFL | Yes | No |
| `charset-normalizer` | `3.5.3` | MIT | Yes | No |
| `Pillow` | `11.3.0` | MIT-CMU | Yes | No |
| `rapidocr-onnxruntime` | `1.4.4` | Apache-2.0 | Yes | No |
| `pytesseract` | `0.3.13` | Apache-2.0 | Optional | No |
| `rank-bm25` | `0.2.2` | Apache-2.0 | Yes | No |
| `sentence-transformers` | `3.4.1` | Apache-2.0 | Yes | Downloads HF models once |
| `torch` | `2.16.0+cpu` | Apache-2.0 / BSD-style | Yes | No |
| `transformers` | `4.57.6` | Apache-2.0 | Yes | No |
| `tiktoken` | `0.14.0` | MIT | Yes | No |
| `numpy` | `2.6.0` | BSD-3-Clause / MIT | Yes | No |
| `pytest` | `8.4.2` | MIT | Dev | No |
| `pytest-asyncio` | `0.26.0` | Apache-2.0 | Dev | No |
| `pytest-cov` | `6.3.0` | MIT | Dev | No |

## Pre-Trained Models (Downloaded & Cached Locally)

| Model | Purpose | Hosting | Typical Upstream License |
| --- | --- | --- | --- |
| `sentence-transformers/all-MiniLM-L6-v2` | 384-dim dense text embeddings | Hugging Face | Apache-2.0 (verify model card) |
| `cross-encoder/ms-marco-MiniLM-L-6-v2` | Passage relevance reranking | Hugging Face | Apache-2.0 (verify model card) |

## Frontend JavaScript Dependencies (`frontend/package.json`)

| Package | Version Range | License | Required |
| --- | --- | --- | --- |
| `react` / `react-dom` | `^18.3.1` | MIT | Yes |
| `react-router-dom` | `^6.28.1` | MIT | Yes |
| `lucide-react` | `^0.469.0` | ISC | Yes |
| `tailwindcss` | `^3.4.17` | MIT | Dev/Build |
| `vite` | `^6.0.6` | MIT | Dev/Build |
| `typescript` | `^5.7.2` | Apache-2.0 | Dev/Build |

## Container Images (`docker-compose.yml`)
- `pgvector/pgvector:pg16` (PostgreSQL License)
- `qdrant/qdrant:v1.12.6` (Apache-2.0)
- `redis:7-alpine` (RSALv2/SSPLv1/BSD — verify Redis 7 license tag)
- `python:3.12-slim`, `node:22-alpine`, `nginx:1.27-alpine`
