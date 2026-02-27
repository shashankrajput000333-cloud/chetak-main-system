"""Loads/saves DriftMonitor reference features from/to Redis.

At post-market, the day's feature vectors are saved to Redis as the
reference distribution. At pre-market next day, they're loaded and
fed to ``DriftMonitor.set_reference()`` to activate drift detection.

QCLAW: Q-Adapter layer (Redis I/O in load/save methods).
"""
from __future__ import annotations

import io
import logging

import numpy as np

logger = logging.getLogger(__name__)

REDIS_KEY = "ml:drift_reference:latest"


class DriftReferenceLoader:
    """Serializes numpy feature arrays for Redis storage."""

    MIN_SAMPLES = 200

    @staticmethod
    def serialize(features: np.ndarray) -> bytes:
        """Serialize a numpy array to bytes for Redis storage."""
        buf = io.BytesIO()
        np.save(buf, features)
        return buf.getvalue()

    @staticmethod
    def deserialize(blob: bytes | None) -> np.ndarray | None:
        """Deserialize bytes back to numpy array. Returns None for None input."""
        if blob is None:
            return None
        buf = io.BytesIO(blob)
        return np.load(buf)

    async def load(self, redis_manager, db: int = 2) -> np.ndarray | None:
        """Load reference features from Redis."""
        try:
            r = await redis_manager.get(db)
            blob = await r.get(REDIS_KEY)
            return self.deserialize(blob)
        except Exception:
            logger.exception("Failed to load drift reference from Redis")
            return None

    async def save(self, redis_manager, features: np.ndarray, db: int = 2) -> None:
        """Save reference features to Redis with 7-day TTL."""
        try:
            r = await redis_manager.get(db)
            blob = self.serialize(features)
            await r.set(REDIS_KEY, blob, ex=7 * 86400)  # 7-day TTL
            logger.info("Saved drift reference: shape=%s, size=%d bytes", features.shape, len(blob))
        except Exception:
            logger.exception("Failed to save drift reference to Redis")
