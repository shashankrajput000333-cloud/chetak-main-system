"""Intra-day OHLCV reconciliation — tiered broker candle fetch + DB overwrite.

Fetches today's 1m candles from broker REST API for tiered symbol sets.
Compares against DB ohlcv_1m. Overwrites discrepant candles (broker
authoritative). Logs corrections to data_quality table. Publishes
corrections to recon:corrections Redis channel.

Tier 1 (every 5 min): symbols with open positions
Tier 2 (every 15 min): all active strategy symbols

QCLAW Q-Worker layer.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from datetime import datetime, timedelta, timezone

import orjson

from ..celery_app import app

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))

TIER2_EVERY_N_CYCLES = 3  # Every 3rd cycle = every 15 min at 5-min intervals
RATE_LIMIT_GAP_S = 0.15  # Min gap between broker API calls
PRICE_THRESHOLD_PCT = 0.1
VOLUME_THRESHOLD_PCT = 5.0


def _is_trading_time() -> bool:
    """Check if current time is within NSE market hours (weekday, 09:20-15:35)."""
    now = datetime.now(IST)
    if now.weekday() >= 5:
        return False
    market_start = now.replace(hour=9, minute=20, second=0, microsecond=0)
    market_end = now.replace(hour=15, minute=35, second=0, microsecond=0)
    return market_start <= now <= market_end


def _select_tier_symbols(
    cycle: int,
    position_symbols: list[str],
    strategy_symbols: list[str],
) -> list[str]:
    """Select symbols for this cycle based on tier rules."""
    symbols = set(position_symbols)  # Tier 1: always
    if cycle % TIER2_EVERY_N_CYCLES == (TIER2_EVERY_N_CYCLES - 1):
        symbols.update(strategy_symbols)  # Tier 2: every Nth cycle
    return list(symbols)


def _compare_candles(
    symbol: str,
    live: dict,
    broker: dict,
    threshold_pct: float = PRICE_THRESHOLD_PCT,
) -> list[dict]:
    """Compare live-aggregated vs broker candle. Return list of corrections."""
    corrections: list[dict] = []
    for field in ("o", "h", "l", "c"):
        live_val = float(live.get(field, 0))
        broker_val = float(broker.get(field, 0))
        if live_val > 0 and broker_val > 0:
            dev = abs(broker_val - live_val) / live_val * 100
            if dev > threshold_pct:
                corrections.append({
                    "symbol": symbol, "field": field,
                    "old": live_val, "new": broker_val,
                    "deviation_pct": round(dev, 4),
                })
    # Volume check
    live_vol = int(live.get("v", 0))
    broker_vol = int(broker.get("v", 0))
    if live_vol > 0 and broker_vol > 0:
        vol_dev = abs(broker_vol - live_vol) / live_vol * 100
        if vol_dev > VOLUME_THRESHOLD_PCT:
            corrections.append({
                "symbol": symbol, "field": "v",
                "old": live_vol, "new": broker_vol,
                "deviation_pct": round(vol_dev, 4),
            })
    return corrections


async def _log_correction(conn: object, correction: dict) -> None:
    """Write correction record to data_quality table."""
    await conn.execute(  # type: ignore[union-attr]
        """
        INSERT INTO market_data.data_quality (ts, symbol, metric_name, metric_value, metadata)
        VALUES (NOW(), $1, 'recon_correction', $2, $3)
        """,
        correction["symbol"],
        correction["deviation_pct"],
        orjson.dumps({
            "field": correction["field"],
            "old": correction["old"],
            "new": correction["new"],
            "candle_ts": str(correction.get("candle_ts", "")),
        }).decode(),
    )


async def _publish_correction(redis: object, correction: dict) -> None:
    """Publish correction to recon:corrections channel."""
    payload = {
        "symbol": correction["symbol"],
        "field": correction["field"],
        "old": correction["old"],
        "new": correction["new"],
        "candle_ts": str(correction.get("candle_ts", "")),
    }
    await redis.publish("recon:corrections", orjson.dumps(payload))  # type: ignore[union-attr]


async def _get_position_symbols(redis_url: str) -> list[str]:
    """Read symbols with open positions from Redis DB 2."""
    try:
        import redis.asyncio as aioredis
    except ImportError:
        return []
    client = aioredis.from_url(f"{redis_url}/2", decode_responses=False)
    try:
        data = await client.get("engine:positions")
        if not data:
            return []
        positions = orjson.loads(data)
        if isinstance(positions, dict):
            return [s for s, p in positions.items()
                    if isinstance(p, dict) and p.get("quantity", 0) != 0]
        return []
    except Exception:
        logger.warning("Reconciliation: failed to read positions")
        return []
    finally:
        await client.aclose()


async def _get_strategy_symbols(dsn: str) -> list[str]:
    """Get all unique symbols from active strategies."""
    import asyncpg
    pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=2, command_timeout=10)
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT parameters FROM strategies WHERE is_active = true",
            )
        symbols: set[str] = set()
        for row in rows:
            params = orjson.loads(row["parameters"]) if row["parameters"] else {}
            for s in params.get("symbols", []):
                symbols.add(s)
        return list(symbols)
    finally:
        await pool.close()


async def _fetch_broker_candles(
    symbol: str, broker: str, credentials: dict,
) -> list[dict]:
    """Fetch today's 1m candles from broker REST API."""
    now = datetime.now(IST)
    today_open = now.replace(hour=9, minute=15, second=0, microsecond=0)

    if broker == "fyers":
        from .historical_data import _fetch_fyers_candles
        return await _fetch_fyers_candles(
            symbol, today_open, now, resolution="1",
            app_id=credentials.get("app_id", ""),
            access_token=credentials.get("access_token", ""),
        )
    elif broker == "zerodha":
        from .historical_data import _fetch_zerodha_candles
        return await _fetch_zerodha_candles(
            credentials.get("instrument_token", ""),
            today_open, now, interval="minute",
            api_key=credentials.get("api_key", ""),
            access_token=credentials.get("access_token", ""),
        )
    else:
        logger.warning("Reconciliation: unsupported broker %s", broker)
        return []


async def _get_broker_credentials(redis_url: str) -> tuple[str, dict]:
    """Read active broker session from IdentityService (Redis DB 2)."""
    try:
        import redis.asyncio as aioredis
    except ImportError:
        return "", {}
    client = aioredis.from_url(f"{redis_url}/2", decode_responses=True)
    try:
        for broker in ("fyers", "zerodha", "upstox", "shoonya"):
            data = await client.get(f"identity:session:{broker}")
            if data:
                session = orjson.loads(data)
                return broker, session.get("metadata", {})
        return "", {}
    except Exception:
        logger.warning("Reconciliation: failed to read broker credentials")
        return "", {}
    finally:
        await client.aclose()


async def _reconcile_intraday_async(
    dsn: str,
    redis_url: str,
    cycle: int,
) -> dict:
    """Core async logic for intra-day reconciliation."""
    if not _is_trading_time():
        return {"skipped": True, "reason": "outside_market_hours"}

    result = {"skipped": False, "symbols": 0, "corrections": 0, "errors": 0}

    # Get broker credentials
    broker, credentials = await _get_broker_credentials(redis_url)
    if not broker:
        logger.warning("Reconciliation: no active broker session")
        return {**result, "skipped": True, "reason": "no_broker_token"}

    # Get tier symbols
    position_syms = await _get_position_symbols(redis_url)
    strategy_syms: list[str] = []
    if cycle % TIER2_EVERY_N_CYCLES == (TIER2_EVERY_N_CYCLES - 1):
        strategy_syms = await _get_strategy_symbols(dsn)

    symbols = _select_tier_symbols(cycle, position_syms, strategy_syms)
    if not symbols:
        return result

    result["symbols"] = len(symbols)

    # Connect to DB
    import asyncpg
    pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=2, command_timeout=15)

    # Connect to Redis for pub/sub
    try:
        import redis.asyncio as aioredis
    except ImportError:
        aioredis = None  # type: ignore[assignment]
    redis_client = None
    if aioredis:
        redis_client = aioredis.from_url(f"{redis_url}/2", decode_responses=False)

    try:
        from .historical_writer import _normalize_symbol

        for symbol in symbols:
            try:
                # Fetch broker candles
                candles = await _fetch_broker_candles(symbol, broker, credentials)
                if not candles:
                    continue

                norm_symbol = _normalize_symbol(symbol)

                async with pool.acquire() as conn:
                    for candle in candles:
                        candle_ts = datetime.fromtimestamp(candle["timestamp"], tz=IST)

                        # Get existing candle from DB
                        row = await conn.fetchrow(
                            """
                            SELECT o, h, l, c, v FROM market_data.ohlcv_1m
                            WHERE symbol = $1 AND ts = $2
                            """,
                            norm_symbol, candle_ts,
                        )

                        if row is None:
                            # Missing candle — insert
                            await conn.execute(
                                """
                                INSERT INTO market_data.ohlcv_1m (ts, symbol, o, h, l, c, v)
                                VALUES ($1, $2, $3, $4, $5, $6, $7)
                                ON CONFLICT (ts, symbol) DO NOTHING
                                """,
                                candle_ts, norm_symbol,
                                candle["open"], candle["high"],
                                candle["low"], candle["close"],
                                candle["volume"],
                            )
                            result["corrections"] += 1
                            continue

                        # Compare
                        live = dict(row)
                        broker_candle = {
                            "o": candle["open"], "h": candle["high"],
                            "l": candle["low"], "c": candle["close"],
                            "v": candle["volume"],
                        }
                        corrections = _compare_candles(
                            norm_symbol, live, broker_candle,
                        )

                        if corrections:
                            # Full broker overwrite
                            await conn.execute(
                                """
                                UPDATE market_data.ohlcv_1m
                                SET o = $3, h = $4, l = $5, c = $6, v = $7
                                WHERE symbol = $1 AND ts = $2
                                """,
                                norm_symbol, candle_ts,
                                candle["open"], candle["high"],
                                candle["low"], candle["close"],
                                candle["volume"],
                            )

                            for corr in corrections:
                                corr["candle_ts"] = candle_ts
                                await _log_correction(conn, corr)
                                if redis_client:
                                    await _publish_correction(redis_client, corr)

                            result["corrections"] += len(corrections)

                # Rate limit between symbols
                await asyncio.sleep(RATE_LIMIT_GAP_S)

            except Exception:
                logger.exception("Reconciliation: error for %s", symbol)
                result["errors"] += 1

    finally:
        await pool.close()
        if redis_client:
            await redis_client.aclose()

    logger.info(
        "Reconciliation cycle %d: %d symbols, %d corrections, %d errors",
        cycle, result["symbols"], result["corrections"], result["errors"],
    )
    return result


# Module-level cycle counter (persists across task invocations in same worker)
_cycle_counter = 0


@app.task(name="worker.reconcile_intraday", bind=True, max_retries=1)
def reconcile_intraday(self: object) -> dict:
    """Celery task: intra-day tiered OHLCV reconciliation."""
    global _cycle_counter
    dsn = os.getenv(
        "DATABASE_URL",
        "postgresql://chetak:change-me-local@vault:5432/trading_db",
    )
    redis_url = os.getenv("REDIS_URL", "redis://pulse:6379")

    result = asyncio.run(
        _reconcile_intraday_async(dsn, redis_url, _cycle_counter),
    )
    _cycle_counter += 1
    return result
