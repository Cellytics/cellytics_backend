"""Minimal in-process sliding-window rate limiter.

Good enough for a single Render instance. If the API ever runs on more than one
instance, move this to Redis or rely on the per-account lockout stored in the
database (which already works across instances).
"""

import time
from collections import defaultdict, deque
from threading import Lock
from typing import Deque, Dict


class SlidingWindowLimiter:
    def __init__(self, max_events: int, window_seconds: int):
        self.max_events = max_events
        self.window = window_seconds
        self._events: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def _prune(self, q: Deque[float], now: float) -> None:
        while q and now - q[0] > self.window:
            q.popleft()

    def is_limited(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._events[key]
            self._prune(q, now)
            if not q:
                self._events.pop(key, None)
            return len(q) >= self.max_events

    def hit(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            q = self._events[key]
            self._prune(q, now)
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()
