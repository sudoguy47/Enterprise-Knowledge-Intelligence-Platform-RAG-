# Troubleshooting

## Port `8000` Already in Use on Windows
If another Docker container or service binds port `8000`, run the backend on `8080`:
```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8080
```
`frontend/vite.config.ts` defaults its proxy target to `http://127.0.0.1:8080` (override with `$env:VITE_API_TARGET="http://127.0.0.1:8000"`).

## Demo Login Fails With HTTP 422 (`special-use or reserved name`)
Pydantic `EmailStr` rejects `.local` domains. Use the `@acme-enterprise.io` accounts:
- `admin@acme-enterprise.io` / `AdminPassword!2026`
- `editor@acme-enterprise.io` / `EditorPassword!2026`
- `viewer@acme-enterprise.io` / `ViewerPassword!2026`

## Hugging Face Model Download Warnings on Windows
`huggingface_hub` prints symlink fallback warnings on Windows without Developer Mode. Models still cache and run normally.

## `pgvector` or `Qdrant` Connection Errors
Ensure Docker containers are running and healthy:
```powershell
docker compose up -d postgres redis qdrant
docker compose ps
```
Then check `http://localhost:8080/health/ready`.

## PyTorch / Tokenizers Thread Contention on Windows
The backend sets `TOKENIZERS_PARALLELISM=false`, `OMP_NUM_THREADS=2`, `MKL_NUM_THREADS=2`, `OPENBLAS_NUM_THREADS=2`, and `torch.set_num_threads(2)` automatically inside `app/core/config.py`, `app/embeddings/providers.py`, and `app/reranking/reranker.py`.
