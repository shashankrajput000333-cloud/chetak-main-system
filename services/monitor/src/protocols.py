from __future__ import annotations

import asyncio
from enum import StrEnum
from typing import Any, Protocol, TypedDict

import orjson


class Tier(StrEnum):
    """Event importance tier."""

    RICH = "RICH"
    MINIMAL = "MINIMAL"


class Event(TypedDict):
    """Canonical monitor event envelope."""

    type: str
    tier: str
    timestamp: float
    data: dict[str, Any]


class Source(Protocol):
    """Async event source — pushes events into a queue."""

    async def start(self, queue: asyncio.Queue[Event]) -> None: ...

    async def stop(self) -> None: ...


class Sink(Protocol):
    """Async event consumer — formats and emits events."""

    async def emit(self, event: Event) -> None: ...

    async def close(self) -> None: ...


_HASH_KEY = "monitor:state"


class StateStore:
    """Key-value store backed by Redis hash or in-memory dict."""

    def __init__(self, *, redis_client: Any | None = None) -> None:
        self._redis = redis_client
        self._mem: dict[str, str] = {}

    @classmethod
    def in_memory(cls) -> StateStore:
        """Factory for test / standalone usage."""
        return cls(redis_client=None)

    @classmethod
    async def from_redis(cls, redis_url: str, db: int = 0) -> StateStore:
        """Connect to Redis and return a store backed by it."""
        import redis.asyncio as aioredis

        client = aioredis.from_url(redis_url, db=db, decode_responses=True)
        return cls(redis_client=client)

    async def get(self, key: str) -> str | None:
        """Retrieve a string value."""
        if self._redis is not None:
            return await self._redis.hget(_HASH_KEY, key)
        return self._mem.get(key)

    async def set(self, key: str, value: str) -> None:
        """Store a string value."""
        if self._redis is not None:
            await self._redis.hset(_HASH_KEY, key, value)
        else:
            self._mem[key] = value

    async def get_dict(self, key: str) -> dict | None:
        """Retrieve a JSON-serialised dict."""
        raw = await self.get(key)
        if raw is None:
            return None
        return orjson.loads(raw)

    async def set_dict(self, key: str, value: dict) -> None:
        """Store a dict as JSON."""
        await self.set(key, orjson.dumps(value).decode())

    async def close(self) -> None:
        """Shutdown Redis connection if present."""
        if self._redis is not None:
            await self._redis.aclose()
