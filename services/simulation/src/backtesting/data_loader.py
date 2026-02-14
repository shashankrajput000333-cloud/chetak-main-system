"""DataLoader -- load historical data from TimescaleDB for backtesting."""
from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

@dataclass(slots=True)
class HistoricalCandle:
    symbol: str
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: int

class DataLoader:
    """Load historical market data for backtesting."""
    
    def __init__(self, dsn: str = ""):
        self._dsn = dsn
        self._pool = None
    
    async def connect(self) -> None:
        if self._dsn:
            import asyncpg
            self._pool = await asyncpg.create_pool(dsn=self._dsn, min_size=1, max_size=3)
    
    async def close(self) -> None:
        if self._pool:
            await self._pool.close()
    
    async def load_candles(self, symbol: str, start_ts: int, end_ts: int, timeframe: str = "1m") -> list[HistoricalCandle]:
        """Load OHLCV candles from TimescaleDB.
        
        Falls back to empty list if DB not available (for testing).
        """
        if not self._pool:
            logger.warning("No database connection; returning empty candles")
            return []
        
        query = """
            SELECT symbol, time_bucket($1, timestamp) AS ts,
                   first(price, timestamp) AS open,
                   max(price) AS high,
                   min(price) AS low,
                   last(price, timestamp) AS close,
                   sum(volume)::bigint AS volume
            FROM market_data.historical_ticks
            WHERE symbol = $2 AND timestamp >= to_timestamp($3/1000.0) AND timestamp < to_timestamp($4/1000.0)
            GROUP BY symbol, ts
            ORDER BY ts
        """
        interval = _timeframe_to_interval(timeframe)
        rows = await self._pool.fetch(query, interval, symbol, start_ts, end_ts)
        return [
            HistoricalCandle(
                symbol=r["symbol"], timestamp=int(r["ts"].timestamp() * 1000),
                open=float(r["open"]), high=float(r["high"]),
                low=float(r["low"]), close=float(r["close"]),
                volume=int(r["volume"]),
            )
            for r in rows
        ]
    
    def load_candles_sync(self, candles: list[dict[str, Any]]) -> list[HistoricalCandle]:
        """Load candles from a list of dicts (for in-memory testing)."""
        return [
            HistoricalCandle(
                symbol=c.get("symbol", ""), timestamp=c.get("timestamp", 0),
                open=c.get("open", 0.0), high=c.get("high", 0.0),
                low=c.get("low", 0.0), close=c.get("close", 0.0),
                volume=c.get("volume", 0),
            )
            for c in candles
        ]

def _timeframe_to_interval(tf: str) -> str:
    mapping = {"1m": "1 minute", "5m": "5 minutes", "15m": "15 minutes", "1h": "1 hour", "1d": "1 day"}
    return mapping.get(tf, "1 minute")
