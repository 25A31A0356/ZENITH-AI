"""Sliding-window rate limiter (in-memory with optional Redis upgrade)."""
from collections import defaultdict, deque
import time
from typing import Deque, Dict
from fastapi import HTTPException, status

from backend.app.config import settings


class SlidingWindowRateLimiter:
    def __init__(self, limit_per_minute: int = settings.rate_limit_per_minute) -> None:
        self.limit = max(1, limit_per_minute)
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        window_start = now - 60.0
        q = self._buckets[key]
        while q and q[0] < window_start:
            q.popleft()
        if len(q) >= self.limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please slow down and try again shortly.",
            )
        q.append(now)


rate_limiter = SlidingWindowRateLimiter()
