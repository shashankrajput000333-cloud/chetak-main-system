"""Platform readiness orchestrator — self-healing cold start.

Chains: check data → backfill gaps → train HMM → train ML models → seed drift.
Replaces the manual ``seed_ml_models.py`` script with a fully automated Celery task
that can be triggered by guru boot, Beat schedule, or API POST.

Triggers:
    - Guru boot: ``ensure_platform_ready`` via ``worker_ready`` signal + 30s countdown
    - Beat 08:00 IST: ``ensure_ml_ready`` daily pre-market
    - API POST ``/autonomous/seed/ml``: ``ensure_ml_ready(force=True)``
    - API POST ``/autonomous/seed/platform``: ``ensure_platform_ready``
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import date, datetime, timedelta
from typing import Any

import orjson

from chetak_config_common.clock import IST

from ..celery_app import app
from ..db import strip_redis_db

logger = logging.getLogger(__name__)

# Symbols for ML signal model training (matches ml_tasks.DEFAULT_TRAINING_SYMBOLS)
DEFAULT_TRAINING_SYMBOLS = [
    "NSE:NIFTY50",
    "NSE:NIFTYBANK",
    "NSE:RELIANCE",
    "NSE:TCS",
    "NSE:INFY",
    "NSE:HDFCBANK",
    "NSE:ICICIBANK",
    "NSE:SBIN",
    "NSE:BHARTIARTL",
    "NSE:ITC",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_sync_redis(redis_url: str, db: int):
    """Create a sync Redis client (for one-shot operations)."""
    import redis

    return redis.from_url(strip_redis_db(redis_url), db=db, decode_responses=True)


async def _get_fyers_creds(redis_url: str) -> dict[str, str] | None:
    """Read Fyers broker token from IdentityService (Redis DB 2 HASH).

    IdentityService stores sessions via HSET. Fields: access_token (raw),
    metadata (JSON string with app_id, client_id). MUST use HGETALL, not GET.
    """
    import redis.asyncio as aioredis

    r = aioredis.from_url(strip_redis_db(redis_url), db=2, decode_responses=True)
    try:
        creds = await r.hgetall("identity:session:fyers")
        if not creds or "access_token" not in creds:
            return None
        # IdentityService stores full "CLIENT_ID:TOKEN" for WebSocket.
        # REST API _fetch_fyers_candles() builds "Authorization: {app_id}:{access_token}"
        # so access_token must be the RAW token (strip CLIENT_ID: prefix).
        raw_token = creds["access_token"]
        if ":" in raw_token:
            raw_token = raw_token.split(":", 1)[1]
        result: dict[str, str] = {"access_token": raw_token}
        if creds.get("metadata"):
            meta = orjson.loads(creds["metadata"])
            result["app_id"] = meta.get("app_id", "")
        return result
    except Exception:
        logger.warning("Failed to read Fyers creds from IdentityService", exc_info=True)
        return None
    finally:
        await r.aclose()


async def _ensure_intraday_data(
    symbols: list[str],
    min_candles: int = 1000,
    db_url: str = "",
    redis_url: str = "",
) -> dict[str, Any]:
    """Check 1m candle counts per symbol; backfill from Fyers if needed.

    Reuses _fetch_fyers_candles() and _store_candles() from historical_data.py.
    Rate-limited to 0.5s between symbols (Fyers 10 req/s limit).
    """
    import asyncpg

    from .historical_data import (
        MIN_BACKFILL_DATES,
        _fetch_fyers_candles,
        _store_candles,
    )

    conn = await asyncpg.connect(db_url)
    try:
        rows = await conn.fetch(
            "SELECT symbol, COUNT(*) AS cnt "
            "FROM market_data.ohlcv_1m "
            "WHERE symbol = ANY($1::text[]) "
            "GROUP BY symbol",
            symbols,
        )
    finally:
        await conn.close()

    counts = {r["symbol"]: r["cnt"] for r in rows}
    need_backfill = [s for s in symbols if counts.get(s, 0) < min_candles]

    if not need_backfill:
        return {
            "status": "sufficient",
            "symbols_checked": len(symbols),
            "symbols_backfilled": 0,
        }

    # Get Fyers credentials from IdentityService
    creds = await _get_fyers_creds(redis_url)
    if creds is None:
        logger.warning("No Fyers broker token — cannot backfill intraday data")
        return {
            "status": "no_broker_token",
            "symbols_checked": len(symbols),
            "symbols_needing_backfill": len(need_backfill),
        }

    app_id = creds.get("app_id", "")
    access_token = creds["access_token"]

    # Backfill: 90 days of 1m data (within Fyers 100-day limit)
    now = datetime.now(IST)
    min_fyers = datetime.combine(
        MIN_BACKFILL_DATES["fyers"], datetime.min.time(),
    ).replace(tzinfo=IST)
    start = max(min_fyers, now - timedelta(days=90))
    end = now

    pool = await asyncpg.create_pool(db_url, min_size=1, max_size=2)
    backfilled = 0
    total_candles = 0
    try:
        for sym in need_backfill:
            try:
                candles = await _fetch_fyers_candles(
                    sym, start, end, resolution="1",
                    app_id=app_id, access_token=access_token,
                )
                if candles:
                    stored = await _store_candles(pool, sym, candles)
                    total_candles += stored
                    backfilled += 1
                    logger.info(
                        "Backfilled %s: %d candles fetched, %d stored",
                        sym, len(candles), stored,
                    )
                await asyncio.sleep(0.5)  # Rate limit
            except Exception:
                logger.exception("Failed to backfill intraday for %s", sym)
    finally:
        await pool.close()

    return {
        "status": "backfilled",
        "symbols_checked": len(symbols),
        "symbols_backfilled": backfilled,
        "total_candles": total_candles,
    }


async def _ensure_daily_data(
    symbols: list[str],
    min_candles: int = 60,
    db_url: str = "",
) -> dict[str, Any]:
    """Check daily candle counts per symbol; backfill from Yahoo if needed.

    fetch_daily_ohlcv() is synchronous (yfinance), so wrapped in executor.
    """
    import asyncpg

    from .historical_data import _store_daily_candles

    conn = await asyncpg.connect(db_url)
    try:
        rows = await conn.fetch(
            "SELECT symbol, COUNT(*) AS cnt "
            "FROM market_data.ohlcv_daily "
            "WHERE symbol = ANY($1::text[]) "
            "GROUP BY symbol",
            symbols,
        )
    finally:
        await conn.close()

    counts = {r["symbol"]: r["cnt"] for r in rows}
    need_backfill = [s for s in symbols if counts.get(s, 0) < min_candles]

    if not need_backfill:
        return {
            "status": "sufficient",
            "symbols_checked": len(symbols),
            "symbols_backfilled": 0,
        }

    # Yahoo fetch is sync — run in executor
    from ..data.yahoo_fetcher import fetch_daily_ohlcv

    loop = asyncio.get_running_loop()
    end_date = datetime.now(IST).date()
    start_date = end_date - timedelta(days=365)

    candle_map: dict[str, list[dict]] = await loop.run_in_executor(
        None,
        fetch_daily_ohlcv,
        need_backfill,
        start_date,
        end_date,
        5,
    )

    pool = await asyncpg.create_pool(db_url, min_size=1, max_size=2)
    backfilled = 0
    total_candles = 0
    try:
        for sym, candles in candle_map.items():
            try:
                stored = await _store_daily_candles(pool, sym, candles)
                total_candles += stored
                backfilled += 1
                logger.info("Backfilled daily %s: %d candles", sym, stored)
            except Exception:
                logger.exception("Failed to store daily candles for %s", sym)
    finally:
        await pool.close()

    return {
        "status": "backfilled",
        "symbols_checked": len(symbols),
        "symbols_backfilled": backfilled,
        "total_candles": total_candles,
    }


# ---------------------------------------------------------------------------
# Core orchestrator
# ---------------------------------------------------------------------------


async def _async_ensure_ml_ready(force: bool = False) -> dict[str, Any]:
    """5-step ML readiness pipeline.

    Step 1: Ensure daily data (for HMM — NSE:NIFTY50, min 60 candles)
    Step 2: Ensure intraday data (for ML models — 10 symbols, min 1000 candles)
    Step 3: Train HMM regime model (if missing or force)
    Step 4: Train per-symbol ML signal models (if missing or force)
    Step 5: Verify drift references seeded (auto-seeded by TrainingPipeline)
    """
    import redis.asyncio as aioredis

    from ..config import WorkerConfig
    from ..ml.training_pipeline import TrainingConfig, TrainingPipeline

    config = WorkerConfig()
    db_url = config.database_url.replace("postgresql+asyncpg://", "postgresql://")
    redis_url = config.redis_url

    report: dict[str, Any] = {
        "started_at": datetime.now(IST).isoformat(),
        "force": force,
    }

    # ── Step 1: Daily data (for HMM) ──────────────────────────────────
    logger.info("Step 1: Ensuring daily data for HMM training...")
    daily_report = await _ensure_daily_data(
        ["NSE:NIFTY50"], min_candles=60, db_url=db_url,
    )
    report["daily_data"] = daily_report
    logger.info("Step 1 complete: %s", daily_report["status"])

    # ── Step 2: Intraday data (for ML signal models) ──────────────────
    logger.info("Step 2: Ensuring intraday data for ML training...")
    intraday_report = await _ensure_intraday_data(
        DEFAULT_TRAINING_SYMBOLS,
        min_candles=1000,
        db_url=db_url,
        redis_url=redis_url,
    )
    report["intraday_data"] = intraday_report
    logger.info("Step 2 complete: %s", intraday_report["status"])

    # ── Step 3: HMM regime model ──────────────────────────────────────
    logger.info("Step 3: Checking HMM regime model...")
    redis_sync = _get_sync_redis(redis_url, db=4)
    hmm_exists = redis_sync.exists("ml:hmm:regime:model")

    if force or not hmm_exists:
        logger.info("Step 3: Training HMM regime model...")
        from .autonomous_tasks import _async_train_hmm

        hmm_result = await _async_train_hmm(180)
        report["hmm"] = {"action": "trained", **hmm_result}
        logger.info("Step 3 complete: HMM %s", hmm_result.get("status", "unknown"))
    else:
        report["hmm"] = {"action": "skipped", "reason": "already exists"}
        logger.info("Step 3: HMM model already exists, skipping")

    try:
        redis_sync.close()
    except Exception:
        pass

    # ── Step 4: Per-symbol ML signal models ───────────────────────────
    logger.info("Step 4: Checking per-symbol ML models...")
    pipeline = TrainingPipeline()
    models_trained = 0
    models_skipped = 0
    models_failed = 0
    model_details: list[dict] = []

    for sym in DEFAULT_TRAINING_SYMBOLS:
        # Check if champion already exists in Redis DB 4
        redis_check = aioredis.from_url(strip_redis_db(redis_url), db=4, decode_responses=True)
        try:
            # Model key pattern: ml:model:{type}_signal_{symbol}:champion
            # Check for any champion key matching this symbol
            existing_keys: list[str] = []
            sym_lower = sym.lower().replace(":", "_")
            async for key in redis_check.scan_iter(
                match=f"ml:model:*_signal_{sym_lower}:champion", count=100,
            ):
                existing_keys.append(key)
        finally:
            await redis_check.aclose()

        if existing_keys and not force:
            models_skipped += 1
            model_details.append({"symbol": sym, "action": "skipped"})
            logger.info("Step 4: %s model exists, skipping", sym)
            continue

        # Train model with redis client for publishing
        redis_ml = aioredis.from_url(strip_redis_db(redis_url), db=4, decode_responses=False)
        try:
            training_config = TrainingConfig(
                symbol=sym,
                lookback_days=120,
                min_samples=1000,
                model_types=("lightgbm", "xgboost"),
                n_folds=5,
            )
            result = await pipeline.run(
                training_config, db_url=db_url, redis=redis_ml,
            )
            if result.best_model_type != "none":
                models_trained += 1
                model_details.append({
                    "symbol": sym,
                    "action": "trained",
                    "model_type": result.best_model_type,
                    "accuracy": round(result.cv_accuracy, 4),
                })
                logger.info(
                    "Step 4: Trained %s: %s (accuracy=%.4f)",
                    sym, result.best_model_type, result.cv_accuracy,
                )
            else:
                models_skipped += 1
                model_details.append({
                    "symbol": sym,
                    "action": "insufficient_data",
                    "samples": result.train_samples,
                })
                logger.warning(
                    "Step 4: %s insufficient data (%d samples)",
                    sym, result.train_samples,
                )
        except Exception:
            models_failed += 1
            model_details.append({"symbol": sym, "action": "failed"})
            logger.exception("Step 4: Training failed for %s", sym)
        finally:
            await redis_ml.aclose()

    report["models"] = {
        "trained": models_trained,
        "skipped": models_skipped,
        "failed": models_failed,
        "details": model_details,
    }
    logger.info(
        "Step 4 complete: %d trained, %d skipped, %d failed",
        models_trained, models_skipped, models_failed,
    )

    # ── Step 5: Drift references (auto-seeded by TrainingPipeline step 8b) ──
    logger.info("Step 5: Verifying drift references...")
    redis_drift = aioredis.from_url(strip_redis_db(redis_url), db=4, decode_responses=True)
    try:
        drift_count = 0
        async for _ in redis_drift.scan_iter(match="ml:drift_reference:*", count=100):
            drift_count += 1
        report["drift"] = {
            "action": "seeded" if drift_count > 0 else "none",
            "references_found": drift_count,
        }
    finally:
        await redis_drift.aclose()
    logger.info("Step 5 complete: %d drift references found", drift_count)

    report["finished_at"] = datetime.now(IST).isoformat()
    report["status"] = "completed"
    return report


# ---------------------------------------------------------------------------
# Celery tasks
# ---------------------------------------------------------------------------


@app.task(name="worker.ensure_ml_ready", bind=True, max_retries=1, default_retry_delay=300)
def ensure_ml_ready(self, force: bool = False) -> dict:
    """Ensure ML pipeline is ready: backfill data + train models.

    Scheduled at 08:00 IST daily (pre-market). Also triggered by guru
    boot via ensure_platform_ready, or manually via API POST.

    Parameters
    ----------
    force : bool
        If True, retrain everything regardless of existing models.
    """
    logger.info(
        "ensure_ml_ready invoked: force=%s, attempt=%d/%d",
        force, self.request.retries, self.max_retries,
    )
    t0 = time.monotonic()
    try:
        result = asyncio.run(_async_ensure_ml_ready(force))
        elapsed = time.monotonic() - t0
        logger.info("ensure_ml_ready completed in %.1fs", elapsed)
        return result
    except Exception as exc:
        logger.exception("ensure_ml_ready failed")
        raise self.retry(exc=exc)


@app.task(name="worker.ensure_platform_ready", bind=True)
def ensure_platform_ready(self) -> dict:
    """Full platform readiness check: data + ML models.

    Triggered by guru boot (30s countdown) or API POST. Calls
    _async_ensure_ml_ready() and publishes status to Redis.
    """
    logger.info("ensure_platform_ready invoked")
    t0 = time.monotonic()
    try:
        result = asyncio.run(_async_ensure_ml_ready(force=False))

        # Publish readiness status to Redis DB 3 (24h TTL)
        from ..config import WorkerConfig

        config = WorkerConfig()
        redis_client = _get_sync_redis(config.redis_url, db=3)
        try:
            redis_client.set(
                "platform:readiness:status",
                orjson.dumps(result).decode(),
                ex=86400,  # 24h TTL
            )
        finally:
            try:
                redis_client.close()
            except Exception:
                pass

        elapsed = time.monotonic() - t0
        logger.info("ensure_platform_ready completed in %.1fs", elapsed)
        return result
    except Exception:
        logger.exception("ensure_platform_ready failed")
        return {"status": "failed", "error": "see logs"}


@app.task(name="worker.cold_start_bootstrap", bind=True, max_retries=1)
def cold_start_bootstrap(self, years: int = 10) -> dict:
    """Full pipeline bootstrap for first-time or fresh VPS deployments.

    Runs the COMPLETE pipeline in the correct dependency order:
      1. Download historical OHLCV (10 years × 202 symbols from Yahoo)
      2. ensure_platform_ready (ML data check + model training)
      3. auto_backtest (all strategies on 90 days)
      4. autopilot_daily (symbol rotation + capital allocation)

    This is what the nightly scheduled pipeline does across 16:00-18:00 IST,
    but collapsed into a single sequential chain for cold start.

    Sprint 1 fixed the task ORDERING (download before train). This task
    applies that same ordering for first-time boot.

    Usage:
      # Manual trigger from rider container:
      celery -A src.celery_app call worker.cold_start_bootstrap \\
          --queue=data --kwargs='{"years":10}'

      # Or via API:
      POST /api/v1/autonomous/seed/bootstrap
    """
    import asyncio as _asyncio

    logger.info(
        "cold_start_bootstrap: starting full pipeline (years=%d, attempt=%d/%d)",
        years, self.request.retries, self.max_retries,
    )
    results: dict = {"steps": []}

    # ── Step 1: Download historical data ─────────────────────────────
    # FIX: Call async function directly instead of task.apply().get()
    # which deadlocks in Celery prefork workers.
    logger.info("Step 1/4: Downloading %d years of OHLCV data...", years)
    try:
        from .autonomous_tasks import _async_bulk_download, _load_nifty200_symbols
        from .historical_data import MIN_BACKFILL_DATES

        symbols = _load_nifty200_symbols()
        end_date = datetime.now(IST).date()
        min_date = MIN_BACKFILL_DATES.get("yahoo", date(1996, 1, 1))
        start_date = min(end_date - timedelta(days=years * 365), min_date)
        if start_date < min_date:
            start_date = min_date

        dl_result = _asyncio.run(
            _async_bulk_download(symbols, start_date, end_date, batch_size=10)
        )
        results["steps"].append({"step": "download", "status": "completed", **dl_result})
        logger.info("Step 1/4 complete: %d symbols downloaded", dl_result.get("completed", 0))
    except Exception as exc:
        logger.exception("Step 1/4 failed: historical download")
        results["steps"].append({"step": "download", "status": "failed", "error": str(exc)})

    # ── Step 2: ML readiness (data check + model training) ───────────
    logger.info("Step 2/4: Ensuring ML readiness (data + models)...")
    try:
        ml_result = _asyncio.run(_async_ensure_ml_ready(force=True))
        results["steps"].append({"step": "ml_ready", "status": ml_result.get("status", "unknown")})
        logger.info("Step 2/4 complete: ML readiness %s", ml_result.get("status"))
    except Exception as exc:
        logger.exception("Step 2/4 failed: ML readiness")
        results["steps"].append({"step": "ml_ready", "status": "failed", "error": str(exc)})

    # ── Step 3: Auto-backtest all strategies ──────────────────────────
    # FIX: Call async function directly (no .get() deadlock)
    logger.info("Step 3/4: Running auto-backtest...")
    try:
        from .backtest_tasks import _async_auto_backtest

        bt_result = _asyncio.run(_async_auto_backtest(lookback_days=90))
        results["steps"].append({"step": "backtest", "status": "completed", **(bt_result or {})})
        logger.info("Step 3/4 complete: backtest done")
    except Exception as exc:
        logger.exception("Step 3/4 failed: auto-backtest")
        results["steps"].append({"step": "backtest", "status": "failed", "error": str(exc)})

    # ── Step 4: Autopilot strategy rotation ──────────────────────────
    # FIX: Call async function directly (no .get() deadlock)
    logger.info("Step 4/4: Running autopilot allocation...")
    try:
        from .autopilot_tasks import _autopilot_daily_async

        ap_result = _asyncio.run(_autopilot_daily_async(risk_budget=10_000))
        results["steps"].append({"step": "autopilot", "status": "completed", **(ap_result or {})})
        logger.info("Step 4/4 complete: autopilot done")
    except Exception as exc:
        logger.exception("Step 4/4 failed: autopilot")
        results["steps"].append({"step": "autopilot", "status": "failed", "error": str(exc)})

    # ── Publish cold-start status ────────────────────────────────────
    all_ok = all(s.get("status") == "completed" for s in results["steps"])
    results["status"] = "completed" if all_ok else "partial"
    results["completed_at"] = datetime.now(IST).isoformat()

    try:
        from ..config import WorkerConfig

        redis_client = _get_sync_redis(WorkerConfig().redis_url, db=3)
        redis_client.set(
            "platform:cold_start:result",
            orjson.dumps(results).decode(),
            ex=86400 * 7,  # 7-day TTL
        )
        redis_client.close()
    except Exception:
        pass

    logger.info("cold_start_bootstrap complete: %s", results["status"])
    return results
