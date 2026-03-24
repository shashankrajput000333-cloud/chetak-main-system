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

# Default symbols to subscribe if Redis has no engine:active_symbols
_DEFAULT_SYMBOLS: list[str] = [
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

# Known index symbols that need -INDEX suffix for Fyers
_INDEX_SYMBOLS_STARTUP = frozenset({
    "NIFTY50", "NIFTYBANK", "NIFTY", "BANKNIFTY", "FINNIFTY",
    "MIDCPNIFTY", "NIFTY100", "NIFTYNXT50", "INDIA VIX",
})


def _canonical_to_fyers(canonical: str) -> str:
    """Convert canonical symbol to Fyers subscribe format.

    Brain stores canonical: ``NSE:RELIANCE`` -> ``NSE:RELIANCE-EQ``
    Brain stores canonical: ``NSE:NIFTY50``  -> ``NSE:NIFTY50-INDEX``
    Already-suffixed symbols are returned unchanged.
    """
    if canonical.endswith(("-EQ", "-INDEX")):
        return canonical
    parts = canonical.split(":", 1)
    tradingsymbol = parts[1] if len(parts) == 2 else canonical
    if tradingsymbol in _INDEX_SYMBOLS_STARTUP:
        return f"{canonical}-INDEX"
    return f"{canonical}-EQ"


async def _load_symbols_from_redis(redis_url: str) -> list[str] | None:
    """Read engine:active_symbols from Redis DB 2.

    Returns a list of Fyers-formatted symbols, or None on failure.
    """
    try:
        import orjson
        import redis.asyncio as aioredis

        # Strip trailing /N from URL and use /2 for Session/Engine DB
        base_url = redis_url.rsplit("/", 1)[0] if redis_url.count("/") > 2 else redis_url
        r = aioredis.from_url(f"{base_url}/2")
        try:
            active_raw = await r.get("engine:active_symbols")
            if not active_raw:
                return None
            canonical_symbols: list[str] = orjson.loads(active_raw)
            fyers_symbols = [_canonical_to_fyers(s) for s in canonical_symbols]
            logger.info(
                "Loaded %d symbols from engine:active_symbols",
                len(fyers_symbols),
            )
            return fyers_symbols
        finally:
            await r.aclose()
    except Exception:
        logger.warning(
            "Failed to read engine:active_symbols from Redis",
            exc_info=True,
        )
        return None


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

        # Subscribe to symbols: prefer Redis engine:active_symbols, fall back to defaults
        subscribe_symbols = await _load_symbols_from_redis(config.redis_url)
        if subscribe_symbols is None:
            subscribe_symbols = list(_DEFAULT_SYMBOLS)
            logger.info(
                "No engine:active_symbols in Redis -- using %d defaults",
                len(subscribe_symbols),
            )
        if processor._broker_mgr and processor._broker_mgr.connected_brokers:
            await processor._broker_mgr.subscribe(subscribe_symbols)
            logger.info(
                "Subscribed to %d symbols on %s",
                len(subscribe_symbols),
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
