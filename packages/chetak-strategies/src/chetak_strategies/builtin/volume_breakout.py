"""Volume Breakout Strategy -- momentum entry on high-volume price breakouts.

Entry: New 20-bar high + volume_ratio > 2.0 + RSI > 50 + ADX > 18 -> BUY
       New 20-bar low  + volume_ratio > 2.0 + RSI < 50 + ADX > 18 -> SELL

Uses volume_ratio indicator as primary filter. Requires sustained trend
(ADX) and directional confirmation (RSI) alongside volume surge.
"""
from __future__ import annotations

from collections import deque
from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("volume_breakout")
class VolumeBreakoutStrategy(BaseStrategy):
    """Breakout strategy using volume surge + new highs/lows."""

    name = "volume_breakout"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.TRENDING_UP: 1.1,
        MarketRegime.TRENDING_DOWN: 1.1,
        MarketRegime.LOW_VOL_RANGE: 0.3,
        MarketRegime.HIGH_VOL_RANGE: 0.7,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._lookback: int = 20
        self._volume_threshold: float = 2.0
        self._min_adx: float = 18.0
        self._cooldown_ms: int = 300_000
        self._last_signal_at: dict[str, int] = {}
        self._price_high_buf: dict[str, deque[float]] = {}
        self._price_low_buf: dict[str, deque[float]] = {}
        self._disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._lookback = config.params.get("lookback", 20)
        self._volume_threshold = config.params.get("volume_threshold", 2.0)
        self._min_adx = config.params.get("min_adx", 18.0)
        self._cooldown_ms = config.params.get("cooldown_ms", 300_000)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if getattr(self, "_disabled", False):
            return None
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        # Append price to buffers
        sym = tick.symbol
        if sym not in self._price_high_buf:
            self._price_high_buf[sym] = deque(maxlen=self._lookback)
            self._price_low_buf[sym] = deque(maxlen=self._lookback)

        high_buf = self._price_high_buf[sym]
        low_buf = self._price_low_buf[sym]
        high_buf.append(tick.price)
        low_buf.append(tick.price)

        # Need full lookback window before signaling
        if len(high_buf) < self._lookback:
            return None

        # Required indicators
        vol_ratio = indicators.get("volume_ratio")
        rsi = indicators.get("rsi_14")
        adx = indicators.get("adx_14")
        atr = indicators.get("atr_14")

        if vol_ratio is None or rsi is None or adx is None or atr is None:
            return None

        # Volume filter
        if vol_ratio < self._volume_threshold:
            return None

        # Trend strength filter
        if adx < self._min_adx:
            return None

        # Cooldown
        now = tick.timestamp
        last = self._last_signal_at.get(sym, 0)
        if now - last < self._cooldown_ms:
            return None

        sid = self.config.strategy_id if self.config else ""
        confidence = min(1.0, 0.4 + vol_ratio / 5.0)

        # Check for new high (BUY)
        prev_high = max(list(high_buf)[:-1])
        if tick.price > prev_high and rsi > 50:
            self._last_signal_at[sym] = now
            return Signal(
                strategy_id=sid,
                symbol=sym,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "volume_ratio": vol_ratio,
                    "adx": adx,
                    "stop": tick.price - 1.5 * atr,
                    "target": tick.price + 3.0 * atr,
                },
            )

        # Check for new low (SELL)
        prev_low = min(list(low_buf)[:-1])
        if tick.price < prev_low and rsi < 50:
            self._last_signal_at[sym] = now
            return Signal(
                strategy_id=sid,
                symbol=sym,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "volume_ratio": vol_ratio,
                    "adx": adx,
                    "stop": tick.price + 1.5 * atr,
                    "target": tick.price - 3.0 * atr,
                },
            )

        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Adjust volume threshold based on market regime.

        CRISIS: Disable strategy entirely.
        LOW_VOL_RANGE: Require 3x volume (higher bar for false breakouts).
        TRENDING_UP/DOWN: Use default volume threshold.
        Other: Restore config defaults.
        """
        self._disabled = regime == MarketRegime.CRISIS
        if self._disabled:
            return

        cfg = self.config.params if self.config else {}
        default_vol = cfg.get("volume_threshold", 2.0)

        if regime == MarketRegime.LOW_VOL_RANGE:
            self._volume_threshold = default_vol * 1.5
        else:
            self._volume_threshold = default_vol

    def on_stop(self) -> None:
        self._last_signal_at.clear()
        self._price_high_buf.clear()
        self._price_low_buf.clear()
