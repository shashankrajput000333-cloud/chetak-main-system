"""Pod 6: Strategy Engine entry point.

Starts all components in order:
  1. Load configuration
  2. Start health/metrics HTTP server (:8002)
  3. Connect to TimescaleDB and load strategies
  4. Start Kafka event producer
  5. Start gRPC control plane (:50061)
  6. Start StrategyExecutionEngine
  7. Deploy strategies loaded from DB
  8. Start gRPC tick consumer (Pod 4)
  9. Start config hot reload listener (Redis pub/sub)
 10. Enter main tick loop
 11. On SIGINT/SIGTERM -> graceful shutdown
"""
from __future__ import annotations

import asyncio
import logging
import signal
import sys
import threading

import uvicorn

from chetak_config_common.tracing import configure_tracing, instrument_redis, shutdown_tracing

from .communication.control_plane import ControlPlaneServer
from .communication.db_reader import DatabaseReader
from .communication.kafka_producer import KafkaEventProducer
from .communication.kill_switch_sync import KillSwitchSync
from .config import EngineConfig
from .engine import StrategyExecutionEngine
from .health import app as health_app
from .health import configure as configure_health
from .lifecycle.daily_orchestrator import DailyOrchestrator
from .lifecycle.warmup import WarmupManager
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


async def _load_strategies_from_db(config: EngineConfig) -> list[StrategyConfig]:
    """Connect to TimescaleDB and load enabled strategy configs."""
    dsn = config.database_url
    if not dsn:
        # Fallback: construct from environment convention
        dsn = "postgresql://chetak:change-me-local@vault:5432/trading_db"

    db_reader = DatabaseReader(dsn=dsn)
    try:
        await db_reader.connect()
        strategies = await db_reader.load_strategies()
        await db_reader.close()
        return strategies
    except Exception:
        logger.exception("Failed to load strategies from DB -- using default")
        return []


async def _run(config: EngineConfig) -> None:
    # OpenTelemetry distributed tracing (empty endpoint = disabled)
    otlp_endpoint = getattr(config, "otlp_endpoint", "")
    if otlp_endpoint:
        configure_tracing(service_name="chetak-strategy-engine", otlp_endpoint=otlp_endpoint)
    instrument_redis()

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

    kafka_producer: KafkaEventProducer | None = None
    control_plane: ControlPlaneServer | None = None
    orchestrator: DailyOrchestrator | None = None
    orch_task: asyncio.Task | None = None
    kill_switch_sync: KillSwitchSync | None = None

    try:
        await engine.start()

        # ── Kill Switch Sync (bidirectional OMS ↔ Engine) ────────────
        try:
            kill_switch_sync = KillSwitchSync(
                kill_switch=engine._kill_switch,
                redis_manager=engine._redis_manager,
                session_redis_db=config.redis_session_db,
            )
            await kill_switch_sync.start_listener()
            logger.info("Kill switch sync listener started (OMS ↔ Engine)")
            await kill_switch_sync.start_strategy_listener()
            logger.info("Strategy kill switch listener started (killswitch:strategy)")
        except Exception:
            logger.warning("Kill switch sync failed to start -- engine won't receive OMS kill switch events")
            kill_switch_sync = None

        # ── Restore performance data from Redis (E4) ─────────────────
        try:
            await engine._performance_store.restore_tracker(engine._performance_tracker)
        except Exception:
            logger.warning("Performance restore failed — starting with empty history")

        # ── Kafka Event Producer ──────────────────────────────────────
        kafka_bootstrap = config.kafka_bootstrap
        try:
            kafka_producer = KafkaEventProducer(bootstrap_servers=kafka_bootstrap)
            await kafka_producer.start()
            engine._kafka_producer = kafka_producer
            logger.info("Kafka event producer started: %s", kafka_bootstrap)
        except Exception:
            logger.warning("Kafka producer failed to start -- signals will not be published to Kafka")
            kafka_producer = None

        # ── Control Plane gRPC Server ─────────────────────────────────
        try:
            control_plane = ControlPlaneServer(engine, port=50061)
            await control_plane.start()
        except Exception:
            logger.warning("Control plane gRPC server failed to start")
            control_plane = None

        # ── Load strategies from DB ───────────────────────────────────
        db_strategies = await _load_strategies_from_db(config)

        if db_strategies:
            logger.info("Deploying %d strategies from database", len(db_strategies))
            for strat_cfg in db_strategies:
                try:
                    await engine.deploy_strategy(strat_cfg)
                except Exception:
                    logger.exception(
                        "Failed to deploy strategy: %s (%s)",
                        strat_cfg.strategy_id,
                        strat_cfg.strategy_type,
                    )
        else:
            logger.warning(
                "No strategies loaded from database. Engine running with 0 strategies. "
                "Use bootstrap.sh or the API to deploy strategies."
            )

        # ── Load risk policies from DB ────────────────────────────────
        try:
            dsn = config.database_url
            db_reader = DatabaseReader(dsn=dsn)
            await db_reader.connect()
            policies = await db_reader.load_risk_policies()
            await db_reader.close()
            if policies:
                # Apply first matching global policy to pre-trade validator
                for policy in policies:
                    if policy.scope == "global":
                        engine._pre_trade.max_position_size = policy.engine.max_position_size
                        engine._pre_trade.max_order_value = policy.max_order_value_inr
                        engine._pre_trade.max_price_deviation_pct = policy.engine.max_price_deviation_pct
                        engine._pre_trade.max_exposure = policy.engine.max_exposure_inr
                        logger.info("Applied global risk policy from DB")
                        break
        except Exception:
            logger.warning("Failed to load risk policies from DB -- using config defaults")

        # ── Catch-up backfill: fetch today's missed candles from broker ──
        try:
            from .data.catchup_backfill import catchup_backfill

            all_syms_for_backfill = list({
                s for cfg in engine._strategy_configs.values() for s in cfg.symbols
            })
            backfill_results = await catchup_backfill(
                db_url=config.database_url,
                symbols=all_syms_for_backfill,
            )
            backfill_total = sum(backfill_results.values())
            if backfill_total > 0:
                logger.info("Catch-up backfill: %d candles inserted", backfill_total)
        except Exception:
            logger.warning("Catch-up backfill failed -- warmup uses whatever DB has")

        # ── Warm up strategies with historical data ──────────────────
        try:
            warmup_mgr = WarmupManager(db_url=config.database_url)
            warmup_results = await warmup_mgr.warmup_all(
                engine._strategies, engine._strategy_configs,
                indicator_engine=engine._shared_indicators,
            )
            for sid, syms in warmup_results.items():
                total = sum(syms.values())
                if total > 0:
                    logger.info("Warmed up %s: %d candles across %d symbols", sid, total, len(syms))
        except Exception:
            logger.warning("Strategy warm-up failed -- starting cold")

        # ── Load previous-day OHLC for daily-data strategies ──────────
        try:
            import asyncpg as _apg
            _pool = await _apg.create_pool(config.database_url, min_size=1, max_size=2, command_timeout=15)
            try:
                all_syms = list({s for cfg in engine._strategy_configs.values() for s in cfg.symbols})
                await engine._daily_ohlc_provider.load(_pool, all_syms)
            finally:
                await _pool.close()
        except Exception:
            logger.warning("DailyOHLC initial load failed -- gap/pivot skip signals until next pre-market")

        # ── Start consuming ticks from Pod 4 ──────────────────────────
        all_symbols: list[str] = []
        for cfg in engine._strategy_configs.values():
            all_symbols.extend(cfg.symbols)
        all_symbols = list(set(all_symbols))

        await engine.start_tick_consumer(all_symbols)

        # ── Start MultiTF candle subscriber (feeds LiveMultiTFComputer) ──
        _mtf_task: asyncio.Task | None = None
        try:
            import asyncpg as _apg_mtf
            _mtf_pool = await _apg_mtf.create_pool(
                config.database_url, min_size=1, max_size=2, command_timeout=15,
            )
            from .data.multi_tf_candle_subscriber import MultiTFCandleSubscriber
            _mtf_subscriber = MultiTFCandleSubscriber(
                pool=_mtf_pool, computer=engine._live_multi_tf_computer,
                symbols=all_symbols, poll_interval=60,
            )
            _mtf_task = asyncio.create_task(_mtf_subscriber.run(), name="multi-tf-sub")
            logger.info("MultiTF candle subscriber started: %d symbols", len(all_symbols))
        except Exception:
            logger.warning("MultiTF candle subscriber failed to start -- multi-TF features degraded")

        # ── Periodic universe refresh (L1 alpha rankings) ──
        _universe_task: asyncio.Task | None = None
        if config.alpha_pyramid_mode != "disabled":
            async def _periodic_universe_refresh() -> None:
                while True:
                    try:
                        await asyncio.sleep(config.universe_poll_interval)
                        await engine._universe_subscriber.refresh(
                            engine._redis_manager, redis_db=3,
                        )
                    except asyncio.CancelledError:
                        break
                    except Exception:
                        logger.debug("Periodic universe refresh failed", exc_info=True)

            _universe_task = asyncio.create_task(
                _periodic_universe_refresh(), name="universe-poll",
            )
            logger.info("Universe poll started (mode=%s, interval=%ds)",
                        config.alpha_pyramid_mode, config.universe_poll_interval)

        # ── Config Hot Reload Listener ─────────────────────────────────
        try:
            await engine.start_config_listener()
            logger.info("Config hot reload listener activated")
        except Exception:
            logger.warning("Config hot reload listener failed to start -- live param updates disabled")

        # ── Daily Lifecycle Orchestrator ──────────────────────────────
        orchestrator = DailyOrchestrator(engine)
        orch_task = asyncio.create_task(orchestrator.run(), name="daily-orchestrator")

        from .lifecycle.daily_orchestrator import MarketPhase, _current_phase
        phase = _current_phase()
        logger.info("Market phase at startup: %s", phase.value)
        if phase in (MarketPhase.POST_MARKET, MarketPhase.OVERNIGHT):
            logger.info("After-hours startup — engine will wait for next market open")

        logger.info(
            "Strategy Engine (Pod 6) ready -- "
            "strategies=%d  symbols=%d  health=:%d  kafka=%s  grpc_control=:%d",
            engine.active_strategy_count,
            len(all_symbols),
            config.metrics_port,
            "connected" if kafka_producer else "disconnected",
            50061,
        )

        # Main loop (blocks until shutdown)
        await engine.run()

    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt received")
    except Exception:
        logger.exception("Fatal error in strategy engine")
    finally:
        # Cancel orchestrator
        if orchestrator:
            orchestrator.cancel()
        if orch_task:
            orch_task.cancel()

        # Graceful shutdown in order
        if kill_switch_sync:
            await kill_switch_sync.stop()

        await engine.shutdown()

        if control_plane:
            await control_plane.stop()

        if kafka_producer:
            await kafka_producer.stop()

        # Flush remaining OTel spans
        shutdown_tracing()

        logger.info("Strategy engine fully shut down")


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
