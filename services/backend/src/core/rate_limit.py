"""Dependency-based route rate limiting."""
from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request, status


_redis_increment_cb: Callable[[str, int], Awaitable[int]] | None = None


def configure(redis_increment_cb: Callable[[str, int], Awaitable[int]] | None = None) -> None:
    global _redis_increment_cb
    _redis_increment_cb = redis_increment_cb


class RateLimiter:
    def __init__(self) -> None:
        self._store: dict[str, list[float]] = defaultdict(list)

    def dependency(self, key: str, max_requests: int, window_seconds: int) -> Callable[[Request], None]:
        async def limit(request: Request) -> None:
            client_ip = request.client.host if request.client else "unknown"
            route_key = f"{key}:{client_ip}"
            redis_key = f"ratelimit:{route_key}"

            if _redis_increment_cb is not None:
                count = await _redis_increment_cb(redis_key, window_seconds)
                if count > max_requests:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail=f"Rate limit exceeded for {key}",
                    )
                return

            now = time.monotonic()
            bucket = self._store[route_key]
            bucket[:] = [ts for ts in bucket if now - ts < window_seconds]
            if len(bucket) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Rate limit exceeded for {key}",
                )
            bucket.append(now)

        return limit


rate_limiter = RateLimiter()
