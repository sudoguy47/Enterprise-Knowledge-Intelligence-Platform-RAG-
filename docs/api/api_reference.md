# API Reference

All REST routes are versioned under `/api/v1`. Interactive OpenAPI documentation is available at `GET /docs` and `GET /redoc`.

## Route Groups (16 REST Groups + MCP + Health)

| Group | Prefix | Key Endpoints |
| --- | --- | --- |
| Health | `/health` | `GET /live`, `GET /ready` |
| Auth | `/api/v1/auth` | `POST /register`, `/login`, `/refresh`, `/logout`, `/password-reset/request`, `/password-reset/confirm`, `GET /me` |
| Users | `/api/v1/users` | `GET /`, `POST /`, `PATCH /{user_id}/role` |
| Organizations | `/api/v1/organizations` | `GET /current`, `PATCH /current`, `POST /teams`, `POST /teams/{team_id}/members` |
| Workspaces | `/api/v1/workspaces` | `GET /`, `POST /` |
| Documents | `/api/v1/documents` | `GET /`, `POST /upload`, `GET /{id}`, `GET /{id}/chunks`, `POST /{id}/replace`, `PATCH /{id}`, `POST /{id}/acls`, `POST /{id}/reindex`, `DELETE /{id}`, `POST /{id}/summarize`, `POST /compare` |
| Collections | `/api/v1/collections` | `GET /`, `POST /`, `POST /{id}/documents`, `DELETE /{id}` |
| Ingestion | `/api/v1/ingestion` | `GET /jobs`, `GET /jobs/{id}`, `POST /jobs/{id}/retry`, `POST /preview-chunks` |
| Search | `/api/v1/search` | `POST /` (hybrid, dense, sparse; Qdrant or pgvector; RRF or weighted; rerank) |
| Retrieval | `/api/v1/retrieval` | `POST /debug`, `GET /graph` |
| Chat | `/api/v1/chat` | `POST /query`, `POST /stream` (SSE), `POST /messages/{id}/feedback`, `GET /citations/{id}` |
| Conversations | `/api/v1/conversations` | `GET /`, `POST /`, `GET /{id}`, `DELETE /{id}` |
| Evaluations | `/api/v1/evaluations` | `GET /datasets`, `POST /datasets`, `GET /runs`, `GET /runs/{id}`, `POST /runs` |
| Analytics | `/api/v1/analytics` | `GET /overview` |
| Models | `/api/v1/models` | `GET /`, `POST /migrate-embeddings` |
| Admin | `/api/v1/admin` | `GET /system-status`, `GET /metrics` (Prometheus) |
| Audit | `/api/v1/audit` | `GET /` |
| MCP (REST) | `/api/v1/mcp` | `GET /tools`, `POST /call` |
| MCP (JSON-RPC 2.0) | `/mcp` | `POST /mcp` (`initialize`, `notifications/initialized`, `tools/list`, `tools/call`) |

## Authentication
Send `Authorization: Bearer <access_token>` and optionally `X-Workspace-ID: <uuid>` on all protected routes.
