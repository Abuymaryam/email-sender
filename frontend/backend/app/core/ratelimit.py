"""Simple fixed-window rate limiting for the API (per client IP).

Backend `memory` is per process (fine for one API instance). Use `redis` when running more
than one instance. If Redis is unreachable the limiter falls back to memory instead of
blocking all traffic."""
from __future__ import annotations

import logging
import threading
import time

from app.core.config import get_settings

log = logging.getLogger(__name__)


class RateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, tuple[int, int]] = {}  # key -> (window_id, count)
        self._redis = None
        self._redis_failed = False

    def _redis_client(self):  # noqa: ANN202
        s = get_settings()
        if s.rate_limit_backend != "redis" or self._redis_failed:
            return None
        if self._redis is None:
            try:
                import redis

                self._redis = redis.Redis.from_url(s.redis_url, socket_connect_timeout=1, socket_timeout=1)
            except Exception:  # noqa: BLE001
                self._redis_failed = True
                return None
        return self._redis

    def allow(self, key: str, limit: int, window_seconds: int = 60) -> bool:
        window = int(time.time() // window_seconds)
        client = self._redis_client()
        if client is not None:
            try:
                rkey = f"rl:{key}:{window}"
                n = client.incr(rkey)
                if n == 1:
                    client.expire(rkey, window_seconds + 5)
                return n <= limit
            except Exception:  # noqa: BLE001
                log.warning("Rate limiter: Redis unavailable, using in-memory counters")
                self._redis_failed = True
        with self._lock:
            w, n = self._hits.get(key, (window, 0))
            if w != window:
                w, n = window, 0
            n += 1
            self._hits[key] = (w, n)
            if len(self._hits) > 50_000:  # bound memory
                self._hits = {k: v for k, v in self._hits.items() if v[0] == window}
            return n <= limit


limiter = RateLimiter()
