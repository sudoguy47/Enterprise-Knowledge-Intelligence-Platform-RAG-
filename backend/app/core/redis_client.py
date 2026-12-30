from __future__ import annotations

import json
import threading
import time
from typing import Any

import redis

from app.core.config import get_settings

_client: redis.Redis | None = None
_client_lock = threading.Lock()


def get_redis_client() -> redis.Redis:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                settings = get_settings()
                _client = redis.Redis.from_url(
                    settings.redis_url,
                    decode_responses=True,
                    socket_timeout=2.0,
                    socket_connect_timeout=2.0,
                )
    return _client


def check_redis_health() -> dict[str, Any]:
    try:
        r = get_redis_client()
        pong = r.ping()
        info = r.info("memory")
        return {
            "status": "healthy" if pong else "unhealthy",
            "used_memory_human": info.get("used_memory_human"),
        }
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}


class CacheService:
    """Tenant- and ACL-aware JSON cache backed by Redis with safe in-memory fallback."""

    def __init__(self) -> None:
        self._local: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()

    def get_json(self, key: str) -> Any | None:
        try:
            raw = get_redis_client().get(key)
            if raw is not None:
                return json.loads(raw)
        except Exception:
            pass
        with self._lock:
            item = self._local.get(key)
            if item is None:
                return None
            expires_at, raw = item
            if expires_at < time.monotonic():
                self._local.pop(key, None)
                return None
            return json.loads(raw)

    def set_json(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        ttl = ttl_seconds or get_settings().cache_ttl_seconds
        payload = json.dumps(value, default=str)
        try:
            get_redis_client().setex(key, ttl, payload)
            return
        except Exception:
            pass
        with self._lock:
            self._local[key] = (time.monotonic() + ttl, payload)

    def delete_prefix(self, prefix: str) -> int:
        deleted = 0
        try:
            r = get_redis_client()
            keys = list(r.scan_iter(match=f"{prefix}*", count=200))
            if keys:
                deleted += int(r.delete(*keys))
        except Exception:
            pass
        with self._lock:
            local_keys = [k for k in self._local if k.startswith(prefix)]
            for k in local_keys:
                self._local.pop(k, None)
                deleted += 1
        return deleted


cache_service = CacheService()
