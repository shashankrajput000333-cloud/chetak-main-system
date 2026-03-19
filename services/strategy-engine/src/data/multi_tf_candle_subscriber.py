"""MultiTFCandleSubscriber — periodic DB polling for higher-TF candles.

Runs as an asyncio background task during market hours. Every 60 seconds,
queries the last N candles per timeframe per symbol from TimescaleDB,
and updates the LiveMultiTFComputer buffers.

QCLAW: Q-Adapter layer (DB access + scheduling).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

logger = logging.getLogger(__name__)

# How many candles to load per timeframe
_CANDLE_LIMITS = {"5m": 50, "15m": 50, "1h": 50, "daily": 50}

_TF_TABLES = {
    "5m": "market_data.ohlcv_5m",
    "15m": "market_data.ohlcv_15m",
    "1h": "market_data.ohlcv_1h",
    "daily": "market_data.ohlcv_daily",
}


class MultiTFCandleSubscriber:
    """Periodic DB poller that feeds LiveMultiTFComputer with candle data.

    Usage::

        subscriber = MultiTFCandleSubscriber(pool, computer, symbols)
        task = asyncio.create_task(subscriber.run())
        # ... on shutdown:
        subscriber.stop()
        await task
    """

    def __init__(
        self,
        pool: object,
        computer: object,
        symbols: list[str],
        poll_interval: int = 60,
    ) -> None:
        self._pool = pool
        self._computer = computer
        self._symbols = symbols
        self._poll_interval = poll_interval
        self._running = False

    def update_symbols(self, symbols: list[str]) -> None:
        """Update the symbol list (e.g., when universe changes)."""
        self._symbols = list(symbols)

    async def run(self) -> None:
        """Main polling loop. Runs until stop() is called."""
        self._running = True
        logger.info(
            "MultiTFCandleSubscriber started: %d symbols, %ds interval",
            len(self._symbols), self._poll_interval,
        )
        while self._running:
            try:
                await self._poll_all()
            except Exception:
                logger.exception("MultiTFCandleSubscriber poll error")
            try:
                await asyncio.sleep(self._poll_interval)
            except asyncio.CancelledError:
                break

    def stop(self) -> None:
        """Signal the polling loop to exit."""
        self._running = False

    async def _poll_all(self) -> None:
        """Query DB for all timeframes and update the computer."""
        if self._pool is None:
            return

        for tf, table in _TF_TABLES.items():
            limit = _CANDLE_LIMITS.get(tf, 50)
            try:
                await self._poll_timeframe(tf, table, limit)
            except Exception:
                logger.warning("Failed to poll %s candles", tf, exc_info=True)

    async def _poll_timeframe(
        self, tf: str, table: str, limit: int,
    ) -> None:
        """Query latest candles for one timeframe and bulk-update computer."""
        since = datetime.now(tz=UTC) - timedelta(days=30)
        async with self._pool.acquire() as conn:
            for symbol in self._symbols:
                rows = await conn.fetch(
                    f"""
                    SELECT ts AS timestamp,
                           o AS open, h AS high, l AS low, c AS close, v AS volume
                    FROM {table}
                    WHERE symbol = $1 AND ts >= $2
                    ORDER BY ts DESC
                    LIMIT $3
                    """,
                    symbol, since, limit,
                )
                if not rows:
                    continue
                # Reverse to chronological order
                candles = [
                    {
                        "timestamp": r["timestamp"],
                        "open": float(r["open"]),
                        "high": float(r["high"]),
                        "low": float(r["low"]),
                        "close": float(r["close"]),
                        "volume": int(r["volume"]),
                    }
                    for r in reversed(rows)
                ]
                self._computer.bulk_update(symbol, tf, candles)
