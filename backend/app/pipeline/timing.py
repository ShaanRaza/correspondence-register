"""Per-step wall-clock timing, so a slow ingest says WHICH step was slow."""

from __future__ import annotations

import time
from contextlib import contextmanager


class StageTimer:
    def __init__(self) -> None:
        self._totals: dict[str, float] = {}

    @contextmanager
    def step(self, name: str):
        started = time.monotonic()
        try:
            yield
        finally:
            self._totals[name] = self._totals.get(name, 0.0) + (time.monotonic() - started)

    def seconds(self, name: str) -> float:
        return self._totals.get(name, 0.0)

    def summary(self) -> str:
        return ", ".join(f"{name} {secs:.2f}s" for name, secs in self._totals.items())
