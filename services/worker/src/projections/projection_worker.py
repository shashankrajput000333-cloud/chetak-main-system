"""Projection Worker Service Entry Point."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
from typing import Any

from chetak_infra_common import RedisManager
from prometheus_client import Counter, Gauge
from sqlalchemy.ext.asyncio import create_async_engine

from chetak_projections import EventConsumer
from ..metrics_server import start_metrics_server

# ---------------------------------------------------------------------------
# Prometheus metrics
# ---------------------------------------------------------------------------
PROJECTION_EVENTS_PROCESSED = Counter(
    "chetak_projection_events_processed_total",
    "Total events processed by projection worker",
    ["event_type"],
)
PROJECTION_LAG_SECONDS = Gauge(
    "chetak_projection_lag_seconds",
    "Lag between event timestamp and processing time",
)
PROJECTION_ERRORS = Counter(
    "chetak_projection_errors_total",
    "Total projection processing errors",
    ["error_type"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("projection-worker")


def _on_event_processed(event_type: str, lag_seconds: float) -> None:
    """Prometheus callback for successfully processed events."""
    PROJECTION_EVENTS_PROCESSED.labels(event_type=event_type).inc()
    PROJECTION_LAG_SECONDS.set(lag_seconds)


def _on_event_error(error_type: str) -> None:
    """Prometheus callback for event processing errors."""
    PROJECTION_ERRORS.labels(error_type=error_type).inc()


async def main() -> None:
    """Run the projection worker."""
    # Load configuration from environment
    kafka_bootstrap = os.getenv("WORKER_KAFKA_BOOTSTRAP", "herald:9092")
    redis_url = os.getenv("WORKER_REDIS_URL", "redis://pulse:6379/0")
    database_url = os.getenv("WORKER_DATABASE_URL", "")

    if not database_url:
        logger.error("WORKER_DATABASE_URL environment variable not set")
        return

    logger.info("Starting Projection Worker...")
    start_metrics_server(9101)

    # Initialize connections
    redis_mgr = RedisManager(base_url=redis_url.rsplit("/", 1)[0]
                             if redis_url.count("/") > 2 else redis_url)
    # DB 5 = OMS data — projections write position/order views alongside OMS state
    redis_client = await redis_mgr.get(5)
    db_engine = create_async_engine(
        database_url,
        echo=False,
        pool_size=10,
        max_overflow=5,
        pool_timeout=30,
        pool_recycle=1800,
    )

    # Initialize consumer with metrics callback
    consumer = EventConsumer(
        bootstrap_servers=kafka_bootstrap,
        group_id="projection-worker-v1",
        redis_client=redis_client,
        db_engine=db_engine,
        on_event_processed=_on_event_processed,
        on_event_error=_on_event_error,
    )

    # Handle shutdown signals
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def signal_handler() -> None:
        logger.info("Shutdown signal received")
        stop_event.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, signal_handler)

    # Start consumer
    await consumer.start()

    try:
        # Wait for stop signal
        await stop_event.wait()
    finally:
        logger.info("Shutting down...")
        await consumer.stop()
        await redis_mgr.close_all()
        await db_engine.dispose()
        logger.info("Shutdown complete")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception as e:
        logger.critical("Fatal error", exc_info=True)
