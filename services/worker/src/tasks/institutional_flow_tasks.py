"""Institutional flow data collection — FII/DII daily buy/sell from NSE.

Collects FII and DII daily cash market data and stores in
``market_data.institutional_flow`` table. Also caches latest values
in Redis DB 3 for real-time feature computation.

Schedule: daily at 19:30 IST (after NSE publishes data ~18:00).

QCLAW: Q-Worker layer (Celery task, DB/Redis I/O).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date

from ..celery_app import app
from ..config import WorkerConfig
from ..db import strip_redis_db

logger = logging.getLogger(__name__)


@app.task(name="worker.collect_fii_dii", bind=True, max_retries=3)
def collect_fii_dii(self) -> dict:
    """Collect FII/DII flow data for today."""
    return asyncio.run(_async_collect_fii_dii())


async def _async_collect_fii_dii() -> dict:
    """Fetch FII/DII data and persist to DB + Redis."""
    today = date.today()
    logger.info("Collecting FII/DII data for %s", today)

    # Fetch data (placeholder — wire to actual NSE data source)
    flow_data = await _fetch_institutional_data(today)

    if not flow_data:
        logger.warning("No FII/DII data available for %s", today)
        return {"status": "no_data", "date": today.isoformat()}

    # Persist to DB
    _config = WorkerConfig()
    db_url = _config.database_url
    if db_url:
        await _persist_flow(db_url, today, flow_data)

    # Cache in Redis DB 3 for real-time features
    redis_url = _config.redis_url
    try:
        import redis.asyncio as aioredis

        r = aioredis.from_url(strip_redis_db(redis_url), db=3)
        try:
            import orjson

            await r.set(
                f"institutional:flow:{today.isoformat()}",
                orjson.dumps(flow_data),
                ex=86400 * 2,  # 2-day TTL
            )
        finally:
            await r.aclose()
    except Exception:
        logger.warning("Failed to cache FII/DII in Redis", exc_info=True)

    logger.info("FII/DII data collected: FII=%.1f, DII=%.1f crores",
                flow_data.get("fii_net", 0), flow_data.get("dii_net", 0))
    return {
        "status": "collected",
        "date": today.isoformat(),
        "fii_net": flow_data.get("fii_net", 0),
        "dii_net": flow_data.get("dii_net", 0),
    }


async def _fetch_institutional_data(target_date: date) -> dict | None:
    """Fetch FII/DII data from NSE API.

    NSE publishes participant-wise trading data at:
    https://www.nseindia.com/api/fiidiiTradeReact

    Uses httpx with NSE session cookie (same pattern as bhavcopy_tasks.py
    direct download fallback).
    """
    import httpx

    nse_url = "https://www.nseindia.com/api/fiidiiTradeReact"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/reports-indices/fii-dii",
    }

    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            # First hit the main page to get session cookies
            await client.get("https://www.nseindia.com", headers=headers)
            # Then fetch FII/DII data
            resp = await client.get(nse_url, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        if not data:
            logger.warning("NSE FII/DII API returned empty response")
            return None

        result: dict = {}
        for entry in data:
            category = entry.get("category", "")
            buy_val = float(entry.get("buyValue", 0))
            sell_val = float(entry.get("sellValue", 0))
            net_val = float(entry.get("netValue", 0))

            if "FII" in category.upper() or "FPI" in category.upper():
                result["fii_buy"] = buy_val
                result["fii_sell"] = sell_val
                result["fii_net"] = net_val
            elif "DII" in category.upper():
                result["dii_buy"] = buy_val
                result["dii_sell"] = sell_val
                result["dii_net"] = net_val

        if not result:
            logger.warning("NSE FII/DII response parsed but no FII/DII entries found")
            return None

        logger.info("FII/DII fetched: FII net=%.0f, DII net=%.0f",
                     result.get("fii_net", 0), result.get("dii_net", 0))
        return result

    except httpx.HTTPStatusError as e:
        logger.warning("NSE FII/DII API returned %d: %s", e.response.status_code, e)
        return None
    except Exception:
        logger.warning("FII/DII fetch failed for %s", target_date, exc_info=True)
        return None


async def _persist_flow(
    db_url: str, target_date: date, flow_data: dict,
) -> None:
    """Write FII/DII data to market_data.institutional_flow."""
    import asyncpg

    conn = await asyncpg.connect(db_url)
    try:
        for category in ("FII", "DII"):
            buy_key = f"{category.lower()}_buy"
            sell_key = f"{category.lower()}_sell"
            net_key = f"{category.lower()}_net"

            buy_val = flow_data.get(buy_key, 0)
            sell_val = flow_data.get(sell_key, 0)
            net_val = flow_data.get(net_key, buy_val - sell_val)

            await conn.execute(
                """
                INSERT INTO market_data.institutional_flow
                    (date, category, buy_value, sell_value, net_value)
                VALUES ($1, $2, $3, $4, $5)
                ON CONFLICT (date, category) DO UPDATE
                SET buy_value = EXCLUDED.buy_value,
                    sell_value = EXCLUDED.sell_value,
                    net_value = EXCLUDED.net_value
                """,
                target_date, category, buy_val, sell_val, net_val,
            )
    finally:
        await conn.close()
    logger.info("Persisted FII/DII flow for %s", target_date)


async def get_latest_flow(db_url: str) -> dict:
    """Read latest FII/DII flow from DB (for feature computation)."""
    import asyncpg

    conn = await asyncpg.connect(db_url)
    try:
        rows = await conn.fetch(
            """
            SELECT category, net_value
            FROM market_data.institutional_flow
            WHERE date = (SELECT MAX(date) FROM market_data.institutional_flow)
            """,
        )
        result: dict = {}
        for r in rows:
            cat = r["category"].lower()
            result[f"{cat}_net_value"] = float(r["net_value"])
        return result
    finally:
        await conn.close()
