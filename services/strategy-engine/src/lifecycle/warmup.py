"""Strategy Warm-Up System -- replay historical candles before going live.

Before a strategy goes live, replays the last N candles from TimescaleDB
through the strategy's indicator engine so indicators (EMA, RSI, BB etc.)
are fully populated and the strategy doesn't start cold.

Usage::

    warmup = WarmupManager(db_url="postgresql://...")
    await warmup.warmup_strategy(strategy, config, indicator_engine)
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..signal_pipeline.indicator_engine import IndicatorEngine
    from ..strategies.base import BaseStrategy

logger = logging.getLogger(__name__)

# Default warm-up: 200 candles (enough for 200-period SMA)
DEFAULT_WARMUP_CANDLES = 200


@dataclass(slots=True)
class HistoricalCandle:
    """Minimal candle for warm-up replay."""
    symbol: str
    timestamp: int  # epoch ms
    open: float
    high: float
    low: float
    close: float
    volume: int


class WarmupManager:
    """Manages strategy warm-up by replaying historical data.

    Usage::

        warmup = WarmupManager(db_url)
        await warmup.warmup_strategy(strategy, config)
    """

    def __init__(self, db_url: str = "") -> None:
        self._db_url = db_url

    async def warmup_strategy(
        self,
        strategy: BaseStrategy,
        symbols: list[str],
        indicator_engine: IndicatorEngine | None = None,
        candle_count: int = DEFAULT_WARMUP_CANDLES,
    ) -> dict[str, int]:
        """Warm up a strategy by replaying historical candles.

        Returns dict of {symbol: candles_replayed}.
        """
        from ..models import NormalizedTick

        results: dict[str, int] = {}

        for symbol in symbols:
            candles = await self._load_candles(symbol, candle_count)
            if not candles:
                logger.warning("No historical data for warm-up: %s", symbol)
                results[symbol] = 0
                continue

            # Replay candles through the indicator engine
            for candle in candles:
                tick = NormalizedTick(
                    symbol=candle.symbol,
                    timestamp=candle.timestamp,
                    price=candle.close,
                    volume=candle.volume,
                    bid=candle.close,
                    ask=candle.close,
                    sequence=0,
                )

                # Feed into indicator engine (populates EMA, RSI, etc.)
                if indicator_engine is not None:
                    indicator_engine.on_tick(tick)

                # Feed into strategy (populates internal state)
                # We discard signals during warm-up
                try:
                    strategy.on_tick(tick)
                except Exception:
                    pass  # Ignore errors during warm-up

            results[symbol] = len(candles)
            logger.info(
                "Warm-up complete: %s -> %d candles replayed",
                symbol, len(candles),
            )

        return results

    async def _load_candles(
        self, symbol: str, count: int,
    ) -> list[HistoricalCandle]:
        """Load historical candles from TimescaleDB.

        Returns most recent ``count`` 1-minute candles for the symbol.
        """
        if not self._db_url:
            logger.warning("No DB URL configured -- warm-up skipped")
            return []

        try:
            import asyncpg
        except ImportError:
            logger.warning("asyncpg not available -- warm-up skipped")
            return []

        candles: list[HistoricalCandle] = []
        try:
            conn = await asyncpg.connect(self._db_url)
            try:
                rows = await conn.fetch(
                    """
                    SELECT symbol, ts, o, h, l, c, v
                    FROM market_data.ohlcv_1m
                    WHERE symbol = $1
                    ORDER BY ts DESC
                    LIMIT $2
                    """,
                    symbol,
                    count,
                )
                for row in reversed(rows):  # oldest first
                    candles.append(
                        HistoricalCandle(
                            symbol=row["symbol"],
                            timestamp=int(row["ts"].timestamp() * 1000),
                            open=float(row["o"]),
                            high=float(row["h"]),
                            low=float(row["l"]),
                            close=float(row["c"]),
                            volume=int(row["v"]),
                        )
                    )
            finally:
                await conn.close()
        except Exception:
            logger.exception("Failed to load candles for %s", symbol)

        return candles

    async def warmup_all(
        self,
        strategies: dict[str, Any],
        configs: dict[str, Any],
        candle_count: int = DEFAULT_WARMUP_CANDLES,
        indicator_engine: IndicatorEngine | None = None,
    ) -> dict[str, dict[str, int]]:
        """Warm up all deployed strategies.

        Args:
            indicator_engine: Shared IndicatorEngine — if provided, warmup
                candles are also fed through this engine so indicators are
                pre-populated at startup (no 20-minute cold start).

        Returns {strategy_id: {symbol: candles_replayed}}.
        """
        results: dict[str, dict[str, int]] = {}
        for sid, strategy in strategies.items():
            config = configs.get(sid)
            if config is None:
                continue
            result = await self.warmup_strategy(
                strategy=strategy,
                symbols=config.symbols,
                indicator_engine=indicator_engine,
                candle_count=candle_count,
            )
            results[sid] = result
        return results
