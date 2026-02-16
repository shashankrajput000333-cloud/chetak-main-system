"""ModelPublisher -- publish trained models to Redis DB 4.

Key pattern: ml:model:{type}:champion
After publishing, sends pub/sub notification on ml:model:updated.
"""

from __future__ import annotations

import logging
import pickle
from typing import Any

import orjson

logger = logging.getLogger(__name__)


class ModelPublisher:
    """Publish serialized ML models to Redis for online inference."""

    def __init__(self, redis_url: str = "redis://redis:6379/4") -> None:
        self._redis_url = redis_url
        self._redis = None

    async def connect(self) -> None:
        from redis.asyncio import Redis

        self._redis = Redis.from_url(self._redis_url, decode_responses=False)
        await self._redis.ping()
        logger.info("ModelPublisher connected to Redis DB 4")

    async def publish_model(
        self,
        model_type: str,
        model: Any,
        metadata: dict | None = None,
        role: str = "champion",
        ttl_seconds: int = 7 * 86400,
    ) -> str:
        """Serialize and store a model in Redis.

        Args:
            model_type: e.g. "xgboost_signal", "lightgbm_signal"
            model: The trained model object (must be picklable)
            metadata: Optional metadata dict
            role: "champion", "challenger", or "shadow"
            ttl_seconds: TTL in seconds (default 7 days)

        Returns:
            The Redis key used
        """
        if self._redis is None:
            raise RuntimeError("ModelPublisher: not connected. Call connect() first.")
        key = f"ml:model:{model_type}:{role}"
        serialized = pickle.dumps(model)
        await self._redis.set(key, serialized, ex=ttl_seconds)

        if metadata:
            meta_key = f"ml:model:{model_type}:meta"
            await self._redis.set(meta_key, orjson.dumps(metadata), ex=ttl_seconds)

        # Notify subscribers
        await self._redis.publish("ml:model:updated", f"{model_type}:{role}")
        logger.info(
            "Published model %s:%s (%d bytes, TTL=%ds)",
            model_type,
            role,
            len(serialized),
            ttl_seconds,
        )
        return key

    async def close(self) -> None:
        if self._redis:
            await self._redis.close()
