# Third-Party Notices & License Compatibility Audit

_Audit Date: 2026-12-30 | Project License: **Apache License, Version 2.0 (`Apache-2.0`)** — Copyright 2026 Sreyas_

This project's **original source code** is licensed under the [Apache License 2.0](../LICENSE). Third-party dependencies, pre-trained models, container images, fonts, and external services remain governed by their own respective licenses. Nothing in this file constitutes legal advice.

---

## 1. Compatibility & Copyleft Review Summary

Automated scan across **107 installed Python packages** and **189 npm lockfile packages**:

| Component | Version | License | Compatibility With `Apache-2.0` | Action / Notes |
| --- | --- | --- | --- | --- |
| **`PyMuPDF`** | `1.28.2` | **Dual: GNU AGPL-3.0 or Artifex Commercial** | **Flagged (Strong Copyleft / Commercial)** | Used dynamically as PDF parser (`backend/app/parsers/implementations.py`). Not redistributed inside this repo; commercial SaaS or binary distributors must comply with AGPL-3.0 or acquire an Artifex license (or swap parser to e.g. `pypdf`/`pdfplumber`). |
| `psycopg` / `psycopg-binary` | `3.3.11` | `LGPL-3.0-only` | Compatible when dynamically imported unmodified | Standard database driver; preserve upstream attribution. |
| `dramatiq` | `1.18.0` | `LGPL-3.0-or-later` | Compatible when dynamically imported unmodified | Optional async task queue worker. |
| `redis:7-alpine` (Docker) | `7-alpine` | RSALv2 / SSPLv1 (verify image tag) | Flagged for strict OSI-only policies | External container service; Valkey or BSD-3 Redis 7.2 are drop-in alternatives if needed. |
| `ekip-rag-backend` | `1.0.0` | `Apache-2.0` (updated in `pyproject.toml`) | First-party | Previously reported `UNKNOWN` before metadata update. |
| **All 189 npm packages** | See `frontend/package-lock.json` | MIT (172), ISC (11), Apache-2.0 (4), CC-BY-4.0 (1), BSD-3-Clause (1) | Compatible | **0 GPL/AGPL/LGPL/SSPL/UNKNOWN packages found.** |

---

## 2. Backend Python Dependencies (Core Manifest)

| Package | Installed Version | License | Required | External Data? |
| --- | --- | --- | --- | --- |
| `fastapi` | `0.170.4` | MIT | Yes | No |
| `uvicorn` | `0.58.0` | BSD-3-Clause | Yes | No |
| `pydantic` | `2.14.4` | MIT | Yes | No |
| `pydantic-settings` | `2.16.4` | MIT | Yes | No |
| `sqlalchemy` | `2.1.10` | MIT | Yes | No |
| `alembic` | `1.20.1` | MIT | Yes | No |
| `psycopg` / `psycopg-binary` | `3.3.11` | LGPL-3.0-only | Yes | No |
| `pgvector` | `0.5.1` | MIT | Yes | No |
| `qdrant-client` | `1.21.0` | Apache-2.0 | Yes | No (local Docker) |
| `redis` | `5.3.1` | MIT | Yes | No (local Docker) |
| `dramatiq` | `1.18.0` | LGPL-3.0-or-later | Optional | No |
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

---

## 3. Frontend JavaScript / TypeScript Dependencies

| Package | Version Range | License | Required |
| --- | --- | --- | --- |
| `react` / `react-dom` | `^18.3.1` | MIT | Yes |
| `react-router-dom` | `^6.28.1` | MIT | Yes |
| `lucide-react` | `^0.469.0` | ISC | Yes |
| `tailwindcss` | `^3.4.17` | MIT | Dev/Build |
| `vite` | `^6.0.6` | MIT | Dev/Build |
| `typescript` | `^5.7.2` | Apache-2.0 | Dev/Build |
| `postcss` / `autoprefixer` | `^8.4.49` / `^10.4.20` | MIT | Dev/Build |

---

## 4. Pre-Trained Models, Fonts, Datasets & Generated Assets

| Asset | Source / Hosting | License / Status | Committed to Repo? |
| --- | --- | --- | --- |
| `sentence-transformers/all-MiniLM-L6-v2` | Hugging Face Hub | Apache-2.0 (verify model card before redistributing weights) | No (downloaded at runtime) |
| `cross-encoder/ms-marco-MiniLM-L-6-v2` | Hugging Face Hub | Apache-2.0 (verify model card before redistributing weights) | No (downloaded at runtime) |
| `IBM Plex Sans` & `IBM Plex Mono` | Google Fonts CDN | SIL Open Font License 1.1 | No (loaded via stylesheet) |
| `lucide-react` icons | npm (`lucide-react`) | ISC | Via npm lockfile |
| `evaluation/datasets/enterprise_golden_v1.json` | Original synthetic corpus authored for this project | Apache-2.0 (Copyright 2026 Sreyas) | Yes |
| `assets/screenshots/system-health.png` | Captured from local running instance | Apache-2.0 (Copyright 2026 Sreyas) | Yes |

## 5. Container Images (`docker-compose.yml`)

- `pgvector/pgvector:pg16` — PostgreSQL License (MIT/BSD-like)
- `qdrant/qdrant:v1.12.6` — Apache-2.0
- `redis:7-alpine` — Dual RSALv2 / SSPLv1 (review tag for strict OSI compliance)
- `python:3.12-slim` — Python Software Foundation License
- `node:22-alpine` — MIT (Node.js)
- `nginx:1.27-alpine` — 2-clause BSD License

## 6. External Cloud API Providers (Optional, Unconfigured)

Adapters exist for **OpenAI**, **Anthropic**, **Google Gemini**, and **Ollama**. None are enabled or required by default, and no external API keys are committed to this repository. Use of those services is governed by their respective commercial terms and privacy policies.
