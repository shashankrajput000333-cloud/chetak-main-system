"""Pair Trading Strategy -- market-neutral mean reversion on correlated pairs."""

from __future__ import annotations

import statistics
from collections import deque
from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("pair_trading")
class PairTradingStrategy(BaseStrategy):
    """Market-neutral mean reversion on correlated pairs.

    Tracks the spread ratio (price_A / price_B) for each configured pair.
    Enters when the z-score of the spread deviates beyond ``z_entry``
    standard deviations from the mean, and the pair remains correlated
    (coefficient of variation below threshold).
    """

    name = "pair_trading"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 1.2,
        MarketRegime.HIGH_VOL_RANGE: 0.7,
        MarketRegime.TRENDING_UP: 0.6,
        MarketRegime.TRENDING_DOWN: 0.6,
        MarketRegime.CRISIS: 0.3,
    }

    def __init__(self) -> None:
        super().__init__()
        self._pairs: list[tuple[str, str]] = []
        self._prices: dict[str, float] = {}
        self._spread_buf: dict[str, deque[float]] = {}
        self._z_entry: float = 2.0
        self._z_stop: float = 3.0
        self._lookback: int = 20
        self._min_correlation: float = 0.7
        self._cooldown_ms: int = 600_000
        self._last_signal_time: int = 0
        self._crisis_disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        raw_pairs = config.params.get("pairs", [])
        self._pairs = [(p[0], p[1]) for p in raw_pairs]
        self._z_entry = config.params.get("z_entry", 2.0)
        self._z_stop = config.params.get("z_stop", 3.0)
        self._lookback = config.params.get("lookback", 20)
        self._min_correlation = config.params.get("min_correlation", 0.7)
        self._cooldown_ms = config.params.get("cooldown_ms", 600_000)
        for a, b in self._pairs:
            key = self._pair_key(a, b)
            self._spread_buf[key] = deque(maxlen=self._lookback)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if self._crisis_disabled:
            return None

        self._prices[tick.symbol] = tick.price

        for a, b in self._pairs:
            if tick.symbol not in (a, b):
                continue
            if a not in self._prices or b not in self._prices:
                continue

            key = self._pair_key(a, b)
            spread = self._prices[a] / self._prices[b]
            self._spread_buf[key].append(spread)

            if len(self._spread_buf[key]) < self._lookback:
                continue

            buf = self._spread_buf[key]
            spread_mean = statistics.mean(buf)
            spread_std = statistics.stdev(buf)

            if spread_std < 1e-10:
                continue

            cv = spread_std / spread_mean
            if cv > (1 - self._min_correlation):
                continue

            z = (spread - spread_mean) / spread_std

            if abs(z) < self._z_entry:
                continue

            if tick.timestamp - self._last_signal_time < self._cooldown_ms:
                continue

            self._last_signal_time = tick.timestamp
            sid = self.config.strategy_id if self.config else ""
            confidence = min(1.0, 0.4 + abs(z) / 5.0)

            signal_type = SignalType.BUY if z < -self._z_entry else SignalType.SELL

            return Signal(
                strategy_id=sid,
                symbol=a,
                signal_type=signal_type,
                price=tick.price,
                confidence=confidence,
                timestamp=tick.timestamp,
                metadata={
                    "pair": f"{a}/{b}",
                    "z_score": round(z, 4),
                    "z_stop": self._z_stop,
                    "z_target": 0,
                    "spread": round(spread, 6),
                    "spread_mean": round(spread_mean, 6),
                },
            )

        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Disable signal generation during CRISIS regime."""
        self._crisis_disabled = regime == MarketRegime.CRISIS

    def on_stop(self) -> None:
        self._crisis_disabled = False
        self._prices.clear()
        self._spread_buf.clear()

    @staticmethod
    def _pair_key(a: str, b: str) -> str:
        """Return canonical key for a pair."""
        return f"{a}|{b}"
