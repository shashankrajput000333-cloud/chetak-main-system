"""Celery application configuration -- Pod 7.

Includes:
- Task serialization and routing
- Beat schedule for periodic tasks
- Worker lifecycle hooks for metrics
- BaseTaskWithRetry for exponential backoff on transient failures
- OpenTelemetry auto-instrumentation for Celery tasks
- Prometheus multiprocess mode for prefork worker pool
"""
from __future__ import annotations

import os
import tempfile

from celery import Celery, Task
from celery.schedules import crontab
from celery.signals import worker_process_shutdown, worker_ready, worker_shutdown

from chetak_config_common.tracing import configure_tracing, instrument_redis, shutdown_tracing

# Prometheus multiprocess mode: each Celery prefork worker writes metrics to
# shared mmap files in this directory.  The metrics HTTP server aggregates them.
# MUST be set BEFORE importing metrics module (which creates Prometheus collectors).
if not os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
    _prom_dir = os.path.join(tempfile.gettempdir(), "prometheus_multiproc")
    os.makedirs(_prom_dir, exist_ok=True)
    os.environ["PROMETHEUS_MULTIPROC_DIR"] = _prom_dir

from . import metrics as _metrics  # noqa: F401, E402 - register Prometheus collectors
from .config import WorkerConfig
from .metrics_server import start_metrics_server, stop_metrics_server


class BaseTaskWithRetry(Task):
    """Base task class with automatic retry + exponential backoff.

    Context7 recommendation: use autoretry_for with retry_backoff for
    transient failures (network, DB connection, broker API timeouts).
    """

    autoretry_for = (ConnectionError, TimeoutError, OSError)
    max_retries = 5
    retry_backoff = True          # Exponential backoff: 1s, 2s, 4s, 8s, ...
    retry_backoff_max = 600       # Cap at 10 minutes
    retry_jitter = True           # Add jitter to prevent thundering herd


app = Celery(
    "chetak-worker",
    broker="redis://pulse:6379/0",
    backend="redis://pulse:6379/0",
    task_cls=BaseTaskWithRetry,
)

app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_default_retry_delay=60,
    worker_prefetch_multiplier=1,

    # ── Celery Beat Schedule ──────────────────────────────────────────
    beat_schedule={
        # Order reconciliation: every 5 minutes during market hours (9:15-15:30 IST)
        "reconcile-orders-5m": {
            "task": "worker.reconcile_orders",
            "schedule": 300.0,  # 5 minutes
            "options": {"queue": "orders"},
        },
        # Instrument sync: daily at 08:30 IST (before pre-open at 09:00)
        "sync-instruments-daily": {
            "task": "worker.sync_instruments",
            "schedule": crontab(hour=8, minute=30),
            "options": {"queue": "data"},
        },
        # OHLCV aggregation: every 1 minute during market hours
        "aggregate-ohlcv-1m": {
            "task": "worker.aggregate_ohlcv",
            "schedule": 60.0,  # 1 minute
            "kwargs": {"timeframe": "1m"},
            "options": {"queue": "data"},
        },
        # OHLCV 5m aggregation: every 5 minutes
        "aggregate-ohlcv-5m": {
            "task": "worker.aggregate_ohlcv",
            "schedule": 300.0,
            "kwargs": {"timeframe": "5m"},
            "options": {"queue": "data"},
        },
        # OHLCV 15m aggregation: every 15 minutes
        "aggregate-ohlcv-15m": {
            "task": "worker.aggregate_ohlcv",
            "schedule": 900.0,
            "kwargs": {"timeframe": "15m"},
            "options": {"queue": "data"},
        },
        # OHLCV 1h aggregation: every hour
        "aggregate-ohlcv-1h": {
            "task": "worker.aggregate_ohlcv",
            "schedule": 3600.0,
            "kwargs": {"timeframe": "1h"},
            "options": {"queue": "data"},
        },
        # OHLCV daily aggregation: at 15:35 IST (after market close)
        "aggregate-ohlcv-daily": {
            "task": "worker.aggregate_ohlcv",
            "schedule": crontab(hour=15, minute=35),
            "kwargs": {"timeframe": "1d"},
            "options": {"queue": "data"},
        },
        # TimescaleDB compression: daily at 16:00 IST (after market close)
        "trigger-compression-daily": {
            "task": "worker.trigger_compression",
            "schedule": crontab(hour=16, minute=0),
            "options": {"queue": "maintenance"},
        },
        # Retention cleanup: weekly on Sunday at 02:00 IST
        "retention-cleanup-weekly": {
            "task": "worker.retention_cleanup",
            "schedule": crontab(hour=2, minute=0, day_of_week="sunday"),
            "options": {"queue": "maintenance"},
        },
        # Health check: every 2 minutes
        "health-check-2m": {
            "task": "worker.health_check",
            "schedule": 120.0,
            "options": {"queue": "maintenance"},
        },
        # EOD settlement: daily at 15:35 IST
        "eod-settlement-daily": {
            "task": "worker.eod_settlement",
            "schedule": crontab(hour=15, minute=35),
            "options": {"queue": "orders"},
        },
        # Database backup: daily at 03:00 IST (after all nightly pipelines)
        # Creates compressed pg_dump + sync_status.json. 30-day retention.
        # Storage: ~90 MB/day × 30 days = ~2.7 GB peak (auto-cleaned).
        "backup-database-daily": {
            "task": "worker.backup_database",
            "schedule": crontab(hour=3, minute=0),
            "kwargs": {"retention_days": 30},
            "options": {"queue": "maintenance"},
        },
        # Raw tick cleanup: daily at 03:30 IST (after backup completes)
        # Only drops historical_ticks chunks. OHLCV is NEVER deleted.
        # 730 days = 2 years of raw tick data retained.
        "cleanup-old-data-daily": {
            "task": "worker.cleanup_old_data",
            "schedule": crontab(hour=3, minute=30),
            "kwargs": {"days": 730},
            "options": {"queue": "data"},
        },

        # ── Historical Data Pipeline ────────────────────────────────────
        # ORDERING: download (16:00) → gaps (16:15) → reconcile (16:30)
        # → ML train (17:00) → backtest (17:30) → autopilot (18:00)
        # NOTE: download MUST complete before ML training starts.
        "download-historical-daily": {
            "task": "worker.download_historical_data",
            "schedule": crontab(hour=16, minute=0),
            "kwargs": {"symbol": "__ALL__", "broker": "fyers", "days": 1},
            "options": {"queue": "data"},
        },
        # Daily gap detection: 16:15 IST (after download at 16:00)
        "detect-data-gaps-daily": {
            "task": "worker.detect_data_gaps",
            "schedule": crontab(hour=16, minute=15),
            "kwargs": {"symbol": "__ALL__", "days": 7},
            "options": {"queue": "data"},
        },
        # Daily reconciliation: 16:30 IST (after gap detection)
        "reconcile-candles-daily": {
            "task": "worker.reconcile_candles",
            "schedule": crontab(hour=16, minute=30),
            "kwargs": {"symbol": "__ALL__", "broker": "fyers"},
            "options": {"queue": "data"},
        },
        # Weekly corporate actions: Sunday 04:00 IST
        "apply-corp-actions-weekly": {
            "task": "worker.apply_corporate_actions",
            "schedule": crontab(hour=4, minute=0, day_of_week="sunday"),
            "kwargs": {"symbol": "__ALL__"},
            "options": {"queue": "data"},
        },
        # Position sync with broker: every 5 min during market hours
        "sync-positions-5m": {
            "task": "worker.sync_positions",
            "schedule": 300.0,
            "options": {"queue": "orders"},
        },
        # EOD summary report: 15:45 IST on trading days
        "eod-summary-report": {
            "task": "worker.send_eod_summary",
            "schedule": crontab(hour=15, minute=45),
            "options": {"queue": "notifications"},
        },
        # Auto gap backfill: 16:45 IST daily (after reconcile at 16:30)
        "auto-gap-backfill-daily": {
            "task": "worker.detect_data_gaps",
            "schedule": crontab(hour=16, minute=45),
            "kwargs": {"symbol": "__ALL__", "days": 7, "auto_fill": True},
            "options": {"queue": "data"},
        },

        # ── ML Training Pipeline ──────────────────────────────────────────
        # FIXED: ML training at 17:00 (was 16:00 — ran BEFORE download)
        # Dependency chain: download (16:00) → reconcile (16:30) → train (17:00)
        "train-ml-models-daily": {
            "task": "worker.train_models_batch",
            "schedule": crontab(hour=17, minute=0),
            "kwargs": {"lookback_days": 90},
            "options": {"queue": "ml_training"},
        },

        # ── Auto Self-Backtesting ────────────────────────────────────────
        # Auto-backtest: 17:30 IST (after ML training at 17:00)
        "auto-backtest-daily": {
            "task": "worker.auto_backtest",
            "schedule": crontab(hour=17, minute=30),
            "kwargs": {"lookback_days": 90},
            "options": {"queue": "simulation"},
        },

        # ── Auto-Pilot Strategy Rotation ────────────────────────────────────
        # Auto-pilot: 18:00 IST (after backtest at 17:30)
        # FIXED: was 17:30 (same time as backtest — race condition)
        "autopilot-daily": {
            "task": "worker.autopilot_daily",
            "schedule": crontab(hour=18, minute=0),
            "kwargs": {"risk_budget": 10_000},
            "options": {"queue": "simulation"},
        },

        # ── Daily Narrative Report ─────────────────────────────────────────
        # Rich performance report: 15:50 IST (after EOD summary at 15:45)
        "daily-narrative-report": {
            "task": "worker.send_daily_narrative",
            "schedule": crontab(hour=15, minute=50),
            "options": {"queue": "notifications"},
        },

        # ── Intra-Day DB Reconciliation ───────────────────────────────────
        # Tiered OHLCV reconciliation: every 5 min during market hours
        "reconcile-intraday": {
            "task": "worker.reconcile_intraday",
            "schedule": 300.0,  # Every 5 minutes
            "options": {"queue": "data"},
        },

        # ── Weekly Compliance Report ───────────────────────────────────────
        # SEBI compliance report: Friday 16:00 IST
        "weekly-compliance-report": {
            "task": "worker.generate_compliance_report",
            "schedule": crontab(day_of_week=5, hour=16, minute=0),
            "args": [7],
            "options": {"queue": "notifications"},
        },

        # ── Autonomous Pipeline ─────────────────────────────────────────
        "bulk-historical-download": {
            "task": "worker.bulk_historical_download",
            "schedule": crontab(hour=22, minute=0),
            "kwargs": {"years": 10, "source": "yahoo"},
            "options": {"queue": "data"},
        },
        "train-autonomous-pipeline": {
            "task": "worker.train_autonomous_pipeline",
            "schedule": crontab(hour=22, minute=30),
            "kwargs": {"lookback_days": 180},
            "options": {"queue": "ml_training"},
        },
        "daily-learning": {
            "task": "worker.daily_learning",
            "schedule": crontab(hour=16, minute=45),
            "options": {"queue": "ml_training"},
        },
        "walk-forward-validation": {
            "task": "worker.walk_forward_validate",
            "schedule": crontab(hour=23, minute=0),
            "kwargs": {"lookback_days": 180},
            "options": {"queue": "ml_training"},
        },
        "train-hmm-regime": {
            "task": "worker.train_hmm_regime",
            "schedule": crontab(hour=23, minute=30),
            "kwargs": {"lookback_days": 180},
            "options": {"queue": "ml_training"},
        },

        # ── Alpha Verification (Weekly) ───────────────────────────────────
        # Walk-forward backtest: Sunday 23:00 IST
        "alpha-verification-weekly": {
            "task": "worker.alpha_verification",
            "schedule": crontab(hour=23, minute=0, day_of_week=0),
            "options": {"queue": "ml_training"},
        },

        # ── Feature Store Precomputation ──────────────────────────────────
        # Offline: every 5 min, compute features for all symbols → TimescaleDB
        "precompute-features-offline": {
            "task": "worker.precompute_features_offline",
            "schedule": 300.0,
            "options": {"queue": "data"},
        },
        # Online: every 1 min, refresh Redis DB 4 feature cache
        "refresh-online-features": {
            "task": "worker.refresh_online_features",
            "schedule": 60.0,
            "options": {"queue": "data"},
        },

        # ── Universe Model (L1 Cross-Sectional) ────────────────────────────
        # Train universe model: 16:30 IST daily (after market close)
        "train-universe-model": {
            "task": "worker.train_universe_model",
            "schedule": crontab(hour=16, minute=30),
            "kwargs": {"lookback_days": 180},
            "options": {"queue": "ml_training"},
        },
        # Pre-market ranking: 08:30 IST (after ML readiness)
        "rank-universe-premarket": {
            "task": "worker.rank_universe_premarket",
            "schedule": crontab(hour=8, minute=30),
            "options": {"queue": "ml_training"},
        },
        # Intraday re-ranking: every 15 min during market hours
        "rank-universe-intraday": {
            "task": "worker.rank_universe_intraday",
            "schedule": 900.0,
            "options": {"queue": "ml_training"},
        },
        # Monthly membership refresh: 1st of month at 07:00 IST
        "refresh-universe-membership": {
            "task": "worker.refresh_universe_membership",
            "schedule": crontab(day_of_month=1, hour=7, minute=0),
            "options": {"queue": "data"},
        },

        # ── Monthly Universe Re-Scan ──────────────────────────────────────
        # Scan all Nifty 200 symbols against all strategies: 1st of month, 20:00 IST
        "monthly-universe-rescan": {
            "task": "simulation.monthly-universe-rescan",
            "schedule": crontab(day_of_month=1, hour=20, minute=0),
            "kwargs": {"lookback_days": 60},
            "options": {"queue": "simulation"},
        },

        # ── Platform Readiness (Cold Start) ──────────────────────────────
        # Pre-market ML readiness: 08:00 IST daily (backfill data + train models if missing)
        "ensure-ml-ready-premarket": {
            "task": "worker.ensure_ml_ready",
            "schedule": crontab(hour=8, minute=0),
            "options": {"queue": "ml_training"},
        },

        # ── FII/DII Institutional Flow ─────────────────────────────────────
        # Daily FII/DII cash market data: 19:30 IST (after NSE publishes ~18:00)
        "collect-fii-dii-daily": {
            "task": "worker.collect_fii_dii",
            "schedule": crontab(hour=19, minute=30),
            "options": {"queue": "data"},
        },

        # ── Bhavcopy Download ──────────────────────────────────────────────
        # NSE bhavcopy (delivery percentage): daily at 19:00 IST (after market close + data finalization)
        "download-bhavcopy-daily": {
            "task": "tasks.bhavcopy_tasks.download_bhavcopy",
            "schedule": crontab(hour=19, minute=0),
            "options": {"queue": "data"},
        },

        # ── Factor Attribution ──────────────────────────────────────────────
        # Daily Brinson-Fachler decomposition: 16:15 IST (after market close)
        "factor-attribution-daily": {
            "task": "tasks.attribution_tasks.compute_attribution",
            "schedule": crontab(hour=16, minute=15),
            "options": {"queue": "data"},
        },

        # ── VaR Monitor ──────────────────────────────────────────────────────
        # Portfolio VaR: every 5 min (breach alerts to Redis DB 5)
        "var-monitor-5m": {
            "task": "tasks.risk_tasks.compute_portfolio_var",
            "schedule": 300.0,
            "options": {"queue": "compliance"},
        },

        # ── Pre-Market Scanner ───────────────────────────────────────────────
        # Chartink momentum scan: 08:30 IST (before market open at 09:15)
        "run-scanner-premarket": {
            "task": "tasks.scanner_tasks.run_premarket_scan",
            "schedule": crontab(hour=8, minute=30),
            "options": {"queue": "data"},
        },

        # ── News Sentiment Pipeline ──────────────────────────────────────────
        # Score Indian financial news every 30 min during market hours
        "score-news-sentiment": {
            "task": "tasks.sentiment_tasks.score_news_sentiment",
            "schedule": crontab(minute="*/30", hour="9-16"),
            "options": {"queue": "data"},
        },

        # ── Fill Persistence Pipeline ──────────────────────────────────────
        # Drain paper fills from Redis Stream to DB (every 5s)
        "persist-fills-5s": {
            "task": "worker.persist_fills",
            "schedule": 5.0,
            "options": {"queue": "data"},
        },
        # Drain trade log entries from Redis Stream to DB (every 5s)
        "persist-trade-log-5s": {
            "task": "worker.persist_trade_log",
            "schedule": 5.0,
            "options": {"queue": "data"},
        },
        # Drain autonomous transition records from Redis Stream to DB (every 5s)
        "persist-autonomous-transitions-5s": {
            "task": "worker.persist_autonomous_transitions",
            "schedule": 5.0,
            "options": {"queue": "data"},
        },

        # ── Margin Snapshot ─────────────────────────────────────────────────
        # Broker funds snapshot: every 5 min during market hours (09-16 IST)
        "snapshot-margin-5m": {
            "task": "worker.snapshot_margin",
            "schedule": crontab(minute="*/5", hour="9-16"),
            "options": {"queue": "maintenance"},
        },

        # ── Fundamentals Ingestion ──────────────────────────────────────────
        # Yahoo Finance fundamentals: weekly Sunday 18:00 IST
        "ingest-fundamentals-weekly": {
            "task": "worker.ingest_fundamentals",
            "schedule": crontab(hour=18, minute=0, day_of_week=0),
            "options": {"queue": "data"},
        },
    },

    # Task routing
    task_routes={
        "worker.sync_instruments": {"queue": "data"},
        "worker.auto_backtest": {"queue": "simulation"},
        "worker.autopilot_daily": {"queue": "simulation"},
        "worker.reconcile_orders": {"queue": "orders"},
        "worker.eod_settlement": {"queue": "orders"},
        "worker.aggregate_ohlcv": {"queue": "data"},
        "worker.cleanup_old_data": {"queue": "data"},
        "worker.trigger_compression": {"queue": "maintenance"},
        "worker.retention_cleanup": {"queue": "maintenance"},
        "worker.health_check": {"queue": "maintenance"},
        "worker.download_historical_data": {"queue": "data"},
        "worker.detect_data_gaps": {"queue": "data"},
        "worker.apply_corporate_actions": {"queue": "data"},
        "worker.reconcile_candles": {"queue": "data"},
        "worker.reconcile_intraday": {"queue": "data"},
        "worker.train_model": {"queue": "ml_training"},
        "worker.train_models_batch": {"queue": "ml_training"},
        "worker.run_walk_forward": {"queue": "data"},
        "worker.send_telegram": {"queue": "notifications"},
        "worker.send_email": {"queue": "notifications"},
        "worker.alert_risk_breach": {"queue": "notifications"},
        "worker.notify_fill": {"queue": "notifications"},
        "worker.notify_signal": {"queue": "notifications"},
        "worker.sync_positions": {"queue": "orders"},
        "worker.send_eod_summary": {"queue": "notifications"},
        "worker.send_daily_narrative": {"queue": "notifications"},
        "worker.generate_compliance_report": {"queue": "notifications"},
        "worker.bulk_historical_download": {"queue": "data"},
        "worker.train_autonomous_pipeline": {"queue": "ml_training"},
        "worker.daily_learning": {"queue": "ml_training"},
        "worker.walk_forward_validate": {"queue": "ml_training"},
        "worker.train_hmm_regime": {"queue": "ml_training"},
        "worker.ensure_ml_ready": {"queue": "ml_training"},
        "worker.ensure_platform_ready": {"queue": "ml_training"},
        "worker.cold_start_bootstrap": {"queue": "data"},  # Sprint 8: full pipeline chain
        "worker.backup_database": {"queue": "maintenance"},  # Daily backup at 03:00 IST
        "worker.persist_fills": {"queue": "data"},
        "worker.persist_trade_log": {"queue": "data"},
        "worker.persist_autonomous_transitions": {"queue": "data"},
        "worker.snapshot_margin": {"queue": "maintenance"},
        "worker.ingest_fundamentals": {"queue": "data"},
        "worker.refresh_universe_membership": {"queue": "data"},
        "tasks.bhavcopy_tasks.download_bhavcopy": {"queue": "data"},
        "tasks.risk_tasks.*": {"queue": "compliance"},
        "tasks.scanner_tasks.*": {"queue": "data"},
        "tasks.sentiment_tasks.*": {"queue": "data"},
        "ml.evolve-strategy": {"queue": "ml_training"},
        "simulation.batch-backtest": {"queue": "simulation"},
        "simulation.monthly-universe-rescan": {"queue": "simulation"},
    },
)

app.autodiscover_tasks(["src.tasks"])

_historical_writer_thread = None


def _start_historical_writer(config: WorkerConfig) -> None:
    """Start HistoricalWriter in a background thread with its own event loop."""
    import asyncio
    import logging
    import threading

    from .tasks.historical_writer import HistoricalWriter

    log = logging.getLogger("chetak.historical_writer")
    # asyncpg needs raw postgresql:// DSN, not the SQLAlchemy dialect
    dsn = config.database_url.replace("+asyncpg", "")

    async def _run() -> None:
        writer = HistoricalWriter(
            dsn=dsn,
            bootstrap_servers=config.kafka_bootstrap,
            topic=config.kafka_tick_topic,
            group_id=f"{config.kafka_group_id}-writer",
            batch_size=config.batch_size,
            batch_timeout=config.batch_timeout_seconds,
        )
        await writer.start()
        try:
            await writer.run()
        finally:
            await writer.stop()

    def _thread_target() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(_run())
        except Exception:
            log.exception("HistoricalWriter crashed")
        finally:
            loop.close()

    global _historical_writer_thread  # noqa: PLW0603
    _historical_writer_thread = threading.Thread(
        target=_thread_target, daemon=True, name="historical-writer",
    )
    _historical_writer_thread.start()
    log.info("HistoricalWriter started in background thread")


@worker_ready.connect
def _on_worker_ready(**_kwargs) -> None:
    config = WorkerConfig()
    start_metrics_server(config.metrics_port)

    # OpenTelemetry distributed tracing (empty endpoint = disabled unless overridden)
    otlp_ep = os.environ.get("WORKER_OTLP_ENDPOINT", "")
    configure_tracing(service_name="chetak-worker", otlp_endpoint=otlp_ep)
    instrument_redis()

    # Auto-instrument Celery tasks
    try:
        from opentelemetry.instrumentation.celery import CeleryInstrumentor

        CeleryInstrumentor().instrument()
    except ImportError:
        pass

    # Start HistoricalWriter (Kafka -> TimescaleDB tick persistence)
    if os.environ.get("HISTORICAL_WRITER_ENABLED", "").lower() == "true":
        _start_historical_writer(config)

    # Startup data health check (best-effort, non-blocking)
    try:
        import asyncio as _aio
        import logging as _logging

        from .data.health_check import run_health_check
        from .db import get_shared_pool

        _hc_log = _logging.getLogger("chetak.health_check")

        async def _run_check():
            pool = await get_shared_pool(config)
            return await run_health_check(pool)

        report = _aio.run(_run_check())
        if report.needs_backfill:
            _hc_log.info("Data gaps (will resolve after bulk download): %s", report.issues)
        _hc_log.info(
            "Data health: %d daily symbols, latest=%s, %d 1m symbols",
            report.daily_symbols, report.daily_latest, report.intraday_symbols,
        )
    except Exception:
        pass  # health check is best-effort, don't block worker startup

    # Startup Redis DB validation (fail-fast if misconfigured)
    try:
        import asyncio as _aio_r
        import logging as _log_r

        from .db import validate_redis_connections

        _redis_log = _log_r.getLogger("chetak.redis_check")
        results = _aio_r.run(validate_redis_connections(config))
        failed = {db: msg for db, msg in results.items() if msg != "ok"}
        if failed:
            _redis_log.error("Redis DB validation FAILED: %s", failed)
        else:
            _redis_log.info("Redis DB validation: all %d DBs OK", len(results))
    except Exception:
        pass  # Redis validation is best-effort at startup

    # Guru auto-trigger: fire ensure_platform_ready on boot (30s countdown)
    # Only guru (ML_WORKER=true) triggers this, not rider
    if os.environ.get("ML_WORKER") == "true":
        try:
            from .tasks.platform_readiness import ensure_platform_ready

            ensure_platform_ready.apply_async(queue="ml_training", countdown=30)
            import logging as _logging

            _logging.getLogger("chetak.platform_readiness").info(
                "Queued ensure_platform_ready (30s countdown)"
            )
        except Exception:
            pass  # non-fatal: will run on next Beat schedule


@worker_process_shutdown.connect
def _on_worker_process_shutdown(pid: int, **_kwargs) -> None:
    """Mark dead worker process so Prometheus can clean up its metrics."""
    try:
        from prometheus_client import multiprocess

        multiprocess.mark_process_dead(pid)
    except Exception:
        pass


@worker_shutdown.connect
def _on_worker_shutdown(**_kwargs) -> None:
    stop_metrics_server()
    shutdown_tracing()
