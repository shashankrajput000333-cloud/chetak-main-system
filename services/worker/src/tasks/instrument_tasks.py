"""Instrument synchronization task -- daily sync from broker APIs.

Scheduled daily at 08:30 IST (before pre-open session at 09:00).
Uses InstrumentSyncer from chetak-infra-common to fetch instruments
from registered broker sources, normalize to canonical format, and
persist to Redis DB 3 for O(1) lookup by all pods.
"""
from __future__ import annotations

import asyncio
import logging

from ..celery_app import app

logger = logging.getLogger(__name__)


@app.task(
    name="worker.sync_instruments",
    bind=True,
    max_retries=3,
    autoretry_for=(ConnectionError, TimeoutError, OSError),
    retry_backoff=True,
    retry_backoff_max=300,
)
def sync_instruments(self) -> dict[str, int]:
    """Sync instrument metadata from all registered broker sources.

    Scheduled daily at 08:30 IST (before pre-open session).
    Uses InstrumentSyncer from chetak-infra-common to:
    1. Fetch instruments from registered broker APIs
    2. Normalize to canonical format
    3. Persist to Redis DB 3 (instruments:* keys, 48h TTL)
    4. Publish instruments:updated notification
    """
    logger.info("Starting instrument sync...")
    return asyncio.run(_sync_instruments())


async def _sync_instruments() -> dict[str, int]:
    """Async implementation of instrument sync."""
    import os

    from chetak_infra_common import RedisManager
    from chetak_infra_common.instrument_sync import InstrumentSyncer

    redis_url = os.environ.get("REDIS_URL", "redis://pulse:6379/0")
    # Strip trailing /N from URL for RedisManager (it appends /{db} per call)
    base_url = redis_url.rsplit("/", 1)[0] if redis_url.count("/") > 2 else redis_url
    redis_manager = RedisManager(base_url=base_url)

    syncer = InstrumentSyncer(redis_manager=redis_manager, db_index=3)

    # Note: Sources are registered dynamically. In Docker, broker adapters
    # would register fetchers via syncer.register_source(). Without registered
    # sources, sync_all() returns empty dict gracefully.
    results = await syncer.sync_all()
    total = sum(results.values())
    logger.info(
        "Instrument sync complete: %d instruments from %d sources",
        total,
        len(results),
    )
    return results
