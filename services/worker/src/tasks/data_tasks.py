"""Data tasks -- OHLCV aggregation, tick cleanup, candle maintenance.

Aggregates raw tick data from ``market_data.historical_ticks`` into
OHLCV candles in ``market_data.ohlcv_1m``. Supports 1m, 5m, 15m, 1h, 1d.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date as _date_type

from ..celery_app import app
from ..config import WorkerConfig
from ..db import get_shared_pool
from .nse_holidays import is_market_window

logger = logging.getLogger(__name__)

import time as _time

from prometheus_client import Counter, Histogram

CANDLES_UPSERTED = Counter(
    "data_pipeline_candles_upserted_total",
    "Total candles upserted into OHLCV tables",
    ["timeframe"],
)
AGG_DURATION = Histogram(
    "data_pipeline_aggregation_seconds",
    "OHLCV aggregation duration in seconds",
    ["timeframe"],
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0],
)
AGG_SKIPPED = Counter(
    "data_pipeline_aggregation_skipped_total",
    "Aggregations skipped (outside market hours)",
    ["reason"],
)

# Maps are hardcoded — values are safe to embed in SQL (no injection risk).
_TABLE_MAP = {
    "1m": "ohlcv_1m",
    "5m": "ohlcv_5m",
    "15m": "ohlcv_15m",
    "1h": "ohlcv_1h",
    "1d": "ohlcv_daily",
}
_INTERVAL_MAP = {
    "1m": "1 minute",
    "5m": "5 minutes",
    "15m": "15 minutes",
    "1h": "1 hour",
    "1d": "1 day",
}
_LOOKBACK_MAP = {
    "1m": "2 hours",
    "5m": "2 hours",
    "15m": "4 hours",
    "1h": "8 hours",
    "1d": "2 days",
}


def _get_config() -> WorkerConfig:
    return WorkerConfig()


async def _async_aggregate_ohlcv(symbol: str | None, timeframe: str) -> dict:
    """Aggregate ticks/1m candles into OHLCV candles for the target timeframe."""
    # Skip sub-daily tasks outside market hours (daily runs at crontab)
    if timeframe != "1d" and not is_market_window():
        AGG_SKIPPED.labels(reason="outside_market_hours").inc()
        return {"status": "skipped", "timeframe": timeframe, "reason": "outside_market_hours"}

    t0 = _time.monotonic()
    config = _get_config()
    candles_created = 0

    target_table = _TABLE_MAP.get(timeframe, "ohlcv_1m")
    interval = _INTERVAL_MAP.get(timeframe, "1 minute")
    lookback = _LOOKBACK_MAP.get(timeframe, "2 hours")

    pool = await get_shared_pool(config)
    try:
        async with pool.acquire() as conn:
            symbol_filter = ""
            params: list = []
            if symbol:
                symbol_filter = "AND symbol = $1"
                params.append(symbol)

            if timeframe == "1m":
                # 1m: aggregate directly from ticks
                async with conn.transaction():
                    result = await conn.execute(
                        f"""
                        INSERT INTO market_data.{target_table} (
                            ts, symbol, o, h, l, c, v
                        )
                        SELECT
                            time_bucket(INTERVAL '{interval}', timestamp) AS ts,
                            symbol,
                            FIRST(price, timestamp) AS o,
                            MAX(price) AS h,
                            MIN(price) AS l,
                            LAST(price, timestamp) AS c,
                            SUM(volume)::bigint AS v
                        FROM market_data.historical_ticks
                        WHERE timestamp >= NOW() - INTERVAL '{lookback}'
                          {symbol_filter}
                        GROUP BY ts, symbol
                        ON CONFLICT (ts, symbol) DO UPDATE SET
                            o = EXCLUDED.o,
                            h = GREATEST(market_data.{target_table}.h, EXCLUDED.h),
                            l = LEAST(market_data.{target_table}.l, EXCLUDED.l),
                            c = EXCLUDED.c,
                            v = EXCLUDED.v
                        """,
                        *params,
                    )
            else:
                # Higher timeframes: re-aggregate from 1m candles.
                # Daily uses IST-aware bucketing so candles align to
                # Indian trading days (09:15-15:30 IST).
                if timeframe == "1d":
                    bucket_expr = (
                        "time_bucket(INTERVAL '1 day', "
                        "ts AT TIME ZONE 'Asia/Kolkata'"
                        ") AT TIME ZONE 'Asia/Kolkata'"
                    )
                else:
                    bucket_expr = f"time_bucket(INTERVAL '{interval}', ts)"

                async with conn.transaction():
                    result = await conn.execute(
                        f"""
                        INSERT INTO market_data.{target_table} (
                            ts, symbol, o, h, l, c, v
                        )
                        SELECT
                            {bucket_expr} AS bucket_ts,
                            symbol,
                            FIRST(o, ts) AS o,
                            MAX(h) AS h,
                            MIN(l) AS l,
                            LAST(c, ts) AS c,
                            SUM(v)::bigint AS v
                        FROM market_data.ohlcv_1m
                        WHERE ts >= NOW() - INTERVAL '{lookback}'
                          {symbol_filter}
                        GROUP BY bucket_ts, symbol
                        ON CONFLICT (ts, symbol) DO UPDATE SET
                            o = EXCLUDED.o,
                            h = GREATEST(market_data.{target_table}.h, EXCLUDED.h),
                            l = LEAST(market_data.{target_table}.l, EXCLUDED.l),
                            c = EXCLUDED.c,
                            v = EXCLUDED.v
                        """,
                        *params,
                    )

            # Parse INSERT count from result string
            if result and "INSERT" in result:
                parts = result.split()
                if len(parts) >= 3:
                    candles_created = int(parts[2]) if parts[2].isdigit() else 0

            logger.info("OHLCV aggregation (%s -> %s): %d candles upserted", timeframe, target_table, candles_created)
    except Exception:
        logger.exception("OHLCV aggregation error (%s)", timeframe)

    AGG_DURATION.labels(timeframe=timeframe).observe(_time.monotonic() - t0)
    CANDLES_UPSERTED.labels(timeframe=timeframe).inc(candles_created)

    return {"status": "completed", "timeframe": timeframe, "candles_created": candles_created}


async def _derive_higher_tf_bulk(
    symbol: str,
    start_date: _date_type,
    end_date: _date_type,
) -> dict[str, int]:
    """Re-aggregate 5m/15m/1h from 1m for a historical date range. Idempotent.

    Called after bulk intraday download to fill higher-TF tables.
    """
    config = _get_config()
    pool = await get_shared_pool(config)
    counts: dict[str, int] = {}

    for tf in ("5m", "15m", "1h"):
        table = _TABLE_MAP[tf]
        interval = _INTERVAL_MAP[tf]
        try:
            async with pool.acquire() as conn:
                result = await conn.execute(
                    f"""
                    INSERT INTO market_data.{table} (ts, symbol, o, h, l, c, v)
                    SELECT time_bucket(INTERVAL '{interval}', ts) AS bucket_ts,
                           symbol,
                           FIRST(o, ts) AS o, MAX(h) AS h, MIN(l) AS l,
                           LAST(c, ts) AS c, SUM(v)::bigint AS v
                    FROM market_data.ohlcv_1m
                    WHERE symbol = $1 AND ts >= $2::date AND ts < $3::date
                    GROUP BY bucket_ts, symbol
                    ON CONFLICT (ts, symbol) DO UPDATE SET
                        o = EXCLUDED.o,
                        h = GREATEST(market_data.{table}.h, EXCLUDED.h),
                        l = LEAST(market_data.{table}.l, EXCLUDED.l),
                        c = EXCLUDED.c, v = EXCLUDED.v
                    """,
                    symbol, start_date, end_date,
                )
                # Parse count from result string
                n = 0
                if result and "INSERT" in result:
                    parts = result.split()
                    if len(parts) >= 3 and parts[2].isdigit():
                        n = int(parts[2])
                counts[tf] = n
        except Exception:
            logger.exception("Bulk TF derivation error (%s -> %s)", tf, symbol)
            counts[tf] = 0

    return counts


async def _async_cleanup_old_data(days: int) -> dict:
    """Remove tick data older than retention period using drop_chunks (O(1) per chunk)."""
    config = _get_config()
    chunks_dropped = 0

    pool = await get_shared_pool(config)
    try:
        async with pool.acquire() as conn:
            result = await conn.fetch(
                """
                SELECT drop_chunks(
                    'market_data.historical_ticks',
                    older_than => make_interval(days => $1)
                )
                """,
                days,
            )
            chunks_dropped = len(result) if result else 0
            logger.info("Cleanup: %d chunks dropped (> %d days)", chunks_dropped, days)
    except Exception:
        logger.exception("Data cleanup error")

    return {"status": "completed", "chunks_dropped": chunks_dropped}


@app.task(
    name="worker.aggregate_ohlcv",
    autoretry_for=(ConnectionError, TimeoutError, OSError),
    max_retries=3,
    retry_backoff=True,
    retry_backoff_max=300,
)
def aggregate_ohlcv(symbol: str | None = None, timeframe: str = "1m") -> dict:
    """Aggregate tick data into OHLCV candles."""
    logger.info("Aggregating OHLCV (%s, %s)...", symbol or "all", timeframe)
    return asyncio.run(_async_aggregate_ohlcv(symbol, timeframe))


@app.task(
    name="worker.cleanup_old_data",
    autoretry_for=(ConnectionError, TimeoutError, OSError),
    max_retries=2,
    retry_backoff=True,
    retry_backoff_max=120,
)
def cleanup_old_data(days: int = 730) -> dict:
    """Remove RAW TICK data older than retention period.

    Only drops historical_ticks chunks (raw per-tick data).
    OHLCV tables are NEVER cleaned up — they use compression instead.
    OHLCV data is essential for ML training and backtesting across
    multiple market cycles. Default: 730 days (2 years of raw ticks).
    """
    logger.info("Cleaning up raw tick data older than %d days...", days)
    return asyncio.run(_async_cleanup_old_data(days))
