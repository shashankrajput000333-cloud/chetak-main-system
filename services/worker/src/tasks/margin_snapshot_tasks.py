"""Broker margin snapshot writer.

Every 5 min during market hours: reads broker funds from IdentityService
(Redis DB 2) via Fyers REST API and inserts into margin_snapshot table.
Activates the dormant GET /reports/margin endpoint.

QCLAW Q-Worker layer.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import orjson

from ..celery_app import app

logger = logging.getLogger(__name__)

_FYERS_FUNDS_URL = "https://api-t1.fyers.in/api/v2/funds"


# ---------------------------------------------------------------------------
# Redis helpers
# ---------------------------------------------------------------------------


async def _redis_hgetall(redis_url: str, db: int, key: str) -> dict[str, str]:
    """One-shot HGETALL for IdentityService HASH keys."""
    try:
        import redis.asyncio as aioredis
    except ImportError:
        return {}
    base = redis_url.rsplit("/", 1)[0] if "/" in redis_url else redis_url
    client = aioredis.from_url(f"{base}/{db}", decode_responses=True)
    try:
        result = await client.hgetall(key)
        return result if isinstance(result, dict) else {}
    except Exception:
        return {}
    finally:
        await client.aclose()


# ---------------------------------------------------------------------------
# Broker session + funds fetch
# ---------------------------------------------------------------------------


async def _get_broker_session(redis_url: str) -> tuple[str, str, str]:
    """Read active broker session from IdentityService (Redis DB 2).

    Returns (broker_name, app_id, raw_access_token).
    Fyers stores 'CLIENT_ID:ACCESS_TOKEN' — strip prefix for REST calls.
    """
    for broker in ("fyers", "zerodha", "upstox", "shoonya"):
        raw = await _redis_hgetall(redis_url, 2, f"identity:session:{broker}")
        if not raw or not raw.get("access_token"):
            continue

        stored_token: str = raw["access_token"]
        if broker == "fyers" and ":" in stored_token:
            raw_token = stored_token.split(":", 1)[1]
        else:
            raw_token = stored_token

        meta_str = raw.get("metadata", "{}")
        try:
            meta: dict = orjson.loads(meta_str) if meta_str else {}
        except Exception:
            meta = {}
        app_id: str = meta.get("app_id", "") if isinstance(meta, dict) else ""
        return broker, app_id, raw_token

    return "", "", ""


async def _fetch_fyers_funds(app_id: str, raw_token: str) -> dict[str, float]:
    """Call Fyers /api/v2/funds and return available + used margin."""
    try:
        import httpx
    except ImportError:
        logger.warning("margin_snapshot: httpx not available")
        return {}

    headers = {"Authorization": f"{app_id}:{raw_token}"}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(_FYERS_FUNDS_URL, headers=headers)
        data = resp.json()
    except Exception:
        logger.exception("margin_snapshot: Fyers funds API call failed")
        return {}

    if data.get("s") != "ok":
        logger.warning("margin_snapshot: Fyers funds not ok: %s", data.get("message", ""))
        return {}

    fund_limit = data.get("fund_limit", [])
    available = 0.0
    used = 0.0
    for entry in fund_limit:
        title: str = entry.get("title", "")
        val = float(entry.get("equityAmount", 0.0))
        if "Available" in title:
            available += val
        elif "Utilised" in title or "Used" in title:
            used += val

    return {"available": available, "used": used}


# ---------------------------------------------------------------------------
# Core async logic
# ---------------------------------------------------------------------------


async def _snapshot_margin_async() -> dict[str, Any]:
    """Read broker funds and insert one row into margin_snapshot."""
    from ..config import WorkerConfig
    from ..db import get_shared_pool

    config = WorkerConfig()
    redis_url = config.redis_url

    broker, app_id, raw_token = await _get_broker_session(redis_url)
    if not broker:
        logger.info("margin_snapshot: no active broker session")
        return {"skipped": True, "reason": "no_broker_session"}

    funds: dict[str, float] = {}
    if broker == "fyers":
        funds = await _fetch_fyers_funds(app_id, raw_token)

    available = funds.get("available", 0.0)
    used = funds.get("used", 0.0)
    total = available + used
    utilization = round(min(100.0, used / total * 100.0), 2) if total > 0 else 0.0

    pool = await get_shared_pool(config)
    async with pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO margin_snapshot
                   (broker, total_available, total_used, utilization_pct)
               VALUES ($1, $2, $3, $4)""",
            broker,
            available,
            used,
            utilization,
        )

    logger.info(
        "margin_snapshot: broker=%s available=%.2f used=%.2f util=%.1f%%",
        broker, available, used, utilization,
    )
    return {
        "broker": broker,
        "total_available": available,
        "total_used": used,
        "utilization_pct": utilization,
    }


# ---------------------------------------------------------------------------
# Celery task
# ---------------------------------------------------------------------------


@app.task(name="worker.snapshot_margin", bind=True, max_retries=2)
def snapshot_margin(self: object) -> dict[str, Any]:
    """Snapshot broker margin/funds into DB for GET /reports/margin endpoint.

    Beat schedule: every 5 min, 09:00-16:00 IST.
    """
    from .nse_holidays import is_market_window

    if not is_market_window():
        return {"skipped": True, "reason": "outside_market_window"}
    return asyncio.run(_snapshot_margin_async())
