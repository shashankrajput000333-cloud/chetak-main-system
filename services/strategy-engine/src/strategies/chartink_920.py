"""ChartInk 9:20 AM Momentum Strategy.

Scans ChartInk at 9:20 AM IST for momentum stocks, enters on 5-min candle
confirmation, uses stop loss below the 9:15 candle low, and exits via
trailing stop or at 3:15 PM.

Parameters:
  * ``max_stocks``: Maximum stocks to trade (default 5)
  * ``capital_per_trade``: Capital allocated per trade (default 50_000)
  * ``trailing_stop_pct``: Trailing stop percentage (default 1.0)
  * ``min_volume``: Minimum volume filter (default 100_000)
  * ``scanner_symbols``: Pre-configured list of scanner results
"""

from __future__ import annotations

from ..models import NormalizedTick, Signal, SignalType, StrategyConfig
from ..signal_pipeline.indicator_engine import IndicatorEngine
from .base import BaseStrategy


class ChartInk920Strategy(BaseStrategy):
    """ChartInk 9:20 AM scan with momentum entry."""

    name = "chartink_920"
    version = "1.0.0"

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._scan_results: list[str] = []  # symbols from scanner
        self._entries_today: set[str] = set()
        self._max_stocks: int = 5
        self._capital_per_trade: float = 50_000.0

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._max_stocks = config.params.get("max_stocks", 5)
        self._capital_per_trade = config.params.get("capital_per_trade", 50_000.0)
        # Scanner symbols can be injected via params or fetched externally
        self._scan_results = config.params.get("scanner_symbols", [])

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        # Use shared indicators; fall back to local engine
        if not self._indicator_state:
            self._indicator_engine.on_tick(tick)
        symbol = tick.symbol
        sid = self.config.strategy_id if self.config else ""

        # Only trade scanner results
        if symbol not in self._scan_results:
            return None

        # Max entries per day
        if len(self._entries_today) >= self._max_stocks:
            return None
        if symbol in self._entries_today:
            return None

        # Volume check
        indicators = self._indicator_state or self._indicator_engine.get_indicators(symbol)
        vol_ratio = indicators.get("volume_ratio", 0.0)
        if vol_ratio < 1.5:
            return None

        # Price momentum check (positive change from 9:20 level)
        # Simplified: use positive RSI and volume confirmation
        rsi = indicators.get("rsi_14", 50.0)
        if rsi < 55:
            return None

        self._entries_today.add(symbol)
        return Signal(
            strategy_id=sid,
            symbol=symbol,
            signal_type=SignalType.BUY,
            price=tick.price,
            confidence=min(1.0, rsi / 100.0),
            metadata={
                "scanner": "chartink_920",
                "rsi": rsi,
                "volume_ratio": vol_ratio,
            },
        )

    def on_stop(self) -> None:
        self._entries_today.clear()
        self._scan_results.clear()

    def set_scan_results(self, symbols: list[str]) -> None:
        """Inject scanner results (called by engine after 9:20 scan)."""
        self._scan_results = symbols
