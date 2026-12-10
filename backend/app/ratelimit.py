"""Per-client failure limiter for access-code and invite-code guesses.

In-memory and per-process. That is correct while the service runs a single
worker (WEB_CONCURRENCY=1, as the deployment docs require). Before scaling to
more than one worker or instance, replace this with a shared store, or the
limit becomes per-worker and guesses are multiplied by the worker count.
"""

from __future__ import annotations

import threading
import time

from fastapi import HTTPException


class FailureLimiter:
    def __init__(self, max_failures: int = 5, window_seconds: int = 600) -> None:
        self._max = max_failures
        self._window = window_seconds
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> list[float]:
        kept = [t for t in self._failures.get(key, []) if now - t < self._window]
        if kept:
            self._failures[key] = kept
        else:
            self._failures.pop(key, None)
        return kept

    def check(self, key: str) -> None:
        with self._lock:
            if len(self._recent(key, time.monotonic())) >= self._max:
                raise HTTPException(
                    status_code=429,
                    detail="Too many wrong codes. Wait a few minutes and try again.",
                )

    def record_failure(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            self._recent(key, now)
            self._failures.setdefault(key, []).append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
