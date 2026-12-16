"""Small in-memory fixed-window rate limiter.

Good enough for a single API instance. If we ever run several instances, move the counters to
Postgres or Redis behind the same interface.
"""

import time
from collections.abc import Callable
from threading import Lock

from fastapi import Request

from app.core.errors import AppError


class RateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._windows: dict[str, tuple[float, int]] = {}
        self._lock = Lock()

    def hit(self, key: str, limit: int, window_seconds: int) -> bool:
        """Count one request for `key`. Returns False when the limit is exceeded."""
        now = self._clock()
        with self._lock:
            start, count = self._windows.get(key, (now, 0))
            if now - start >= window_seconds:
                start, count = now, 0
            count += 1
            self._windows[key] = (start, count)
            if len(self._windows) > 50_000:  # crude memory bound
                self._windows = {
                    k: v for k, v in self._windows.items() if now - v[0] < window_seconds
                }
            return count <= limit


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def enforce(request: Request, name: str, subject: str, limit: int, window_seconds: int) -> None:
    """Raise 429 if `subject` (user id or IP) exceeded `limit` calls to `name` in the window."""
    limiter: RateLimiter = request.app.state.rate_limiter
    if not limiter.hit(f"{name}:{subject}", limit, window_seconds):
        raise AppError(429, "rate_limited", "Too many requests. Please try again later.")
