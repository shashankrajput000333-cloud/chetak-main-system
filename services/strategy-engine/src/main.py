"""Pod 6: Strategy Engine entry point.

Starts all components in order:
  1. Load configuration
  2. Start health/metrics HTTP server (:8002)
  3. Start StrategyExecutionEngine
  4. Deploy configured strategies
  5. Start gRPC tick consumer (Pod 4)
  6. Enter main tick loop
  7. On SIGINT/SIGTERM -> graceful shutdown
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sys
import threading

import uvicorn

from .config import EngineConfig
from .engine import StrategyExecutionEngine
from .health import app as health_app
from .health import configure as configure_health
from .models import StrategyConfig

logger = logging.getLogger(__name__)


def _setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s.%(msecs)03d %(levelname)-8s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
    )
    logging.getLogger("grpc").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def _start_health_server(port: int) -> None:
    uvicorn.run(
        health_app,
        host="0.0.0.0",
        port=port,
        log_level="warning",
        access_log=False,
    )


async def _run(config: EngineConfig) -> None:
    engine = StrategyExecutionEngine(config)
    configure_health(engine)

    # Health server in background thread
    health_thread = threading.Thread(
        target=_start_health_server,
        args=(config.metrics_port,),
        daemon=True,
        name="health-server",
    )
    health_thread.start()
    logger.info("Health server started on :%d", config.metrics_port)

    # Signal handlers
    if sys.platform != "win32":
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, engine.request_shutdown)

    try:
        await engine.start()

        # Deploy a default EMA crossover strategy for testing
        # In production, strategies are deployed via API/DB
        await engine.deploy_strategy(
            StrategyConfig(
                strategy_id="default_ema",
                name="Default EMA Crossover",
                strategy_type="ema_crossover",
                symbols=["NSE:NIFTY50-INDEX", "NSE:RELIANCE-EQ"],
                params={"fast_period": 9, "slow_period": 21},
            )
        )

        # Start consuming ticks from Pod 4
        all_symbols = []
        for cfg in engine._strategy_configs.values():
            all_symbols.extend(cfg.symbols)
        all_symbols = list(set(all_symbols))

        await engine.start_tick_consumer(all_symbols)

        logger.info(
            "Strategy Engine (Pod 6) ready -- "
            "strategies=%d  symbols=%d  health=:%d",
            engine.active_strategy_count,
            len(all_symbols),
            config.metrics_port,
        )

        # Main loop (blocks until shutdown)
        await engine.run()

    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt received")
    except Exception:
        logger.exception("Fatal error in strategy engine")
    finally:
        await engine.shutdown()


def main() -> None:
    config = EngineConfig()
    _setup_logging("INFO")

    logger.info("=" * 60)
    logger.info("  CHETAK Strategy Engine v2.0 -- Pod 6")
    logger.info("  Feed Processor: %s:%d", config.feed_grpc_host, config.feed_grpc_port)
    logger.info("  Health port: %d", config.metrics_port)
    logger.info("  ML inference: %s", config.ml_inference_enabled)
    logger.info("=" * 60)

    asyncio.run(_run(config))


if __name__ == "__main__":
    main()
