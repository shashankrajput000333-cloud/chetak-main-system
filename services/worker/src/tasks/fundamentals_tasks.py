"""Fundamentals ingestion Celery task.

Weekly Sunday 18:00 IST: fetches PE, PB, market cap, EPS from Yahoo Finance
for Nifty 200 equities and upserts into fundamental_data table.
Activates the dormant GET /market-data/fundamentals/{symbol} endpoint.

yfinance is optional — degrades gracefully when not installed.
QCLAW Q-Worker layer.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from ..celery_app import app

logger = logging.getLogger(__name__)

# Docker: /app/scripts/nifty200_symbols.json  (Dockerfile COPY)
# Local: repo_root/scripts/nifty200_symbols.json
_SYMBOLS_PATHS = [Path("/app/scripts/nifty200_symbols.json")]
if len(Path(__file__).resolve().parents) > 4:
    _SYMBOLS_PATHS.append(
        Path(__file__).resolve().parents[4] / "scripts" / "nifty200_symbols.json",
    )
_FETCH_DELAY_S = 0.5


# ---------------------------------------------------------------------------
# Symbol helpers
# ---------------------------------------------------------------------------


def _load_symbols(override: list[str] | None = None) -> list[str]:
    """Return bare NSE tickers from Nifty 200 JSON (e.g. 'HDFCBANK')."""
    if override is not None:
        return [s.replace("NSE:", "") for s in override]

    json_path: Path | None = None
    for p in _SYMBOLS_PATHS:
        if p.exists():
            json_path = p
            break
    if json_path is None:
        logger.warning("fundamentals: nifty200_symbols.json not found at any expected path")
        return []

    with open(json_path) as f:
        data = json.load(f)

    symbols: list[str] = []
    for entry in data.get("equities", []):
        canonical: str = entry.get("symbol", "")
        if canonical.startswith("NSE:"):
            symbols.append(canonical[4:])
    return symbols


# ---------------------------------------------------------------------------
# Field extraction
# ---------------------------------------------------------------------------


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _safe_date(val: Any) -> date | None:
    if val is None:
        return None
    try:
        if isinstance(val, (int, float)):
            return datetime.fromtimestamp(int(val), tz=UTC).date()
        if isinstance(val, str):
            return date.fromisoformat(val[:10])
    except Exception:
        pass
    return None


def _extract_info(bare_symbol: str, info: dict[str, Any]) -> dict[str, Any]:
    """Extract fundamental_data columns from yfinance Ticker.info."""
    raw_cap = _safe_float(info.get("marketCap"))
    market_cap_crores = round(raw_cap / 1e7, 2) if raw_cap is not None else None

    return {
        "symbol": bare_symbol,
        "pe_ratio": _safe_float(info.get("trailingPE")),
        "pb_ratio": _safe_float(info.get("priceToBook")),
        "market_cap": market_cap_crores,
        "sector": info.get("sector") or "",
        "industry": info.get("industry") or "",
        "earnings_date": _safe_date(info.get("earningsTimestamp")),
        "dividend_yield": _safe_float(info.get("dividendYield")),
        "eps": _safe_float(info.get("trailingEps")),
        "book_value": _safe_float(info.get("bookValue")),
        "face_value": _safe_float(info.get("faceValue")),
        "high_52w": _safe_float(info.get("fiftyTwoWeekHigh")),
        "low_52w": _safe_float(info.get("fiftyTwoWeekLow")),
    }


# ---------------------------------------------------------------------------
# DB upsert
# ---------------------------------------------------------------------------


async def _upsert_record(conn: Any, record: dict[str, Any]) -> None:
    """Upsert one fundamental_data row."""
    await conn.execute(
        """INSERT INTO fundamental_data
               (symbol, pe_ratio, pb_ratio, market_cap, sector, industry,
                earnings_date, dividend_yield, eps, book_value, face_value,
                high_52w, low_52w, updated_at)
           VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, NOW())
           ON CONFLICT (symbol)
           DO UPDATE SET
               pe_ratio       = EXCLUDED.pe_ratio,
               pb_ratio       = EXCLUDED.pb_ratio,
               market_cap     = EXCLUDED.market_cap,
               sector         = EXCLUDED.sector,
               industry       = EXCLUDED.industry,
               earnings_date  = EXCLUDED.earnings_date,
               dividend_yield = EXCLUDED.dividend_yield,
               eps            = EXCLUDED.eps,
               book_value     = EXCLUDED.book_value,
               face_value     = EXCLUDED.face_value,
               high_52w       = EXCLUDED.high_52w,
               low_52w        = EXCLUDED.low_52w,
               updated_at     = NOW()""",
        record["symbol"],
        record["pe_ratio"],
        record["pb_ratio"],
        record["market_cap"],
        record["sector"],
        record["industry"],
        record["earnings_date"],
        record["dividend_yield"],
        record["eps"],
        record["book_value"],
        record["face_value"],
        record["high_52w"],
        record["low_52w"],
    )


# ---------------------------------------------------------------------------
# Core async logic
# ---------------------------------------------------------------------------


async def _ingest_fundamentals_async(symbols: list[str] | None) -> dict[str, Any]:
    """Fetch fundamentals from Yahoo Finance and upsert into DB."""
    try:
        import yfinance as yf
    except ImportError:
        logger.warning("fundamentals: yfinance not installed — skipped")
        return {"skipped": True, "reason": "yfinance_not_installed"}

    from ..config import WorkerConfig
    from ..db import get_shared_pool

    bare_symbols = _load_symbols(symbols)
    if not bare_symbols:
        return {"skipped": True, "reason": "no_symbols"}

    config = WorkerConfig()
    pool = await get_shared_pool(config)

    upserted = 0
    errors = 0

    for bare in bare_symbols:
        yahoo_sym = f"{bare}.NS"
        try:
            ticker = yf.Ticker(yahoo_sym)
            info: dict[str, Any] = ticker.info or {}

            if not info.get("regularMarketPrice") and not info.get("previousClose"):
                errors += 1
                await asyncio.sleep(_FETCH_DELAY_S)
                continue

            record = _extract_info(bare, info)
            async with pool.acquire() as conn:
                await _upsert_record(conn, record)
            upserted += 1

        except Exception:
            logger.exception("fundamentals: error processing %s", yahoo_sym)
            errors += 1

        await asyncio.sleep(_FETCH_DELAY_S)

    logger.info(
        "fundamentals: %d upserted, %d errors, %d total",
        upserted, errors, len(bare_symbols),
    )
    return {"symbols_total": len(bare_symbols), "upserted": upserted, "errors": errors}


# ---------------------------------------------------------------------------
# Celery task
# ---------------------------------------------------------------------------


@app.task(name="worker.ingest_fundamentals", bind=True, max_retries=2)
def ingest_fundamentals(
    self: object, symbols: list[str] | None = None,
) -> dict[str, Any]:
    """Fetch fundamental data from Yahoo Finance and store in DB.

    Beat schedule: weekly Sunday 18:00 IST.
    """
    return asyncio.run(_ingest_fundamentals_async(symbols))
