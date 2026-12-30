from __future__ import annotations

import uuid

import dramatiq
from dramatiq.brokers.redis import RedisBroker

from app.core.config import get_settings
from app.core.database import session_scope
from app.ingestion.pipeline import run_ingestion_pipeline
from app.observability.logging import get_logger

logger = get_logger("ekip.workers")

_settings = get_settings()
redis_broker = RedisBroker(url=_settings.redis_url)
dramatiq.set_broker(redis_broker)


@dramatiq.actor(max_retries=3, min_backoff=2000, max_backoff=30000, time_limit=300_000)
def process_ingestion_job(job_id: str) -> dict[str, object]:
    logger.info("worker_ingestion_started", job_id=job_id)
    with session_scope() as db:
        job = run_ingestion_pipeline(db, uuid.UUID(job_id))
        return {"job_id": str(job.id), "status": job.status, "progress_pct": job.progress_pct}
