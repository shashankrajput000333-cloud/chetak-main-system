"""Feed Processor entry point -- Pod 4.

Starts all components in the correct order:

    1. Load configuration from environment
    2. Start health/metrics HTTP server (:8001)
    3. Start OptimizedFeedProcessor (gRPC, Redis, Kafka, broker adapters)
    4. Enter main tick loop
    5. On SIGINT/SIGTERM -> graceful shutdown

Usage::

    python -m src.main
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sys
import threading

import uvicorn

from .config import FeedConfig
from .health import app as health_app
from .health import configure as configure_health
from .processing.processor import OptimizedFeedProcessor

logger = logging.getLogger(__name__)


def _setup_logging(level: str) -> None:
    """Configure structured logging for the feed processor."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s.%(msecs)03d %(levelname)-8s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
    )
    # Suppress noisy libraries
    logging.getLogger("aiokafka").setLevel(logging.WARNING)
    logging.getLogger("grpc").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def _start_health_server(port: int) -> None:
    """Run the health/metrics HTTP server in a background thread.

    Uvicorn is started with ``loop="none"`` so it creates its own event loop
    in this thread, leaving the main thread's asyncio loop for the processor.
    """
    uvicorn.run(
        health_app,
        host="0.0.0.0",
        port=port,
        log_level="warning",
        access_log=False,
    )


async def _run(config: FeedConfig) -> None:
    """Async entry point: start processor and handle signals."""
    processor = OptimizedFeedProcessor(config)
    configure_health(processor)

    # Start health server in a background thread
    health_thread = threading.Thread(
        target=_start_health_server,
        args=(config.metrics_port,),
        daemon=True,
        name="health-server",
    )
    health_thread.start()
    logger.info("Health server started on :%d", config.metrics_port)

    # Register signal handlers for graceful shutdown
    loop = asyncio.get_running_loop()

    def _signal_handler() -> None:
        logger.info("Shutdown signal received")
        processor.request_shutdown()

    # On Windows, signal handlers work differently
    if sys.platform != "win32":
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, _signal_handler)
    else:
        # On Windows, we rely on KeyboardInterrupt for SIGINT
        pass

    try:
        # Start all components
        await processor.start()

        # Subscribe to default symbols for live market data
        default_symbols = [
            "NSE:NIFTY50-INDEX",
            "NSE:NIFTYBANK-INDEX",
            "NSE:RELIANCE-EQ",
            "NSE:TCS-EQ",
            "NSE:INFY-EQ",
            "NSE:HDFCBANK-EQ",
            "NSE:ICICIBANK-EQ",
            "NSE:SBIN-EQ",
            "NSE:BHARTIARTL-EQ",
            "NSE:ITC-EQ",
        ]
        if processor._broker_mgr and processor._broker_mgr.connected_brokers:
            await processor._broker_mgr.subscribe(default_symbols)
            logger.info(
                "Subscribed to %d default symbols on %s",
                len(default_symbols),
                processor._broker_mgr.connected_brokers,
            )

        logger.info(
            "Feed Processor (Pod 4) ready -- "
            "gRPC=:%d  health=:%d  env=%s",
            config.grpc_port,
            config.metrics_port,
            config.environment,
        )

        # Main tick loop (blocks until shutdown)
        await processor.run()

    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt received")
    except Exception:
        logger.exception("Fatal error in feed processor")
    finally:
        await processor.shutdown()


def main() -> None:
    """Synchronous entry point."""
    config = FeedConfig()
    _setup_logging(config.log_level)

    logger.info("=" * 60)
    logger.info("  CHETAK Feed Processor v2.0 -- Pod 4")
    logger.info("  Environment: %s", config.environment)
    logger.info("  gRPC port: %d", config.grpc_port)
    logger.info("  Health port: %d", config.metrics_port)
    logger.info(
        "  Brokers: fyers=%s zerodha=%s upstox=%s shoonya=%s",
        config.fyers_enabled,
        config.zerodha_enabled,
        config.upstox_enabled,
        config.shoonya_enabled,
    )
    logger.info("=" * 60)

    asyncio.run(_run(config))


if __name__ == "__main__":
    main()
