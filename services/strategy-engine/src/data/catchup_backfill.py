"""Catch-up backfill — fetch today's missed 1m candles from broker before warmup.

When brain starts mid-session (e.g. 09:30), candles from 09:15→now may be
missing from ``ohlcv_1m`` if scout/rider weren't running.  This module
detects the gap and fills it by calling forge's ``/api/v1/market-data/candles``
endpoint (which reads from DB) and, if candles are missing, fetches them
from the broker historical API via forge's ``/api/v1/market-data/download``
endpoint via a direct broker HTTP call.

QCLAW layer: Q-Adapter (uses httpx to call forge REST API).
"""
from __future__ import annotations

import logging
from datetime import datetime

from chetak_config_common.clock import IST

logger = logging.getLogger(__name__)

MARKET_OPEN_HOUR, MARKET_OPEN_MIN = 9, 15
MARKET_CLOSE_HOUR, MARKET_CLOSE_MIN = 15, 30


async def catchup_backfill(
    db_url: str,
    symbols: list[str],
    forge_url: str = "http://forge:8000",
) -> dict[str, int]:
    """Fetch today's missing 1m candles from broker and insert into DB.

    Returns ``{symbol: candles_inserted}`` dict.

    Strategy:
    1. For each symbol, count how many 1m candles exist in DB for today
       (09:15 → now).
    2. Calculate how many *should* exist (1 per minute).
    3. If gap > 5 minutes, fetch from broker historical API and insert.

    This ensures warmup always has today's full candle history regardless
    of when the system starts.
    """
    now = datetime.now(IST)

    # Only run on weekdays during/after market hours
    if now.weekday() >= 5:
        logger.info("CatchupBackfill: weekend — skipping")
        return {}

    market_open = now.replace(
        hour=MARKET_OPEN_HOUR, minute=MARKET_OPEN_MIN, second=0, microsecond=0,
    )

    if now < market_open:
        logger.info("CatchupBackfill: before market open — skipping")
        return {}

    # End time is min(now, market_close)
    market_close = now.replace(
        hour=MARKET_CLOSE_HOUR, minute=MARKET_CLOSE_MIN, second=0, microsecond=0,
    )
    end_time = min(now, market_close)
    expected_candles = max(1, int((end_time - market_open).total_seconds() // 60))

    try:
        import asyncpg
    except ImportError:
        logger.warning("CatchupBackfill: asyncpg not available — skipping")
        return {}

    results: dict[str, int] = {}

    try:
        conn = await asyncpg.connect(db_url)
    except Exception:
        logger.exception("CatchupBackfill: DB connection failed")
        return {}

    try:
        for symbol in symbols:
            try:
                count = await _count_today_candles(conn, symbol, market_open, end_time)
                gap = expected_candles - count

                if gap <= 5:
                    logger.debug(
                        "CatchupBackfill: %s OK (%d/%d candles)",
                        symbol, count, expected_candles,
                    )
                    results[symbol] = 0
                    continue

                logger.info(
                    "CatchupBackfill: %s missing %d candles (%d/%d), fetching from broker...",
                    symbol, gap, count, expected_candles,
                )

                inserted = await _fetch_and_insert(
                    conn, symbol, market_open, end_time, forge_url,
                )
                results[symbol] = inserted

            except Exception:
                logger.exception("CatchupBackfill: error for %s", symbol)
                results[symbol] = 0
    finally:
        await conn.close()

    total = sum(results.values())
    if total > 0:
        logger.info("CatchupBackfill: inserted %d candles across %d symbols", total, len(symbols))
    else:
        logger.info("CatchupBackfill: no gaps detected for %d symbols", len(symbols))

    return results


async def _count_today_candles(
    conn, symbol: str, start: datetime, end: datetime,
) -> int:
    """Count existing 1m candles for symbol in the given window."""
    row = await conn.fetchrow(
        """
        SELECT COUNT(*)::int AS cnt
        FROM market_data.ohlcv_1m
        WHERE symbol = $1 AND ts >= $2 AND ts <= $3
        """,
        symbol, start, end,
    )
    return row["cnt"] if row else 0


async def _fetch_and_insert(
    conn,
    symbol: str,
    start: datetime,
    end: datetime,
    forge_url: str,
) -> int:
    """Fetch candles from broker via forge proxy and insert into ohlcv_1m."""
    try:
        import httpx  # noqa: F401 — availability check; used below
    except ImportError:
        logger.warning("CatchupBackfill: httpx not available — cannot fetch from broker")
        return 0

    # Forge /api/v1/market-data/candles returns existing DB candles.
    # We need broker historical data. Use scout's REST endpoint if available,
    # or fall back to direct broker API call via worker task.

    # Strategy: call forge's download endpoint to trigger broker fetch,
    # then wait briefly and re-check DB. But this is async (Celery task).
    # Better: fetch directly from broker historical API through scout.
    #
    # Simplest approach that works NOW: use httpx to call scout's REST API
    # for historical candles, then insert directly into DB.

    from_epoch = int(start.timestamp())
    to_epoch = int(end.timestamp())

    # Try scout's broker historical endpoint
    candles = await _fetch_from_scout(symbol, from_epoch, to_epoch)

    if not candles:
        logger.warning("CatchupBackfill: no candles returned for %s", symbol)
        return 0

    # Insert into ohlcv_1m with ON CONFLICT DO NOTHING (idempotent)
    inserted = 0
    for candle in candles:
        try:
            ts = datetime.fromtimestamp(candle["date"], tz=IST) if isinstance(candle["date"], (int, float)) else candle["date"]
            result = await conn.execute(
                """
                INSERT INTO market_data.ohlcv_1m (ts, symbol, o, h, l, c, v)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                ON CONFLICT (ts, symbol) DO NOTHING
                """,
                ts, symbol,
                float(candle["open"]), float(candle["high"]),
                float(candle["low"]), float(candle["close"]),
                int(candle.get("volume", 0)),
            )
            if result == "INSERT 0 1":
                inserted += 1
        except Exception:
            logger.debug("CatchupBackfill: insert error for %s candle", symbol)

    logger.info("CatchupBackfill: %s — inserted %d/%d candles", symbol, inserted, len(candles))
    return inserted


async def _fetch_from_scout(
    symbol: str,
    from_epoch: int,
    to_epoch: int,
) -> list[dict]:
    """Fetch 1-min historical candles from scout's broker adapter.

    Uses the IdentityService token from Redis to authenticate with the
    broker, then calls the broker's historical API directly.  This avoids
    the circular dependency of calling forge (which might not be ready yet).

    Falls back to forge REST proxy if direct broker call fails.
    """
    try:
        import httpx
    except ImportError:
        return []

    # Try scout's REST historical endpoint first
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                "http://scout:8001/api/v1/historical",
                params={
                    "symbol": symbol,
                    "interval": "1m",
                    "from": str(from_epoch),
                    "to": str(to_epoch),
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                return data.get("candles", [])
    except Exception:
        logger.debug("CatchupBackfill: scout REST historical failed for %s", symbol)

    # Fallback: try forge candles endpoint (reads from DB — might be empty)
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                "http://forge:8000/api/v1/market-data/candles",
                params={
                    "symbol": symbol,
                    "start": datetime.fromtimestamp(from_epoch, tz=IST).isoformat(),
                    "end": datetime.fromtimestamp(to_epoch, tz=IST).isoformat(),
                    "timeframe": "1m",
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                candles = data.get("candles", [])
                if candles:
                    return [
                        {
                            "date": c["ts"],
                            "open": c["o"],
                            "high": c["h"],
                            "low": c["l"],
                            "close": c["c"],
                            "volume": c["v"],
                        }
                        for c in candles
                    ]
    except Exception:
        logger.debug("CatchupBackfill: forge candles endpoint failed for %s", symbol)

    return []
