"""Compliance Worker Service Entry Point."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
from typing import Any

import orjson
from chetak_infra_common import KafkaProducerManager
from prometheus_client import Counter, Gauge
from sqlalchemy.ext.asyncio import create_async_engine

from .otr_calculator import OTRCalculator
from ..metrics_server import start_metrics_server

# ---------------------------------------------------------------------------
# Prometheus metrics
# ---------------------------------------------------------------------------
COMPLIANCE_OTR_CHECKS = Counter(
    "chetak_compliance_otr_checks_total",
    "Total OTR check cycles executed",
)
COMPLIANCE_VIOLATIONS = Counter(
    "chetak_compliance_violations_total",
    "Total compliance violations detected",
    ["violation_type"],
)
COMPLIANCE_OTR_RATIO = Gauge(
    "chetak_compliance_otr_ratio",
    "Current OTR ratio (orders / trades)",
    ["algo_id"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("compliance-worker")

# Kafka topic for risk / compliance events (matches docker-compose topic init)
COMPLIANCE_TOPIC = "trading.events.risk"


def _build_violation_publisher(
    producer: KafkaProducerManager,
) -> Any:
    """Return an async callback that publishes a violation dict to Kafka.

    This is the *Adapter-layer* bridge that the Logic-layer OTRCalculator
    invokes via callback injection (QCLAW pattern).
    """

    async def _publish_violation(violation: dict[str, Any]) -> None:
        await producer.publish(
            topic=COMPLIANCE_TOPIC,
            value=violation,
            key=violation.get("algo_id", "unknown"),
        )
        logger.info(
            "ComplianceViolationEvent published to Kafka",
            extra={
                "algo_id": violation.get("algo_id"),
                "violation_type": violation.get("violation_type"),
                "topic": COMPLIANCE_TOPIC,
            },
        )

    return _publish_violation


async def main() -> None:
    """Run the compliance worker."""
    database_url = os.getenv("WORKER_DATABASE_URL", "")
    kafka_bootstrap = os.getenv("WORKER_KAFKA_BOOTSTRAP", "herald:9092")

    if not database_url:
        logger.error("WORKER_DATABASE_URL environment variable not set")
        return

    logger.info("Starting Compliance Worker...")
    start_metrics_server(9102)

    # Initialize DB
    db_engine = create_async_engine(
        database_url,
        echo=False,
        pool_size=10,
        max_overflow=5,
        pool_timeout=30,
        pool_recycle=1800,
    )

    # Initialize Kafka producer for compliance events
    producer = KafkaProducerManager(bootstrap_servers=kafka_bootstrap)
    await producer.start()
    logger.info("Kafka producer started for compliance events")

    # Wire up the OTR calculator with the violation callback
    on_violation = _build_violation_publisher(producer)
    otr_calc = OTRCalculator(db_engine, on_violation=on_violation)

    # Handle shutdown signals
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def signal_handler() -> None:
        logger.info("Shutdown signal received")
        stop_event.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, signal_handler)

    # Start tasks
    worker_task = asyncio.create_task(otr_calc.run_loop())

    try:
        # Wait for stop signal
        await stop_event.wait()
    finally:
        logger.info("Shutting down...")
        worker_task.cancel()
        try:
            await worker_task
        except asyncio.CancelledError:
            pass
        await producer.stop()
        await db_engine.dispose()
        logger.info("Shutdown complete")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception as e:
        logger.critical("Fatal error", exc_info=True)
