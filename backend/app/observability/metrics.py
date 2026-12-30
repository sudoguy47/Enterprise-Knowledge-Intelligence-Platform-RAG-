from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Any


class MetricsRegistry:
    """Thread-safe in-process observability metrics registry with Prometheus export."""

    def __init__(self, window_size: int = 500) -> None:
        self._lock = threading.Lock()
        self._started_at = time.time()
        self._counters: dict[str, int] = defaultdict(int)
        self._timings: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=window_size))
        self._token_totals: dict[str, int] = defaultdict(int)

    def inc(self, name: str, value: int = 1) -> None:
        with self._lock:
            self._counters[name] += value

    def observe_ms(self, stage: str, ms: float) -> None:
        with self._lock:
            self._timings[stage].append(round(max(ms, 0.0), 3))

    def record_tokens(self, prompt_tokens: int, completion_tokens: int) -> None:
        with self._lock:
            self._token_totals["prompt_tokens"] += max(prompt_tokens, 0)
            self._token_totals["completion_tokens"] += max(completion_tokens, 0)

    def _percentile(self, values: list[float], pct: float) -> float:
        if not values:
            return 0.0
        s = sorted(values)
        idx = min(len(s) - 1, max(0, int(round((pct / 100.0) * (len(s) - 1)))))
        return round(s[idx], 2)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            latency_summary = {}
            for stage, vals in self._timings.items():
                lst = list(vals)
                if lst:
                    latency_summary[stage] = {
                        "count": len(lst),
                        "avg_ms": round(sum(lst) / len(lst), 2),
                        "p50_ms": self._percentile(lst, 50),
                        "p95_ms": self._percentile(lst, 95),
                        "max_ms": round(max(lst), 2),
                    }
            hits = self._counters.get("cache_hits", 0)
            misses = self._counters.get("cache_misses", 0)
            hit_rate = round(hits / (hits + misses), 4) if (hits + misses) else 0.0
            return {
                "uptime_seconds": round(time.time() - self._started_at, 1),
                "counters": dict(self._counters),
                "cache_hit_rate": hit_rate,
                "tokens": dict(self._token_totals),
                "latency_ms": latency_summary,
            }

    def to_prometheus(self) -> str:
        snap = self.snapshot()
        lines = [
            "# HELP ekip_uptime_seconds Process uptime in seconds",
            "# TYPE ekip_uptime_seconds gauge",
            f"ekip_uptime_seconds {snap['uptime_seconds']}",
        ]
        for k, v in snap["counters"].items():
            safe = k.replace(".", "_").replace("-", "_")
            lines.append(f"# TYPE ekip_{safe}_total counter")
            lines.append(f"ekip_{safe}_total {v}")
        for k, v in snap["tokens"].items():
            lines.append(f"# TYPE ekip_{k}_total counter")
            lines.append(f"ekip_{k}_total {v}")
        for stage, stats in snap["latency_ms"].items():
            safe = stage.replace(".", "_").replace("-", "_")
            lines.append(f"# TYPE ekip_stage_{safe}_avg_ms gauge")
            lines.append(f"ekip_stage_{safe}_avg_ms {stats['avg_ms']}")
            lines.append(f"ekip_stage_{safe}_p95_ms {stats['p95_ms']}")
        return "\n".join(lines) + "\n"


metrics_registry = MetricsRegistry()
