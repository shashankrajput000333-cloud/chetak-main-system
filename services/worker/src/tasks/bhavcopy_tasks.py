"""NSE Bhavcopy download and delivery percentage tracking.

Downloads UDiFF format bhavcopy after market close.
Parses delivery percentage as institutional accumulation signal.
Stores in market_data.bhavcopy hypertable.
"""
from __future__ import annotations

import asyncio
import csv
import io
import logging
import os
import zipfile
from datetime import date
from typing import Any

import orjson
import redis.asyncio as aioredis

from src.celery_app import app

logger = logging.getLogger(__name__)


def parse_bhavcopy_row(row: dict[str, str], trade_date: date) -> dict[str, Any] | None:
    """Parse a single UDiFF bhavcopy CSV row.

    UDiFF columns: TckrSymb, OpnPric, HghPric, LwPric, ClsPric,
    TtlTradgVol, DlvryQty (and others we ignore).

    Returns None for zero-volume rows.
    """
    total_vol = int(row.get("TtlTradgVol", "0") or "0")
    if total_vol == 0:
        return None

    delivery_qty_str = row.get("DlvryQty", "") or ""
    delivery_qty = int(delivery_qty_str) if delivery_qty_str else 0
    delivery_pct = (delivery_qty / total_vol * 100) if total_vol > 0 else 0.0

    return {
        "symbol": row["TckrSymb"],
        "trade_date": trade_date,
        "open": float(row.get("OpnPric", "0")),
        "high": float(row.get("HghPric", "0")),
        "low": float(row.get("LwPric", "0")),
        "close": float(row.get("ClsPric", "0")),
        "total_traded_qty": total_vol,
        "delivery_qty": delivery_qty,
        "delivery_pct": round(delivery_pct, 2),
    }


def compute_delivery_score(today_pct: float, history: list[float]) -> float:
    """Score delivery percentage relative to historical average.

    Returns -1.0 to +1.0:
      Positive = above average (institutional accumulation)
      Negative = below average (distribution)
    """
    if not history:
        return 0.0
    avg = sum(history) / len(history)
    if avg == 0:
        return 0.0
    deviation = (today_pct - avg) / avg
    return max(-1.0, min(1.0, deviation))


async def _download_bhavcopy(trade_date: date) -> list[dict[str, Any]]:
    """Download and parse UDiFF CM bhavcopy for given date."""
    try:
        from jugaad_data.nse import bhavcopy_raw
    except ImportError:
        logger.warning("jugaad-data not installed, using direct download")
        return await _download_direct(trade_date)

    # jugaad-data handles NSE cookie/header dance
    try:
        data = bhavcopy_raw(trade_date)
    except Exception:
        logger.exception("Bhavcopy download failed for %s", trade_date)
        return []

    reader = csv.DictReader(io.StringIO(data))
    rows = []
    for row in reader:
        parsed = parse_bhavcopy_row(row, trade_date)
        if parsed:
            rows.append(parsed)
    return rows


async def _download_direct(trade_date: date) -> list[dict[str, Any]]:
    """Fallback: direct download from NSE archives."""
    import httpx

    date_str = trade_date.strftime("%Y%m%d")
    url = (
        f"https://nsearchives.nseindia.com/content/cm/"
        f"BhavCopy_NSE_CM_0_0_0_{date_str}_F_0000.csv.zip"
    )
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/html,application/xhtml+xml",
    }

    async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
        resp = await client.get(url, headers=headers)
        resp.raise_for_status()

    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        csv_name = zf.namelist()[0]
        with zf.open(csv_name) as f:
            text = f.read().decode("utf-8")

    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for row in reader:
        parsed = parse_bhavcopy_row(row, trade_date)
        if parsed:
            rows.append(parsed)
    return rows


async def _store_bhavcopy(rows: list[dict[str, Any]]) -> int:
    """Bulk insert bhavcopy rows into market_data.bhavcopy."""
    if not rows:
        return 0

    from ..config import WorkerConfig
    from ..db import get_shared_pool

    config = WorkerConfig()
    pool = await get_shared_pool(config)
    async with pool.acquire() as conn:
        await conn.executemany(
            """INSERT INTO market_data.bhavcopy
            (symbol, trade_date, open, high, low, close,
             total_traded_qty, delivery_qty, delivery_pct)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            ON CONFLICT (symbol, trade_date) DO UPDATE SET
                delivery_qty = EXCLUDED.delivery_qty,
                delivery_pct = EXCLUDED.delivery_pct
            """,
            [
                (
                    row["symbol"], row["trade_date"],
                    row["open"], row["high"], row["low"], row["close"],
                    row["total_traded_qty"], row["delivery_qty"],
                    row["delivery_pct"],
                )
                for row in rows
            ],
        )
        return len(rows)


async def _cache_delivery_scores(rows: list[dict[str, Any]]) -> None:
    """Cache delivery data to Redis DB 3 with 24h TTL."""
    redis_url = os.environ.get("REDIS_URL", "redis://localhost:6379")
    r = aioredis.from_url(f"{redis_url}/3")
    try:
        for row in rows:
            key = f"delivery:{row['symbol']}"
            payload = orjson.dumps({
                "delivery_pct": row["delivery_pct"],
                "trade_date": str(row["trade_date"]),
                "total_traded_qty": row["total_traded_qty"],
            })
            await r.set(key, payload, ex=86400)  # 24h TTL
    finally:
        await r.close()


async def _run_bhavcopy(trade_date: date) -> dict[str, Any]:
    """Orchestrate download → store → cache in a single event loop."""
    rows = await _download_bhavcopy(trade_date)
    stored = await _store_bhavcopy(rows)
    await _cache_delivery_scores(rows)
    return {"trade_date": str(trade_date), "symbols_stored": stored}


@app.task(name="tasks.bhavcopy_tasks.download_bhavcopy")
def download_bhavcopy(date_str: str | None = None) -> dict[str, Any]:
    """Celery task: download and store NSE bhavcopy."""
    if date_str:
        trade_date = date.fromisoformat(date_str)
    else:
        trade_date = date.today()

    result = asyncio.run(_run_bhavcopy(trade_date))
    logger.info("Bhavcopy %s: %d symbols stored", trade_date, result["symbols_stored"])
    return result
