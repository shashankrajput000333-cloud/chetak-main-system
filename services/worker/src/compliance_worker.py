"""Compliance Worker Service Entry Point."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
from typing import Any

import orjson
from aiokafka import AIOKafkaProducer
from sqlalchemy.ext.asyncio import create_async_engine

from compliance.otr_calculator import OTRCalculator

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("compliance-worker")

# Kafka topic for risk / compliance events (matches docker-compose topic init)
COMPLIANCE_TOPIC = "trading.events.risk"


def _build_violation_publisher(
    producer: AIOKafkaProducer,
) -> Any:
    """Return an async callback that publishes a violation dict to Kafka.

    This is the *Adapter-layer* bridge that the Logic-layer OTRCalculator
    invokes via callback injection (QCLAW pattern).
    """

    async def _publish_violation(violation: dict[str, Any]) -> None:
        value = orjson.dumps(violation)
        await producer.send_and_wait(
            topic=COMPLIANCE_TOPIC,
            value=value,
            key=violation.get("algo_id", "unknown").encode("utf-8"),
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

    # Initialize DB
    db_engine = create_async_engine(database_url, echo=False)

    # Initialize Kafka producer for compliance events
    producer = AIOKafkaProducer(
        bootstrap_servers=kafka_bootstrap,
        compression_type="lz4",
        acks="all",
        linger_ms=5,
    )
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
        logger.info("Kafka producer stopped")
        await db_engine.dispose()
        logger.info("Shutdown complete")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception as e:
        logger.critical("Fatal error", exc_info=True)
