"""Request-scoped and TTL-based caching for API endpoints.

Two caching strategies:

1. **Request-scoped** — A per-request dict that deduplicates repeated reads
   within a single request lifecycle.  Zero overhead, zero configuration.

2. **TTL-based** — Redis-backed caching for expensive read endpoints
   (dashboard, analytics, intelligence).  Uses ``AppCache`` from ``cache.py``.

Usage::

    from src.core.request_cache import CacheControl, cached_endpoint

    # Decorator for TTL-based caching
    @router.get("/dashboard/summary")
    @cached_endpoint(ttl=10, key_prefix="dashboard")
    async def dashboard_summary(...):
        ...

    # Dependency for request-scoped cache
    @router.get("/complex")
    async def complex_read(rcache: dict = Depends(get_request_cache)):
        if "positions" not in rcache:
            rcache["positions"] = await fetch_positions()
        return rcache["positions"]
"""
from __future__ import annotations

import functools
import hashlib
import logging
from typing import Any

from fastapi import Request

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Request-scoped cache (per-request dict)
# ---------------------------------------------------------------------------


_REQUEST_CACHE_KEY = "_chetak_request_cache"


async def get_request_cache(request: Request) -> dict[str, Any]:
    """FastAPI dependency — returns a request-scoped dict for dedup reads.

    The dict is created on first access and lives for the request duration.
    """
    if not hasattr(request.state, _REQUEST_CACHE_KEY):
        setattr(request.state, _REQUEST_CACHE_KEY, {})
    return getattr(request.state, _REQUEST_CACHE_KEY)


# ---------------------------------------------------------------------------
# TTL-based endpoint caching
# ---------------------------------------------------------------------------


class CacheControl:
    """Cache control configuration for an endpoint."""

    __slots__ = ("ttl", "key_prefix", "vary_on_user")

    def __init__(
        self, ttl: int = 10, key_prefix: str = "", *, vary_on_user: bool = False,
    ) -> None:
        self.ttl = ttl
        self.key_prefix = key_prefix
        self.vary_on_user = vary_on_user


def cached_endpoint(ttl: int = 10, key_prefix: str = "", vary_on_user: bool = False):
    """Decorator for TTL-based caching of GET endpoint responses.

    Caches the JSON-serializable return value in ``AppCache`` (Redis DB 3).
    Cache key = ``ep:{key_prefix}:{hash_of_query_params}``

    Parameters
    ----------
    ttl:
        Time-to-live in seconds.
    key_prefix:
        Unique prefix for this endpoint's cache entries.
    vary_on_user:
        If True, include user ID in cache key (per-user caching).
    """
    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            request: Request | None = kwargs.get("request")
            if request is None:
                for arg in args:
                    if isinstance(arg, Request):
                        request = arg
                        break

            if request is None:
                return await func(*args, **kwargs)

            # Build cache key
            from .cache import app_cache
            if not app_cache.available:
                return await func(*args, **kwargs)

            params_str = str(sorted(request.query_params.items()))
            key_hash = hashlib.md5(params_str.encode(), usedforsecurity=False).hexdigest()[:12]
            parts = ["ep", key_prefix or func.__name__, key_hash]

            if vary_on_user:
                user = kwargs.get("user") or kwargs.get("_")
                if isinstance(user, dict):
                    parts.append(user.get("sub", "anon"))

            cache_key = ":".join(parts)

            # Try cache
            cached = await app_cache.get(cache_key)
            if cached is not None:
                return cached

            # Execute and cache
            result = await func(*args, **kwargs)

            # Only cache JSON-serializable results (Pydantic models, dicts, lists)
            try:
                if hasattr(result, "model_dump"):
                    await app_cache.set(cache_key, result.model_dump(), ttl=ttl)
                elif isinstance(result, dict | list):
                    await app_cache.set(cache_key, result, ttl=ttl)
            except Exception:
                logger.debug("cached_endpoint: failed to cache %s", cache_key)

            return result

        return wrapper
    return decorator
