# Production Deployment Guide

## Containerized Stack
1. Copy `.env.example` to `.env` and generate a cryptographically random `SECRET_KEY` (64+ chars) and strong `POSTGRES_PASSWORD`.
2. Restrict `CORS_ORIGINS` to your production domain(s) and terminate TLS 1.3 at a reverse proxy (Caddy/Nginx/ALB).
3. Validate Compose configuration:
   ```bash
   docker compose config
   ```
4. Launch the full stack:
   ```bash
   docker compose up -d --build
   ```
5. Switch `INGESTION_EXECUTION_MODE=dramatiq` so uploads are processed asynchronously by the `worker` service pool.

## Operations
- **Readiness Probe**: `GET /health/ready` (verifies PostgreSQL, `pgvector`, Redis, and Qdrant).
- **Liveness Probe**: `GET /health/live`.
- **Prometheus Metrics**: `GET /api/v1/admin/metrics` (see `infra/monitoring/prometheus.yml`).
- **Backups**: Run `infra/scripts/backup_postgres.sh` on a scheduled cron; snapshot Qdrant `/qdrant/storage` volume and `uploads_data` volume daily.
