"""Minimal in-process rate limiter (fixed window per client key)."""

from __future__ import annotations

import threading
import time
from collections import defaultdict

from .uploads import UploadRejected


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            hits = [t for t in self._hits[key] if now - t < self.window]
            if len(hits) >= self.limit:
                self._hits[key] = hits
                raise UploadRejected(
                    "UP1029",
                    f"rate limit exceeded ({self.limit} analyses per "
                    f"{int(self.window)}s); retry shortly",
                    429,
                )
            hits.append(now)
            self._hits[key] = hits
            if len(self._hits) > 4096:  # bound memory on hostile clients
                for stale in [k for k, v in self._hits.items() if not v]:
                    del self._hits[stale]


limiter = RateLimiter(limit=20, window_seconds=60)
