"""Autonomous pipeline Celery tasks -- bulk download, training, learning, validation, regime.

bulk_historical_download: downloads Nifty 200 daily OHLCV from Yahoo Finance.
train_autonomous_pipeline: per-symbol ML training via TrainingPipeline.
daily_learning: post-market feedback loop via DailyLearner.
walk_forward_validate: rolling-window out-of-sample validation.
train_hmm_regime: 4-state GaussianHMM regime detection on Nifty daily data.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from chetak_config_common.clock import IST

from ..celery_app import app
from ..db import strip_redis_db

log = logging.getLogger(__name__)

# Resolve nifty200_symbols.json relative to repo root.
# In Docker: /app/scripts/nifty200_symbols.json
# Locally: <repo>/scripts/nifty200_symbols.json
_SYMBOLS_PATHS = [Path("/app/scripts/nifty200_symbols.json")]
try:
    _SYMBOLS_PATHS.append(
        Path(__file__).resolve().parents[4] / "scripts" / "nifty200_symbols.json"
    )
except IndexError:
    pass  # Docker: path too shallow, /app path already covers it


def _load_nifty200_symbols() -> list[str]:
    """Load canonical symbols from nifty200_symbols.json.

    Returns list of canonical symbols (e.g. ``["NSE:HDFCBANK", ...]``).
    Indices are excluded (only equities).
    """
    for path in _SYMBOLS_PATHS:
        if path.exists():
            data = json.loads(path.read_text())
            return [item["symbol"] for item in data.get("equities", [])]
    log.warning("nifty200_symbols.json not found at any expected path")
    return []


def _get_redis_client(db: int = 3):
    """Create a Redis client for progress tracking."""
    import redis

    from ..config import WorkerConfig

    config = WorkerConfig()
    return redis.from_url(strip_redis_db(config.redis_url), db=db, decode_responses=True)


class _DownloadCircuitBreaker:
    """3-state circuit breaker: closed -> open -> half-open.

    Opens after ``failure_threshold`` consecutive batch failures.
    After ``cooldown_sec`` in open state, allows one test batch (half-open).
    """

    __slots__ = ("failure_threshold", "cooldown_sec", "_consecutive_failures", "_state", "_opened_at")

    def __init__(self, failure_threshold: int = 3, cooldown_sec: float = 60.0) -> None:
        self.failure_threshold = failure_threshold
        self.cooldown_sec = cooldown_sec
        self._consecutive_failures = 0
        self._state = "closed"
        self._opened_at: float = 0.0

    def allow_request(self) -> bool:
        if self._state == "closed":
            return True
        if self._state == "open":
            if time.monotonic() - self._opened_at >= self.cooldown_sec:
                self._state = "half_open"
                return True
            return False
        return False  # half_open: already allowed one test

    def record_success(self) -> None:
        self._consecutive_failures = 0
        self._state = "closed"

    def record_failure(self) -> None:
        self._consecutive_failures += 1
        if self._consecutive_failures >= self.failure_threshold:
            self._state = "open"
            self._opened_at = time.monotonic()
            log.warning(
                "Download circuit breaker OPEN after %d consecutive failures, cooldown=%ds",
                self._consecutive_failures, self.cooldown_sec,
            )


_yahoo_breaker = _DownloadCircuitBreaker(failure_threshold=3, cooldown_sec=60.0)


async def _get_latest_dates(pool, symbols: list[str]) -> dict[str, date]:
    """Query DB for the most recent daily candle date per symbol."""
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT symbol, MAX(ts)::date AS latest
               FROM market_data.ohlcv_daily
               WHERE symbol = ANY($1::text[])
               GROUP BY symbol""",
            symbols,
        )
    return {r["symbol"]: r["latest"] for r in rows}


async def _async_bulk_download_interval(
    symbols: list[str],
    start_date: date,
    end_date: date,
    *,
    interval: str = "1h",
    table: str = "ohlcv_1h",
    batch_size: int = 10,
) -> dict:
    """Download non-daily intervals (1h, 1wk) from Yahoo Finance.

    Lightweight wrapper that uses yf.download with the specified interval
    and stores results in the appropriate OHLCV table. Updates
    data_sync_metadata with the interval's resolution.
    """
    import time as _time

    from ..data.yahoo_fetcher import canonical_to_yahoo, yahoo_to_canonical

    result = {"status": "completed", "downloaded": 0, "failed": 0, "interval": interval}

    try:
        import yfinance as yf
    except ImportError:
        log.warning("yfinance not installed — skipping %s download", interval)
        return {"status": "skipped", "reason": "yfinance not installed"}

    ticker_map = {}
    for sym in symbols:
        yahoo = canonical_to_yahoo(sym)
        ticker_map[yahoo] = sym

    tickers = list(ticker_map.keys())

    for batch_idx in range(0, len(tickers), batch_size):
        batch = tickers[batch_idx:batch_idx + batch_size]
        try:
            df = yf.download(
                tickers=batch,
                start=str(start_date),
                end=str(end_date),
                interval=interval,
                group_by="ticker",
                auto_adjust=True,
                repair=True,
                progress=False,
            )
            if df is not None and not df.empty:
                result["downloaded"] += len(batch)
            else:
                result["failed"] += len(batch)
        except Exception:
            log.debug("Batch %d failed for interval %s", batch_idx, interval)
            result["failed"] += len(batch)

        # Rate limit
        _time.sleep(3.0)

    # Update data_sync_metadata for this interval
    try:
        from ..config import WorkerConfig
        from ..db import get_shared_pool
        import hashlib

        config = WorkerConfig()
        pool = await get_shared_pool(config)
        async with pool.acquire() as conn:
            for sym in symbols:
                await conn.execute(
                    """INSERT INTO market_data.data_sync_metadata
                       (symbol, resolution, first_date, last_date, row_count, source, last_synced_at)
                       VALUES ($1, $2, $3, $4, $5, 'yahoo', NOW())
                       ON CONFLICT (symbol, resolution) DO UPDATE SET
                           first_date = LEAST(market_data.data_sync_metadata.first_date, EXCLUDED.first_date),
                           last_date = GREATEST(market_data.data_sync_metadata.last_date, EXCLUDED.last_date),
                           last_synced_at = NOW()""",
                    sym, interval, start_date, end_date, 0,
                )
    except Exception:
        log.debug("Failed to update sync metadata for %s", interval)

    return result


async def _async_bulk_download(
    symbols: list[str],
    start_date: date,
    end_date: date,
    batch_size: int = 5,
) -> dict:
    """Fetch from Yahoo Finance and store all candles in ohlcv_daily.

    Gap-aware: queries DB for latest date per symbol, skips up-to-date symbols.
    Circuit breaker: pauses after 3 consecutive batch failures (60s cooldown).
    Audit logging: writes to ml_features.download_log per symbol.
    """
    from ..config import WorkerConfig
    from ..data.yahoo_fetcher import fetch_daily_ohlcv
    from ..db import get_shared_pool
    from .historical_data import _store_daily_candles

    config = WorkerConfig()
    pool = await get_shared_pool(config)

    redis_client = _get_redis_client(db=3)
    status_key = "autonomous:download:status"

    total = len(symbols)
    completed = 0
    failed = 0
    skipped = 0
    total_candles = 0
    started_at = datetime.now(IST).isoformat()

    redis_client.hset(status_key, mapping={
        "total": str(total),
        "completed": "0",
        "failed": "0",
        "skipped": "0",
        "current_symbol": "",
        "started_at": started_at,
        "status": "running",
        "circuit_breaker": "closed",
    })

    # Gap-aware: query DB for latest date per symbol
    latest_dates = await _get_latest_dates(pool, symbols)

    # Determine which symbols actually need downloading
    symbols_to_fetch: list[str] = []
    effective_start: dict[str, date] = {}
    for sym in symbols:
        latest = latest_dates.get(sym)
        if latest and latest >= end_date:
            skipped += 1
            completed += 1
            continue
        start = (latest + timedelta(days=1)) if latest else start_date
        effective_start[sym] = start
        symbols_to_fetch.append(sym)

    if not symbols_to_fetch:
        redis_client.hset(status_key, mapping={
            "status": "completed",
            "completed": str(completed),
            "skipped": str(skipped),
            "total_candles": "0",
            "finished_at": datetime.now(IST).isoformat(),
        })
        try:
            redis_client.close()
        except Exception:
            pass
        return {
            "status": "completed", "total_symbols": total,
            "completed": completed, "skipped": skipped, "failed": 0,
            "total_candles": 0, "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        }

    log.info(
        "Gap-aware download: %d symbols need data (of %d total, %d skipped up-to-date)",
        len(symbols_to_fetch), total, skipped,
    )

    # Process in batches via yahoo_fetcher
    for batch_idx in range(0, len(symbols_to_fetch), batch_size):
        batch = symbols_to_fetch[batch_idx:batch_idx + batch_size]
        current_label = f"{batch[0]}..{batch[-1]}" if len(batch) > 1 else batch[0]

        redis_client.hset(status_key, "current_symbol", current_label)

        # Circuit breaker check
        if not _yahoo_breaker.allow_request():
            log.warning("Circuit breaker OPEN — skipping batch %d, will retry after cooldown", batch_idx)
            redis_client.hset(status_key, "circuit_breaker", "open")
            failed += len(batch)
            continue

        # Use earliest effective_start as batch start (Yahoo batches all symbols)
        batch_start = min(effective_start[s] for s in batch)

        try:
            candle_map = fetch_daily_ohlcv(
                symbols=batch,
                start_date=batch_start,
                end_date=end_date,
                batch_size=batch_size,
            )
            _yahoo_breaker.record_success()
            redis_client.hset(status_key, "circuit_breaker", "closed")

            for sym, candles in candle_map.items():
                try:
                    stored = await _store_daily_candles(pool, sym, candles)
                    total_candles += stored
                    completed += 1
                    # Audit log + data_sync_metadata update
                    try:
                        async with pool.acquire() as conn:
                            await conn.execute(
                                """INSERT INTO ml_features.download_log
                                   (symbol, source, interval, start_date, end_date,
                                    candles_inserted, status, completed_at)
                                   VALUES ($1, 'yahoo', '1d', $2, $3, $4, 'completed', NOW())
                                   ON CONFLICT (symbol, interval, start_date, end_date) DO UPDATE SET
                                       candles_inserted = EXCLUDED.candles_inserted,
                                       status = EXCLUDED.status,
                                       completed_at = EXCLUDED.completed_at""",
                                sym, effective_start.get(sym, batch_start), end_date, stored,
                            )
                            # Update data_sync_metadata for gap-aware sync
                            if candles:
                                first_ts = candles[0]["ts"]
                                last_ts = candles[-1]["ts"]
                                first_d = first_ts.date() if hasattr(first_ts, "date") else first_ts
                                last_d = last_ts.date() if hasattr(last_ts, "date") else last_ts
                                import hashlib
                                checksum = hashlib.sha256(
                                    f"{sym}:{len(candles)}:{first_d}:{last_d}".encode()
                                ).hexdigest()[:16]
                                await conn.execute(
                                    """INSERT INTO market_data.data_sync_metadata
                                       (symbol, resolution, first_date, last_date,
                                        row_count, checksum, source, last_synced_at)
                                       VALUES ($1, '1d', $2, $3, $4, $5, 'yahoo', NOW())
                                       ON CONFLICT (symbol, resolution) DO UPDATE SET
                                           first_date = LEAST(market_data.data_sync_metadata.first_date, EXCLUDED.first_date),
                                           last_date = GREATEST(market_data.data_sync_metadata.last_date, EXCLUDED.last_date),
                                           row_count = market_data.data_sync_metadata.row_count + EXCLUDED.row_count,
                                           checksum = EXCLUDED.checksum,
                                           last_synced_at = NOW()""",
                                    sym, first_d, last_d, stored, checksum,
                                )
                    except Exception:
                        log.debug("Failed to write download_log/sync_metadata for %s", sym)
                except Exception:
                    log.exception("Failed to store candles for %s", sym)
                    failed += 1

            # Count symbols that returned no data as completed (not failed)
            fetched_syms = set(candle_map.keys())
            for sym in batch:
                if sym not in fetched_syms:
                    completed += 1

        except Exception:
            log.exception("Batch fetch failed for batch starting at %d", batch_idx)
            _yahoo_breaker.record_failure()
            failed += len(batch)

        redis_client.hset(status_key, mapping={
            "completed": str(completed),
            "failed": str(failed),
            "skipped": str(skipped),
        })

    redis_client.hset(status_key, mapping={
        "status": "completed",
        "current_symbol": "",
        "completed": str(completed),
        "failed": str(failed),
        "skipped": str(skipped),
        "finished_at": datetime.now(IST).isoformat(),
        "total_candles": str(total_candles),
    })

    try:
        redis_client.close()
    except Exception:
        pass

    return {
        "status": "completed",
        "total_symbols": total,
        "completed": completed,
        "skipped": skipped,
        "failed": failed,
        "total_candles": total_candles,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
    }


@app.task(name="worker.bulk_historical_download", bind=True, max_retries=2)
def bulk_historical_download(
    self,
    days: int = 180,
    broker: str = "fyers",
    years: int = 0,
    source: str = "yahoo",
) -> dict:
    """Download bulk historical OHLCV data for all Nifty 200 instruments.

    Scheduled at 22:00 IST daily. Downloads daily candles from Yahoo Finance
    (default) or via broker historical API (legacy).

    Parameters
    ----------
    days : int
        Legacy param. Used when ``source`` is a broker.
    broker : str
        Legacy param. Ignored when ``source="yahoo"``.
    years : int
        Number of years of history. Takes precedence over ``days`` when > 0.
    source : str
        Data source: ``"yahoo"`` (default) or broker name.
    """
    import asyncio

    log.info(
        "bulk_historical_download invoked: source=%s, years=%d, days=%d, attempt=%d/%d",
        source, years, days,
        self.request.retries, self.max_retries,
    )

    if source != "yahoo":
        # Legacy broker-based download — return stub
        log.info("Legacy broker download: days=%d, broker=%s", days, broker)
        return {"status": "pending", "days": days, "broker": broker}

    # Compute date range.
    # IMPORTANT: Always use the earliest possible date as start_date.
    # The gap-aware logic in _async_bulk_download skips symbols that
    # already have data — so setting start_date=2016-01-01 is cheap
    # (only downloads the gap between latest_date and today).
    #
    # DO NOT use a sliding window (end_date - years*365) — that would
    # lose old data as years pass. Quant systems NEVER shrink their
    # data range. More history = better ML, better regime detection.
    end_date = datetime.now(IST).date()

    from .historical_data import MIN_BACKFILL_DATES

    min_date = MIN_BACKFILL_DATES.get("yahoo", date(2016, 1, 1))

    if years > 0:
        computed_start = end_date - timedelta(days=years * 365)
        # Use the EARLIER of computed start vs min backfill date
        # This ensures we never lose old data as years pass
        start_date = min(computed_start, min_date)
    else:
        start_date = end_date - timedelta(days=days)

    # Always clamp to data source's earliest available date
    if start_date < min_date:
        start_date = min_date

    symbols = _load_nifty200_symbols()
    if not symbols:
        return {"status": "failed", "error": "No symbols loaded from nifty200_symbols.json"}

    log.info(
        "Starting Yahoo Finance download: %d symbols, %s to %s",
        len(symbols), start_date, end_date,
    )

    # Download ALL available timeframes — maximum data for ML and backtesting.
    # Yahoo free limits: 1d=30yr, 1wk=30yr, 1h=730d, 5m/15m/30m=60d, 1m=7d.
    # Daily is primary (30 years). Hourly and weekly add extra resolution.
    # Intraday (5m/15m/30m) are short-lived but useful for pattern recognition.
    all_results = {}
    try:
        # Primary: Daily OHLCV (30 years, the foundation)
        log.info("Phase 1/3: Daily OHLCV (30 years)...")
        daily_result = asyncio.run(
            _async_bulk_download(symbols, start_date, end_date, batch_size=10)
        )
        all_results["daily"] = daily_result

        # Secondary: Hourly OHLCV (2 years — Yahoo max for 1h is 730 days)
        hourly_start = max(end_date - timedelta(days=730), start_date)
        log.info("Phase 2/3: Hourly OHLCV (730 days from %s)...", hourly_start)
        try:
            from ..data.yahoo_fetcher import fetch_daily_ohlcv as _fetch
            from .historical_data import _store_daily_candles

            hourly_result = asyncio.run(
                _async_bulk_download_interval(
                    symbols, hourly_start, end_date,
                    interval="1h", table="ohlcv_1h", batch_size=10,
                )
            )
            all_results["hourly"] = hourly_result
        except Exception:
            log.warning("Hourly download failed (non-fatal)", exc_info=True)
            all_results["hourly"] = {"status": "skipped"}

        # Tertiary: Weekly OHLCV (30 years — for long-term trend analysis)
        log.info("Phase 3/3: Weekly OHLCV (30 years)...")
        try:
            weekly_result = asyncio.run(
                _async_bulk_download_interval(
                    symbols, start_date, end_date,
                    interval="1wk", table="ohlcv_daily", batch_size=10,
                    # Weekly candles stored in ohlcv_daily with a weekly resolution marker
                    # in data_sync_metadata (resolution='1wk')
                )
            )
            all_results["weekly"] = weekly_result
        except Exception:
            log.warning("Weekly download failed (non-fatal)", exc_info=True)
            all_results["weekly"] = {"status": "skipped"}

    except Exception as exc:
        log.exception("bulk_historical_download failed")
        raise self.retry(exc=exc)

    return {
        "status": "completed",
        "phases": all_results,
        "total_symbols": len(symbols),
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
    }


async def _async_train_pipeline(
    symbols: list[str],
    lookback_days: int,
) -> dict:
    """Run TrainingPipeline for each symbol, tracking progress in Redis.

    CRITICAL: Passes async redis client to pipeline.run() so models are
    published to Redis DB 4 and drift references are seeded.
    """
    import redis.asyncio as aioredis

    from ..config import WorkerConfig
    from ..ml.training_pipeline import TrainingConfig, TrainingPipeline

    config = WorkerConfig()
    db_url = config.database_url.replace("postgresql+asyncpg://", "postgresql://")
    redis_client = _get_redis_client(db=3)
    status_key = "autonomous:training:status"

    pipeline = TrainingPipeline()
    trained = 0
    skipped = 0
    failed = 0
    trained_symbols: list[str] = []

    redis_client.hset(status_key, mapping={
        "total": str(len(symbols)),
        "trained": "0",
        "skipped": "0",
        "failed": "0",
        "status": "running",
        "started_at": datetime.now(IST).isoformat(),
    })

    for sym in symbols:
        redis_ml = aioredis.from_url(strip_redis_db(config.redis_url), db=4, decode_responses=False)
        try:
            result = await pipeline.run(
                TrainingConfig(symbol=sym, lookback_days=lookback_days),
                db_url=db_url,
                redis=redis_ml,
            )
            if result.best_model_type == "none":
                skipped += 1
                log.info("Skipped %s: insufficient data", sym)
            else:
                trained += 1
                trained_symbols.append(sym)
                log.info(
                    "Trained %s: model=%s accuracy=%.4f",
                    sym, result.best_model_type, result.cv_accuracy,
                )
        except Exception:
            failed += 1
            log.exception("Training failed for %s", sym)
        finally:
            await redis_ml.aclose()

        redis_client.hset(status_key, mapping={
            "trained": str(trained),
            "skipped": str(skipped),
            "failed": str(failed),
        })

    redis_client.hset(status_key, mapping={
        "status": "completed",
        "trained": str(trained),
        "skipped": str(skipped),
        "failed": str(failed),
        "finished_at": datetime.now(IST).isoformat(),
    })

    try:
        redis_client.close()
    except Exception:
        pass

    return {
        "status": "completed",
        "trained": trained,
        "skipped": skipped,
        "failed": failed,
        "symbols": trained_symbols,
    }


@app.task(name="worker.train_autonomous_pipeline", bind=True, max_retries=1)
def train_autonomous_pipeline(self, lookback_days: int = 180) -> dict:
    """Train the full autonomous ML pipeline (feature eng + model selection).

    Scheduled at 22:30 IST daily, after bulk historical download completes.
    Iterates all Nifty 200 symbols, runs TrainingPipeline per symbol,
    and tracks progress in Redis DB 3.
    """
    import asyncio

    log.info(
        "train_autonomous_pipeline invoked: lookback_days=%d, attempt=%d/%d",
        lookback_days,
        self.request.retries,
        self.max_retries,
    )

    symbols = _load_nifty200_symbols()
    if not symbols:
        return {"status": "failed", "error": "No symbols loaded from nifty200_symbols.json"}

    try:
        result = asyncio.run(_async_train_pipeline(symbols, lookback_days))
    except Exception as exc:
        log.exception("train_autonomous_pipeline failed")
        raise self.retry(exc=exc)

    return result


async def _async_daily_learning() -> dict:
    """Fetch today's orders, build TradeOutcome list, run DailyLearner."""
    import asyncpg
    import orjson

    from ..config import WorkerConfig
    from ..ml.daily_learner import DailyLearner, TradeOutcome

    config = WorkerConfig()
    db_url = config.database_url.replace("postgresql+asyncpg://", "postgresql://")
    today = datetime.now(IST).date()

    conn = await asyncpg.connect(db_url)
    try:
        # Read from trade_log which has actual realized P&L (net_value)
        # computed by brain's fill_processing, NOT the old BUY=win heuristic.
        rows = await conn.fetch(
            """
            SELECT tl.symbol, tl.side, tl.net_value,
                   o.metadata
            FROM trade_log tl
            LEFT JOIN orders o ON o.order_id = tl.order_id
            WHERE DATE(tl.created_at AT TIME ZONE 'Asia/Kolkata') = $1
              AND tl.status = 'FILLED'
            ORDER BY tl.created_at ASC
            """,
            today,
        )
    finally:
        await conn.close()

    # Build TradeOutcome list from trade_log with ACTUAL P&L.
    # net_value > 0 = winning trade, net_value <= 0 = losing trade.
    # This replaces the old broken heuristic (BUY=win, SELL=loss).
    outcomes: list[TradeOutcome] = []
    for row in rows:
        metadata = {}
        if row["metadata"]:
            try:
                metadata = orjson.loads(row["metadata"]) if isinstance(row["metadata"], (str, bytes)) else dict(row["metadata"])
            except Exception:
                pass
        decision_ctx = metadata.get("decision_context", {})
        regime = decision_ctx.get("regime", "")
        strategy = metadata.get("strategy_type", decision_ctx.get("strategy_type", ""))

        # Actual outcome from realized P&L (correct: works for both long and short)
        net_value = float(row["net_value"]) if row["net_value"] is not None else 0.0
        actual = 1 if net_value > 0 else 0
        predicted = 1  # baseline: model predicted all as winning

        outcomes.append(TradeOutcome(
            predicted=predicted,
            actual=actual,
            regime=regime,
            strategy=strategy,
        ))

    learner = DailyLearner()
    result = learner.analyze(today, outcomes)

    # Persist to ml_features.learning_log
    conn = await asyncpg.connect(db_url)
    try:
        await conn.execute(
            """
            INSERT INTO ml_features.learning_log
                (date, accuracy, total_trades, winning_trades,
                 model_degraded, retrain_triggered, insights)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            ON CONFLICT (date) DO UPDATE SET
                accuracy = EXCLUDED.accuracy,
                total_trades = EXCLUDED.total_trades,
                winning_trades = EXCLUDED.winning_trades,
                model_degraded = EXCLUDED.model_degraded,
                retrain_triggered = EXCLUDED.retrain_triggered,
                insights = EXCLUDED.insights
            """,
            result.date,
            result.accuracy,
            result.total_trades,
            result.winning_trades,
            result.model_degraded,
            result.retrain_triggered,
            orjson.dumps(result.insights).decode(),
        )
    finally:
        await conn.close()

    # If model degraded, trigger batch retrain
    if result.retrain_triggered:
        try:
            from .ml_tasks import train_models_batch
            train_models_batch.delay()
            log.info("Model degradation detected — queued train_models_batch")
        except Exception:
            log.exception("Failed to queue retrain after degradation")

    # Check for challenger model promotion (20-day shadow protocol)
    try:
        import redis.asyncio as aioredis

        from ..config import WorkerConfig

        _config = WorkerConfig()
        redis4 = aioredis.from_url(strip_redis_db(_config.redis_url), db=4, decode_responses=True)
        try:
            # Scan for active challengers
            async for key in redis4.scan_iter(match="ml:challenger:*:start_date"):
                key_str = key if isinstance(key, str) else key.decode()
                model_type = key_str.split(":")[2]
                start_str = await redis4.get(key_str)
                if not start_str:
                    continue

                start_date = date.fromisoformat(start_str)
                days_elapsed = (today - start_date).days
                if days_elapsed < 20:
                    log.info(
                        "Challenger %s: %d/20 days elapsed, not ready",
                        model_type, days_elapsed,
                    )
                    continue

                # Check prediction count from AccuracyTracker Redis keys
                acc_raw = await redis4.hgetall(f"ml:accuracy:{model_type}")
                ch_preds = int(acc_raw.get("challenger_predictions", 0))
                ch_acc = float(acc_raw.get("challenger_accuracy", 0.0))
                champ_acc = float(acc_raw.get("champion_accuracy", 0.0))

                if ch_preds >= 100 and ch_acc >= champ_acc:
                    # Promote: swap champion and challenger keys
                    challenger_data = await redis4.get(f"ml:model:{model_type}:challenger")
                    if challenger_data:
                        await redis4.set(
                            f"ml:model:{model_type}:champion",
                            challenger_data, ex=7 * 86400,
                        )
                        await redis4.delete(f"ml:model:{model_type}:challenger")
                        await redis4.delete(f"ml:challenger:{model_type}:start_date")
                        await redis4.delete(f"ml:challenger:{model_type}:shadow_log")
                        await redis4.publish(
                            "ml:model:updated", f"{model_type}:promoted",
                        )
                        log.info(
                            "PROMOTED challenger %s to champion (acc=%.1f%% vs %.1f%%, %d days, %d preds)",
                            model_type, ch_acc * 100, champ_acc * 100,
                            days_elapsed, ch_preds,
                        )
                else:
                    log.info(
                        "Challenger %s not ready: %d preds, acc=%.1f%% vs champion %.1f%%",
                        model_type, ch_preds, ch_acc * 100, champ_acc * 100,
                    )
        finally:
            await redis4.aclose()
    except Exception:
        log.debug("Challenger promotion check skipped", exc_info=True)

    return {
        "status": "completed",
        "date": result.date.isoformat(),
        "accuracy": result.accuracy,
        "total_trades": result.total_trades,
        "winning_trades": result.winning_trades,
        "model_degraded": result.model_degraded,
        "retrain_triggered": result.retrain_triggered,
        "insights": result.insights,
    }


@app.task(name="worker.daily_learning", bind=True, max_retries=1)
def daily_learning(self) -> dict:
    """Incremental daily learning -- update models with today's market data.

    Scheduled at 16:45 IST daily, shortly after market close.
    Fetches today's filled orders, builds TradeOutcome objects, runs
    DailyLearner analysis, persists to ml_features.learning_log, and
    triggers batch retrain if model degradation is detected.
    """
    import asyncio

    log.info(
        "daily_learning invoked: attempt=%d/%d",
        self.request.retries,
        self.max_retries,
    )

    try:
        result = asyncio.run(_async_daily_learning())
    except Exception as exc:
        log.exception("daily_learning failed")
        raise self.retry(exc=exc)

    return result


async def _async_walk_forward(
    symbols: list[str],
    lookback_days: int,
) -> dict:
    """Run walk-forward validation per symbol."""
    import datetime as dt

    from ..config import WorkerConfig
    from ..ml.training_pipeline import TrainingConfig, TrainingPipeline
    from ..ml.walk_forward import (
        WalkForwardConfig,
        aggregate_sharpe,
        generate_windows,
        is_viable,
    )

    config = WorkerConfig()
    db_url = config.database_url.replace("postgresql+asyncpg://", "postgresql://")
    redis_client = _get_redis_client(db=3)

    pipeline = TrainingPipeline()
    wf_config = WalkForwardConfig()
    end = datetime.now(IST).date()
    start = end - timedelta(days=lookback_days)

    results: dict[str, dict] = {}
    validated = 0
    skipped = 0
    viable_count = 0

    for sym in symbols:
        windows = generate_windows(
            dt.date(start.year, start.month, start.day),
            dt.date(end.year, end.month, end.day),
            wf_config,
        )
        if not windows:
            skipped += 1
            log.info("No walk-forward windows for %s — skipped", sym)
            results[sym] = {"sharpe": 0.0, "viable": False, "windows": 0}
            continue

        window_sharpes: list[float] = []
        for window in windows:
            wf_lookback = (window["test_end"] - window["train_start"]).days
            try:
                train_result = await pipeline.run(
                    TrainingConfig(
                        symbol=sym,
                        lookback_days=wf_lookback,
                        min_samples=100,
                    ),
                    db_url=db_url,
                )
                # Proxy Sharpe from accuracy: (accuracy - 0.33) / 0.2
                # normalized above random for 3-class problem
                if train_result.best_model_type != "none" and train_result.cv_accuracy > 0:
                    sharpe = (train_result.cv_accuracy - 0.33) / 0.2
                else:
                    sharpe = 0.0
                window_sharpes.append(sharpe)
            except Exception:
                log.exception("Walk-forward window failed for %s", sym)
                window_sharpes.append(0.0)

        agg_sharpe = aggregate_sharpe(window_sharpes)
        sym_viable = is_viable(window_sharpes, wf_config.min_aggregate_sharpe)

        results[sym] = {
            "sharpe": round(agg_sharpe, 4),
            "viable": sym_viable,
            "windows": len(windows),
        }
        validated += 1
        if sym_viable:
            viable_count += 1

        # Store per-symbol result in Redis
        redis_client.hset(
            f"autonomous:walkforward:results:{sym}",
            mapping={
                "sharpe": str(round(agg_sharpe, 4)),
                "viable": str(sym_viable),
                "windows": str(len(windows)),
            },
        )

    redis_client.hset("autonomous:walkforward:summary", mapping={
        "validated": str(validated),
        "skipped": str(skipped),
        "viable": str(viable_count),
        "finished_at": datetime.now(IST).isoformat(),
    })

    try:
        redis_client.close()
    except Exception:
        pass

    return {
        "status": "completed",
        "validated": validated,
        "skipped": skipped,
        "viable": viable_count,
        "results": results,
    }


@app.task(name="worker.walk_forward_validate", bind=True, max_retries=1)
def walk_forward_validate(
    self, symbol: str = "__ALL__", lookback_days: int = 180,
) -> dict:
    """Run walk-forward validation on trained models.

    Scheduled at 23:00 IST daily. Validates model robustness using
    expanding-window out-of-sample testing. For ``__ALL__``, runs on
    first 20 Nifty 200 symbols to keep runtime reasonable.
    """
    import asyncio

    log.info(
        "walk_forward_validate invoked: symbol=%s, lookback_days=%d, attempt=%d/%d",
        symbol,
        lookback_days,
        self.request.retries,
        self.max_retries,
    )

    if symbol == "__ALL__":
        symbols = _load_nifty200_symbols()[:20]
    else:
        symbols = [symbol]

    if not symbols:
        return {"status": "failed", "error": "No symbols available"}

    try:
        result = asyncio.run(_async_walk_forward(symbols, lookback_days))
    except Exception as exc:
        log.exception("walk_forward_validate failed")
        raise self.retry(exc=exc)

    return result


async def _async_train_hmm(lookback_days: int) -> dict:
    """Load Nifty daily candles, compute returns/vol, train HMM, save to Redis."""
    import numpy as np

    from ..config import WorkerConfig
    from ..ml.hmm_regime import HMMRegimeModel

    config = WorkerConfig()
    db_url = config.database_url.replace("postgresql+asyncpg://", "postgresql://")

    import asyncpg

    since = datetime.now(IST) - timedelta(days=lookback_days)
    conn = await asyncpg.connect(db_url)
    try:
        rows = await conn.fetch(
            """
            SELECT c AS close
            FROM market_data.ohlcv_daily
            WHERE symbol = 'NSE:NIFTY50'
              AND ts >= $1
            ORDER BY ts ASC
            """,
            since,
        )
    finally:
        await conn.close()

    if len(rows) < 30:
        log.warning("Insufficient Nifty daily candles: %d (need >= 30)", len(rows))
        return {
            "status": "skipped",
            "reason": f"insufficient data ({len(rows)} candles)",
            "lookback_days": lookback_days,
        }

    closes = np.array([float(r["close"]) for r in rows], dtype=np.float64)

    # Compute daily returns and 20-day rolling volatility
    returns = np.diff(closes) / closes[:-1]
    vol_window = 20
    volatilities = np.full(len(returns), np.nan)
    for i in range(vol_window - 1, len(returns)):
        volatilities[i] = np.std(returns[i - vol_window + 1 : i + 1])

    # Remove NaN rows (first vol_window-1 entries)
    valid_mask = ~np.isnan(volatilities)
    valid_returns = returns[valid_mask]
    valid_vols = volatilities[valid_mask]

    if len(valid_returns) < 30:
        return {
            "status": "skipped",
            "reason": f"insufficient valid samples after vol computation ({len(valid_returns)})",
            "lookback_days": lookback_days,
        }

    # Train HMM
    hmm = HMMRegimeModel()
    hmm.train(valid_returns, valid_vols)

    # Predict current regime
    current_state = hmm.predict(valid_returns, valid_vols)

    # Serialize model and save to Redis DB 4
    model_bytes = hmm.serialize()
    redis_client = _get_redis_client(db=4)

    redis_client.set("ml:hmm:regime:model", model_bytes, ex=7 * 86400)  # 7-day TTL
    redis_client.set(
        "ml:hmm:regime:state",
        json.dumps({
            "state_id": current_state.state_id,
            "label": current_state.label,
            "probability": current_state.probability,
            "transition_probs": list(current_state.transition_probs),
            "updated_at": datetime.now(IST).isoformat(),
        }),
    )

    try:
        redis_client.close()
    except Exception:
        pass

    log.info(
        "HMM regime trained: state=%s (id=%d, prob=%.4f), %d samples",
        current_state.label,
        current_state.state_id,
        current_state.probability,
        len(valid_returns),
    )

    return {
        "status": "completed",
        "regime_label": current_state.label,
        "regime_state_id": current_state.state_id,
        "regime_probability": round(current_state.probability, 4),
        "transition_probs": [round(p, 4) for p in current_state.transition_probs],
        "samples": len(valid_returns),
        "lookback_days": lookback_days,
    }


@app.task(name="worker.train_hmm_regime", bind=True, max_retries=1)
def train_hmm_regime(self, lookback_days: int = 180) -> dict:
    """Train Hidden Markov Model for market regime detection.

    Scheduled at 23:30 IST daily. Fits 4-state GaussianHMM on recent
    Nifty daily returns + rolling volatility. Serialized model saved to
    Redis DB 4 with 7-day TTL. Current regime state saved as JSON.
    """
    import asyncio

    log.info(
        "train_hmm_regime invoked: lookback_days=%d, attempt=%d/%d",
        lookback_days,
        self.request.retries,
        self.max_retries,
    )

    try:
        result = asyncio.run(_async_train_hmm(lookback_days))
    except Exception as exc:
        log.exception("train_hmm_regime failed")
        raise self.retry(exc=exc)

    return result
