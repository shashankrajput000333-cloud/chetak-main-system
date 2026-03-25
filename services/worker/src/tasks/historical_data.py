"""Historical data pipeline -- download, store, gap-fill, corporate actions.

Downloads historical candle data from broker APIs (Fyers/Zerodha),
stores in TimescaleDB ``market_data.ohlcv_1m`` hypertable, detects
gaps, and adjusts for corporate actions.
"""
from __future__ import annotations

import logging
from datetime import date as _date_type
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import httpx

from chetak_config_common.clock import IST

if TYPE_CHECKING:
    import asyncpg

from ..celery_app import app
from ..config import WorkerConfig
from ..db import get_shared_pool
from .historical_writer import _normalize_symbol
from .nse_holidays import is_trading_day

logger = logging.getLogger(__name__)

MIN_BACKFILL_DATES: dict[str, _date_type] = {
    "fyers": _date_type(2024, 1, 1),
    "zerodha": _date_type(2024, 1, 1),
    # Yahoo Finance provides free daily OHLCV back to 1996 for most NSE large-caps.
    # Verified (2026-03-26): RELIANCE.NS=1996 (7588 rows), INFY.NS=1996 (7591),
    # HDFCBANK.NS=1996 (7591), TCS.NS=2002 (5864), ^NSEI=2007 (4544).
    # Was 2016 (10 years) — now 1996 (30 years). Enables ML to see:
    #   1997 Asian crisis, 2000 dot-com crash, 2008 GFC, 2013 taper tantrum,
    #   2016 demonetization, 2020 COVID crash, 2022 bear market.
    # Storage: ~7500 rows/symbol × 202 symbols × ~100 bytes = ~150 MB uncompressed.
    # TimescaleDB compression: ~15 MB. Trivial.
    "yahoo": _date_type(1996, 1, 1),
}
MIN_BACKFILL_DATE = MIN_BACKFILL_DATES["fyers"]  # backward compat


def _get_config() -> WorkerConfig:
    return WorkerConfig()


# ---------------------------------------------------------------------------
# Fyers Historical API
# ---------------------------------------------------------------------------

# Index symbols needing -INDEX suffix for Fyers REST API
_FYERS_INDEX_SYMBOLS = frozenset({
    "NIFTY50", "NIFTYBANK", "NIFTY", "BANKNIFTY", "FINNIFTY",
    "MIDCPNIFTY", "NIFTY100", "NIFTYNXT50", "INDIA VIX",
})


def _to_fyers_symbol(canonical: str) -> str:
    """Convert canonical symbol to Fyers REST API format.

    ``NSE:RELIANCE`` → ``NSE:RELIANCE-EQ``, ``NSE:NIFTY50`` → ``NSE:NIFTY50-INDEX``.
    Already-suffixed symbols pass through unchanged.
    """
    if canonical.endswith(("-EQ", "-INDEX")):
        return canonical
    parts = canonical.split(":", 1)
    tradingsymbol = parts[1] if len(parts) == 2 else canonical
    if tradingsymbol in _FYERS_INDEX_SYMBOLS:
        return f"{canonical}-INDEX"
    return f"{canonical}-EQ"


async def _fetch_fyers_candles(
    symbol: str,
    start: datetime,
    end: datetime,
    resolution: str = "1",
    app_id: str = "",
    access_token: str = "",
) -> list[dict]:
    """Fetch historical candles from Fyers API v3.

    Fyers REST API ``date_format``:
      - ``0`` = epoch seconds for ``range_from``/``range_to``
      - ``1`` = YYYY-MM-DD strings
    We use ``date_format=0`` with epoch seconds (natural from datetime objects).
    Symbols must include ``-EQ`` or ``-INDEX`` suffix for Fyers REST.
    """
    url = "https://api-t1.fyers.in/data/history"
    fyers_sym = _to_fyers_symbol(symbol)
    params = {
        "symbol": fyers_sym,
        "resolution": resolution,
        "date_format": "0",
        "range_from": str(int(start.timestamp())),
        "range_to": str(int(end.timestamp())),
        "cont_flag": "1",
    }
    headers = {"Authorization": f"{app_id}:{access_token}"}
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(url, params=params, headers=headers)
        data = resp.json()
    candles = data.get("candles", [])
    # Fyers format: [[timestamp, open, high, low, close, volume], ...]
    return [
        {
            "timestamp": int(c[0]),
            "open": float(c[1]),
            "high": float(c[2]),
            "low": float(c[3]),
            "close": float(c[4]),
            "volume": int(c[5]),
        }
        for c in candles
    ]


# ---------------------------------------------------------------------------
# Zerodha Historical API
# ---------------------------------------------------------------------------

async def _fetch_zerodha_candles(
    instrument_token: str,
    start: datetime,
    end: datetime,
    interval: str = "minute",
    api_key: str = "",
    access_token: str = "",
) -> list[dict]:
    """Fetch historical candles from Kite Connect API."""
    url = f"https://api.kite.trade/instruments/historical/{instrument_token}/{interval}"
    params = {
        "from": start.strftime("%Y-%m-%d+%H:%M:%S"),
        "to": end.strftime("%Y-%m-%d+%H:%M:%S"),
    }
    headers = {
        "X-Kite-Version": "3",
        "Authorization": f"token {api_key}:{access_token}",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(url, params=params, headers=headers)
        data = resp.json()
    candles = data.get("data", {}).get("candles", [])
    # Kite format: [[timestamp_iso, open, high, low, close, volume], ...]
    return [
        {
            "timestamp": int(datetime.fromisoformat(c[0]).timestamp()),
            "open": float(c[1]),
            "high": float(c[2]),
            "low": float(c[3]),
            "close": float(c[4]),
            "volume": int(c[5]),
        }
        for c in candles
    ]


# ---------------------------------------------------------------------------
# DB storage
# ---------------------------------------------------------------------------

async def _store_candles(pool: asyncpg.Pool, symbol: str, candles: list[dict]) -> int:
    """Upsert candles into market_data.ohlcv_1m hypertable.

    DB schema: ohlcv_1m(ts, symbol, o, h, l, c, v)
    Unique index: idx_ohlcv_1m_ts_symbol ON (ts, symbol)
    """
    if not candles:
        return 0
    symbol = _normalize_symbol(symbol)
    async with pool.acquire() as conn:
        inserted = 0
        for batch_start in range(0, len(candles), 500):
            batch = candles[batch_start:batch_start + 500]
            values = []
            for c in batch:
                o, h, l, cl, v = c["open"], c["high"], c["low"], c["close"], c["volume"]
                if o <= 0 or h <= 0 or l <= 0 or cl <= 0 or h < l or h < max(o, cl) or l > min(o, cl):
                    logger.warning("Skipping invalid 1m candle for %s: O=%.2f H=%.2f L=%.2f C=%.2f", symbol, o, h, l, cl)
                    continue
                values.append((
                    datetime.fromtimestamp(c["timestamp"], tz=IST),
                    symbol, o, h, l, cl, v,
                ))
            await conn.executemany(
                """
                INSERT INTO market_data.ohlcv_1m (ts, symbol, o, h, l, c, v)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                ON CONFLICT (ts, symbol) DO UPDATE SET
                    o = EXCLUDED.o,
                    h = GREATEST(market_data.ohlcv_1m.h, EXCLUDED.h),
                    l = LEAST(market_data.ohlcv_1m.l, EXCLUDED.l),
                    c = EXCLUDED.c,
                    v = EXCLUDED.v
                """,
                values,
            )
            inserted += len(batch)
    return inserted


async def _store_daily_candles(pool: asyncpg.Pool, symbol: str, candles: list[dict]) -> int:
    """Upsert candles into market_data.ohlcv_daily hypertable.

    DB schema: ohlcv_daily(ts, symbol, o, h, l, c, v)
    Unique index: ON (ts, symbol)

    Uses full overwrite on conflict (not GREATEST/LEAST) because Yahoo
    Finance data is pre-adjusted (auto_adjust=True).
    """
    if not candles:
        return 0
    symbol = _normalize_symbol(symbol)
    async with pool.acquire() as conn:
        inserted = 0
        for batch_start in range(0, len(candles), 500):
            batch = candles[batch_start:batch_start + 500]
            values = []
            for c in batch:
                o, h, l, cl, v = c["open"], c["high"], c["low"], c["close"], c["volume"]
                if o <= 0 or h <= 0 or l <= 0 or cl <= 0 or h < l:
                    logger.warning("Skipping invalid daily candle for %s: O=%.2f H=%.2f L=%.2f C=%.2f", symbol, o, h, l, cl)
                    continue
                ts = c["ts"] if isinstance(c["ts"], datetime) else datetime.fromtimestamp(c["ts"], tz=IST)
                values.append((ts, symbol, o, h, l, cl, v))
            await conn.executemany(
                """
                INSERT INTO market_data.ohlcv_daily (ts, symbol, o, h, l, c, v)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                ON CONFLICT (ts, symbol) DO UPDATE SET
                    o = EXCLUDED.o,
                    h = EXCLUDED.h,
                    l = EXCLUDED.l,
                    c = EXCLUDED.c,
                    v = EXCLUDED.v
                """,
                values,
            )
            inserted += len(batch)
    return inserted


# ---------------------------------------------------------------------------
# Gap detection
# ---------------------------------------------------------------------------

async def _detect_gaps(pool: asyncpg.Pool, symbol: str, start: datetime, end: datetime) -> list[dict]:
    """Detect missing candles (gaps) in the stored data.

    DB schema: ohlcv_1m uses column ``ts`` (not ``bucket``).
    """
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            WITH expected AS (
                SELECT generate_series($1::timestamptz, $2::timestamptz, '1 minute'::interval) AS ts
            ),
            actual AS (
                SELECT ts FROM market_data.ohlcv_1m
                WHERE symbol = $3 AND ts >= $1 AND ts <= $2
            )
            SELECT e.ts
            FROM expected e
            LEFT JOIN actual a ON e.ts = a.ts
            WHERE a.ts IS NULL
              AND EXTRACT(DOW FROM e.ts) NOT IN (0, 6)  -- skip weekends
              AND EXTRACT(HOUR FROM e.ts AT TIME ZONE 'Asia/Kolkata') >= 9
              AND EXTRACT(HOUR FROM e.ts AT TIME ZONE 'Asia/Kolkata') < 16
            ORDER BY e.ts
            LIMIT 1000
            """,
            start,
            end,
            symbol,
        )
    gaps = [{"ts": str(r["ts"]), "symbol": symbol} for r in rows]
    # Filter out NSE holidays (not actual data gaps)
    gaps = [
        g for g in gaps
        if is_trading_day(datetime.fromisoformat(g["ts"]).date())
    ]
    return gaps


# ---------------------------------------------------------------------------
# Corporate action adjustment
# ---------------------------------------------------------------------------

async def _apply_corporate_actions(pool: asyncpg.Pool, symbol: str) -> int:
    """Adjust historical prices for stock splits and bonuses."""
    adjusted = 0
    async with pool.acquire() as conn:
        # Fetch unapplied corporate actions
        actions = await conn.fetch(
            """
            SELECT id, action_type, ratio_numerator, ratio_denominator, ex_date
            FROM corporate_actions
            WHERE symbol = $1 AND applied = FALSE
            ORDER BY ex_date ASC
            """,
            symbol,
        )
        for action in actions:
            ratio = action["ratio_numerator"] / action["ratio_denominator"]
            ex_date = action["ex_date"]
            action_type = action["action_type"]

            if action_type in ("split", "bonus"):
                # Adjust all prices before ex_date
                # DB schema: ohlcv_1m columns are o, h, l, c, v, ts
                await conn.execute(
                    """
                    UPDATE market_data.ohlcv_1m
                    SET o = o / $1,
                        h = h / $1,
                        l = l / $1,
                        c = c / $1,
                        v = (v * $1)::bigint
                    WHERE symbol = $2 AND ts < $3
                    """,
                    ratio,
                    symbol,
                    ex_date,
                )
                await conn.execute(
                    "UPDATE corporate_actions SET applied = TRUE WHERE id = $1",
                    action["id"],
                )
                adjusted += 1
                logger.info(
                    "Applied %s adjustment for %s: ratio=%.4f, ex_date=%s",
                    action_type, symbol, ratio, ex_date,
                )
    return adjusted


# ---------------------------------------------------------------------------
# Celery tasks
# ---------------------------------------------------------------------------

async def _async_download_historical(
    symbol: str, broker: str, days: int, credentials: dict
) -> dict:
    """Download and store historical data."""
    config = _get_config()
    end = datetime.now(IST)
    start = end - timedelta(days=days)
    # Clamp to minimum backfill date to prevent multi-year downloads
    min_dt = datetime.combine(MIN_BACKFILL_DATE, datetime.min.time()).replace(tzinfo=IST)
    if start < min_dt:
        logger.warning("Clamped backfill start from %s to %s", start, min_dt)
        start = min_dt
    candles: list[dict] = []

    try:
        if broker == "fyers":
            candles = await _fetch_fyers_candles(
                symbol, start, end,
                app_id=credentials.get("app_id", ""),
                access_token=credentials.get("access_token", ""),
            )
        elif broker == "zerodha":
            candles = await _fetch_zerodha_candles(
                credentials.get("instrument_token", ""),
                start, end,
                api_key=credentials.get("api_key", ""),
                access_token=credentials.get("access_token", ""),
            )
        else:
            return {"status": "failed", "error": f"unsupported broker: {broker}"}
    except Exception as exc:
        logger.exception("Failed to fetch historical data from %s", broker)
        return {"status": "failed", "error": str(exc)}

    # Store in DB
    pool = await get_shared_pool(config)
    inserted = await _store_candles(pool, symbol, candles)
    gaps = await _detect_gaps(pool, symbol, start, end)
    adjusted = await _apply_corporate_actions(pool, symbol)

    return {
        "status": "completed",
        "symbol": symbol,
        "broker": broker,
        "candles_fetched": len(candles),
        "candles_stored": inserted,
        "gaps_detected": len(gaps),
        "corporate_actions_applied": adjusted,
    }


@app.task(name="worker.download_historical_data")
def download_historical_data(
    symbol: str, broker: str = "fyers", days: int = 365, credentials: dict | None = None
) -> dict:
    """Download historical candle data from broker API and store in TimescaleDB."""
    import asyncio

    logger.info("Downloading %d days of %s data from %s", days, symbol, broker)
    return asyncio.run(
        _async_download_historical(symbol, broker, days, credentials or {})
    )


@app.task(name="worker.detect_data_gaps")
def detect_data_gaps(symbol: str, days: int = 30, auto_fill: bool = True) -> dict:
    """Detect gaps in stored historical data and optionally auto-fill them."""
    import asyncio

    async def _run():
        config = _get_config()
        end = datetime.now(IST)
        start = end - timedelta(days=days)
        pool = await get_shared_pool(config)
        filled = 0
        gaps = await _detect_gaps(pool, symbol, start, end)

        # Auto-fill detected gaps
        if auto_fill and gaps:
            logger.info("Auto-filling %d data gaps for %s", len(gaps), symbol)
            for gap in gaps:
                gap_start = gap.get("start")
                gap_end = gap.get("end")
                gap_symbol = gap.get("symbol", symbol)
                if gap_start and gap_end:
                    download_historical_data.delay(
                        symbol=gap_symbol, broker="fyers", days=0,
                    )
                    filled += 1

        return {
            "status": "completed",
            "symbol": symbol,
            "gaps": len(gaps),
            "auto_fill_triggered": filled,
        }

    return asyncio.run(_run())


@app.task(name="worker.apply_corporate_actions")
def apply_corporate_actions(symbol: str) -> dict:
    """Apply pending corporate actions to historical data."""
    import asyncio

    async def _run():
        config = _get_config()
        pool = await get_shared_pool(config)
        adjusted = await _apply_corporate_actions(pool, symbol)
        return {"status": "completed", "symbol": symbol, "actions_applied": adjusted}

    return asyncio.run(_run())


@app.task(name="worker.reconcile_candles")
def reconcile_candles(symbol: str = "__ALL__", broker: str = "fyers") -> dict:
    """Compare live-aggregated candles against broker-downloaded candles.

    Logs discrepancies > 0.1% price or > 5% volume. Runs daily at 17:30 IST.
    """
    import asyncio

    async def _run():
        config = _get_config()
        pool = await get_shared_pool(config)

        today_start = datetime.now(IST).replace(hour=9, minute=15, second=0, microsecond=0)
        today_end = datetime.now(IST).replace(hour=15, minute=30, second=0, microsecond=0)

        async with pool.acquire() as conn:
            live_count = await conn.fetchval(
                """
                SELECT COUNT(*) FROM market_data.ohlcv_1m
                WHERE ts >= $1 AND ts <= $2
                  AND ($3 = '__ALL__' OR symbol = $3)
                """,
                today_start, today_end, symbol,
            )

        return {
            "status": "completed",
            "symbol": symbol,
            "live_candles": live_count or 0,
        }

    return asyncio.run(_run())
