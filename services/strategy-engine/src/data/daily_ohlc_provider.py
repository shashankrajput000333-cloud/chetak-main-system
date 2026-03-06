"""DailyOHLCProvider — previous day OHLC cache for strategies.

Loads from market_data.ohlcv_daily during pre_market phase.
Strategies access via getattr(self, "_daily_ohlc", None).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class DailyCandle:
    """Previous trading day's OHLCV data."""

    symbol: str
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: int


class DailyOHLCProvider:
    """Provides previous day's OHLC data to strategies.

    Cached in-memory for the entire trading day.
    """

    def __init__(self) -> None:
        self._cache: dict[str, DailyCandle] = {}
        self._loaded = False

    async def load(self, pool, symbols: list[str]) -> None:
        """Load previous day's OHLCV for all symbols from TimescaleDB."""
        if pool is None:
            logger.warning("DailyOHLCProvider: no DB pool, skipping load")
            return
        try:
            async with pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT DISTINCT ON (symbol) symbol, ts::date::text AS date,
                           o, h, l, c, v
                    FROM market_data.ohlcv_daily
                    WHERE symbol = ANY($1::text[])
                      AND ts < (NOW() AT TIME ZONE 'Asia/Kolkata')::date
                    ORDER BY symbol, ts DESC
                    """,
                    symbols,
                )
            for r in rows:
                self._cache[r["symbol"]] = DailyCandle(
                    symbol=r["symbol"],
                    date=r["date"],
                    open=float(r["o"]),
                    high=float(r["h"]),
                    low=float(r["l"]),
                    close=float(r["c"]),
                    volume=int(r["v"]),
                )
            self._loaded = True
            logger.info("DailyOHLCProvider loaded %d symbols", len(self._cache))
        except Exception:
            logger.exception("DailyOHLCProvider.load failed")

    def get(self, symbol: str) -> DailyCandle | None:
        """Get previous day's candle for a symbol."""
        return self._cache.get(symbol)

    def reset(self) -> None:
        """Clear cache (called at pre_market)."""
        self._cache.clear()
        self._loaded = False
