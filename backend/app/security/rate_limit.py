from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from app.core.exceptions import RateLimitError
from app.core.redis_client import get_redis_client


class RateLimiter:
    """Sliding-window rate limiter using Redis sorted sets with in-memory fallback."""

    def __init__(self) -> None:
        self._local: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: int) -> None:
        if limit <= 0:
            return
        now = time.time()
        window_start = now - window_seconds
        redis_key = f"rl:{key}"
        try:
            r = get_redis_client()
            pipe = r.pipeline()
            pipe.zremrangebyscore(redis_key, 0, window_start)
            pipe.zadd(redis_key, {f"{now:.6f}": now})
            pipe.zcard(redis_key)
            pipe.expire(redis_key, window_seconds + 5)
            results = pipe.execute()
            count = int(results[2])
            if count > limit:
                raise RateLimitError(
                    f"Rate limit exceeded ({limit} requests per {window_seconds}s)",
                    retry_after=window_seconds,
                )
            return
        except RateLimitError:
            raise
        except Exception:
            pass

        with self._lock:
            dq = self._local[key]
            while dq and dq[0] < window_start:
                dq.popleft()
            if len(dq) >= limit:
                raise RateLimitError(
                    f"Rate limit exceeded ({limit} requests per {window_seconds}s)",
                    retry_after=window_seconds,
                )
            dq.append(now)


rate_limiter = RateLimiter()
