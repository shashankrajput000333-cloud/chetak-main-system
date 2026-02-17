"""Ingest fundamental data from NSE India into TimescaleDB.

Usage:
    python scripts/ingest_fundamentals.py                   # All NIFTY 50 symbols
    python scripts/ingest_fundamentals.py RELIANCE TCS INFY # Specific symbols

Data source: NSE India equity info API (free, no auth required).
Run daily via cron or manually.
"""
from __future__ import annotations

import asyncio
import logging
import sys
import time

import asyncpg
import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

DB_URL = "postgresql://chetak:change-me-local@localhost:5432/trading_db"

NSE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
    "Accept-Language": "en-US,en;q=0.9",
}

# NIFTY 50 constituents (update periodically)
NIFTY50 = [
    "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK",
    "HINDUNILVR", "ITC", "SBIN", "BHARTIARTL", "KOTAKBANK",
    "LT", "AXISBANK", "BAJFINANCE", "ASIANPAINT", "MARUTI",
    "TITAN", "SUNPHARMA", "ULTRACEMCO", "NTPC", "WIPRO",
    "NESTLEIND", "TATAMOTORS", "M&M", "POWERGRID", "HCLTECH",
    "JSWSTEEL", "TATASTEEL", "ADANIENT", "ADANIPORTS", "BAJAJFINSV",
    "ONGC", "COALINDIA", "GRASIM", "TECHM", "BPCL",
    "DRREDDY", "DIVISLAB", "APOLLOHOSP", "CIPLA", "EICHERMOT",
    "HEROMOTOCO", "SBILIFE", "TATACONSUM", "BRITANNIA", "INDUSINDBK",
    "HINDALCO", "BAJAJ-AUTO", "SHRIRAMFIN", "HDFCLIFE", "BEL",
]


async def fetch_nse_quote(client: httpx.AsyncClient, symbol: str) -> dict | None:
    """Fetch equity quote info from NSE India."""
    try:
        # First hit main page to get cookies
        await client.get("https://www.nseindia.com", headers=NSE_HEADERS)
        time.sleep(0.5)  # Rate limit

        url = f"https://www.nseindia.com/api/quote-equity?symbol={symbol}"
        resp = await client.get(url, headers=NSE_HEADERS)
        if resp.status_code != 200:
            logger.warning("NSE API returned %d for %s", resp.status_code, symbol)
            return None

        data = resp.json()
        price_info = data.get("priceInfo", {})
        industry_info = data.get("industryInfo", {})
        metadata = data.get("metadata", {})

        return {
            "symbol": symbol,
            "pe_ratio": _safe_float(metadata.get("pdSymbolPe")),
            "pb_ratio": None,  # Not directly available from this endpoint
            "market_cap": None,  # Computed separately
            "sector": industry_info.get("sector", ""),
            "industry": industry_info.get("industry", ""),
            "earnings_date": None,
            "dividend_yield": None,
            "eps": _safe_float(metadata.get("pdSectorPe")),  # Sector PE as proxy
            "book_value": None,
            "face_value": _safe_float(metadata.get("faceValue")),
            "high_52w": _safe_float(price_info.get("weekHighLow", {}).get("max")),
            "low_52w": _safe_float(price_info.get("weekHighLow", {}).get("min")),
        }
    except Exception:
        logger.exception("Failed to fetch NSE data for %s", symbol)
        return None


def _safe_float(val: str | float | None) -> float | None:
    """Convert to float safely, returning None on failure."""
    if val is None or val == "" or val == "-":
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


async def ingest(symbols: list[str]) -> None:
    """Fetch fundamentals and upsert into DB."""
    pool = await asyncpg.create_pool(DB_URL, min_size=1, max_size=2)
    if pool is None:
        logger.error("Failed to create DB pool")
        return

    success = 0
    failed = 0

    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            for symbol in symbols:
                data = await fetch_nse_quote(client, symbol)
                if data is None:
                    failed += 1
                    continue

                await pool.execute(
                    """INSERT INTO fundamental_data
                        (symbol, pe_ratio, pb_ratio, market_cap, sector, industry,
                         earnings_date, dividend_yield, eps, book_value, face_value,
                         high_52w, low_52w)
                       VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13)
                       ON CONFLICT (symbol)
                       DO UPDATE SET pe_ratio=$2, pb_ratio=$3, market_cap=$4, sector=$5,
                        industry=$6, earnings_date=$7, dividend_yield=$8, eps=$9,
                        book_value=$10, face_value=$11, high_52w=$12, low_52w=$13,
                        updated_at=NOW()""",
                    data["symbol"], data["pe_ratio"], data["pb_ratio"], data["market_cap"],
                    data["sector"], data["industry"], data["earnings_date"],
                    data["dividend_yield"], data["eps"], data["book_value"],
                    data["face_value"], data["high_52w"], data["low_52w"],
                )
                success += 1
                logger.info("Upserted %s (PE: %s, sector: %s)", symbol, data["pe_ratio"], data["sector"])

                # Rate limit: NSE blocks aggressive scrapers
                await asyncio.sleep(1.5)
    finally:
        await pool.close()

    logger.info("Done: %d success, %d failed out of %d symbols", success, failed, len(symbols))


if __name__ == "__main__":
    symbols = sys.argv[1:] if len(sys.argv) > 1 else NIFTY50
    asyncio.run(ingest(symbols))
