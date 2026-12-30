# Known Limitations & Operational Constraints

This document transparently lists current limitations verified during development and testing.

1. **Zero-Key Default Answer Synthesizer (`local_extractive`)**
   - No cloud LLM API keys (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OLLAMA_HOST`) were configured during verification.
   - Out-of-the-box synthesis uses `LocalExtractiveGroundedProvider`, which ranks and formats cited passages from retrieved evidence rather than performing free-form generative reasoning.
   - External cloud LLM adapters are implemented and report `configured: false` honestly until credentials are supplied.

2. **CPU Reranking Latency**
   - On CPU hardware (8 logical cores), `cross-encoder/ms-marco-MiniLM-L-6-v2` reranking raises average query latency from ~160–235 ms (no rerank) to ~945–1,234 ms.
   - GPU acceleration or ONNX quantization is recommended for high-concurrency production latency targets.

3. **OCR Binary Availability on Windows**
   - `tesseract` is not installed on the local Windows PATH, so Windows local runs use `rapidocr-onnxruntime` (ONNX Runtime CPU).
   - `Dockerfile.backend` installs `tesseract-ocr` for Linux container fallback.

4. **Legacy `.doc` Format Extraction**
   - Binary OLE `.doc` parsing extracts readable ASCII/UTF-16 text runs via `olefile` with RTF/text fallback; complex formatting, embedded images, and tables inside legacy Word 97–2003 `.doc` files are not reconstructed with full fidelity.

5. **Small Golden Benchmark Corpus**
   - Current benchmark numbers are measured on a 10-document, 24-case enterprise golden dataset (`evaluation/datasets/enterprise_golden_v1.json`). Larger, domain-specific corpora should be added before making production accuracy claims.

6. **Password Reset Email Delivery**
   - SMTP delivery is not integrated. In `APP_ENV=development`, `/api/v1/auth/password-reset/request` returns `dev_reset_token` directly in JSON for testing; production requires an external email service.

7. **Licensing Notice (`PyMuPDF`)**
   - `PyMuPDF` (`1.28.2`) is dual-licensed under **GNU AGPL-3.0** or an **Artifex Commercial License**. Organizations embedding or distributing this platform commercially must evaluate compliance or swap the PDF parser.

8. **No Automated Frontend E2E Suite in CI**
   - Backend `unit`, `integration`, `e2e`, and `security` suites run via `pytest`. The frontend is verified by `tsc -b && vite build` and manual/agentic live browser checks rather than a Playwright CI suite.
