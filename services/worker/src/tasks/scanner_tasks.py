"""Pre-market scanner Celery task.

Wraps ChartinkScanner logic into a scheduled Celery beat task.
Results cached in Redis DB 3 for ChartInk920Strategy consumption.
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import date
from typing import Any

import orjson
import redis.asyncio as aioredis

from src.celery_app import app

logger = logging.getLogger(__name__)

_DEFAULT_SCAN_CONDITION = (
    "( {cash} ( latest close > latest sma ( close,20 ) and "
    "latest volume > 1.5 * latest sma ( volume,20 ) and "
    "latest rsi ( 14 ) > 55 ) )"
)


async def _run_scan() -> dict[str, Any]:
    """Execute Chartink momentum scan."""
    import httpx

    url = "https://chartink.com/screener/process"
    payload = {"scan_clause": _DEFAULT_SCAN_CONDITION}
    headers = {
        "X-Csrf-Token": "",
        "User-Agent": "Mozilla/5.0",
    }

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            # Get CSRF token
            page = await client.get("https://chartink.com/screener")
            if "csrf-token" in page.text:
                import re

                match = re.search(
                    r'meta name="csrf-token" content="([^"]+)"', page.text
                )
                if match:
                    headers["X-Csrf-Token"] = match.group(1)
                    headers["Cookie"] = "; ".join(
                        f"{k}={v}" for k, v in page.cookies.items()
                    )

            resp = await client.post(url, data=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        symbols = [
            f"NSE:{row[0]}" for row in data.get("data", []) if row and row[0]
        ]
        return {"symbols": symbols, "scan_type": "momentum"}

    except httpx.HTTPStatusError:
        logger.exception("Chartink scan HTTP error — letting Celery retry")
        raise
    except Exception:
        logger.exception("Chartink scan failed")
        return {"symbols": [], "scan_type": "momentum"}


async def _cache_results(results: dict[str, Any]) -> None:
    """Cache scan results to Redis DB 3."""
    redis_url = os.environ.get("REDIS_URL", "redis://localhost:6379")
    r = aioredis.from_url(f"{redis_url}/3")
    try:
        key = f"scanner:premarket:{date.today().isoformat()}"
        await r.set(key, orjson.dumps(results), ex=86400)
    finally:
        await r.aclose()


async def _run_scanner_pipeline() -> dict[str, Any]:
    """Orchestrate scan + cache in a single event loop."""
    results = await _run_scan()
    await _cache_results(results)
    count = len(results.get("symbols", []))
    return {
        "symbol_count": count,
        "scan_type": results.get("scan_type", "momentum"),
    }


@app.task(name="tasks.scanner_tasks.run_premarket_scan")
def run_premarket_scan() -> dict[str, Any]:
    """Celery task: run pre-market momentum scan at 08:30 IST."""
    result = asyncio.run(_run_scanner_pipeline())
    logger.info("Pre-market scan: %d symbols found", result["symbol_count"])
    return result
