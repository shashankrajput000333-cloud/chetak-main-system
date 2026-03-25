"""MACD Momentum Strategy -- crossover with volume confirmation.

Entry BUY:  MACD crosses above signal AND volume_ratio > threshold
Entry SELL: MACD crosses below signal
Confidence: proportional to MACD histogram magnitude.
"""
from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("macd_momentum")
class MACDMomentumStrategy(BaseStrategy):
    """MACD crossover with volume confirmation for momentum entries."""

    name = "macd_momentum"
    version = "2.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 0.15,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._volume_threshold: float = 1.2
        self._min_interval_ms: int = 300_000
        self._last_signal_at: dict[str, int] = {}
        self._prev_macd_above: dict[str, bool | None] = {}
        self._fast_period: int = 12
        self._slow_period: int = 26
        self._signal_period: int = 9
        self._disabled: bool = False
        self._use_atr_stops: bool = False
        self._atr_stop_mult: float = 2.0
        self._atr_target_mult: float = 3.0
        self._use_triple_ema_filter: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._volume_threshold = config.params.get("volume_threshold", 1.2)
        self._min_interval_ms = config.params.get("min_signal_interval_ms", 300_000)
        self._fast_period = config.params.get("fast_period", 12)
        self._slow_period = config.params.get("slow_period", 26)
        self._signal_period = config.params.get("signal_period", 9)
        self._use_atr_stops = config.params.get("use_atr_stops", False)
        self._atr_stop_mult = config.params.get("atr_stop_mult", 2.0)
        self._atr_target_mult = config.params.get("atr_target_mult", 3.0)
        self._use_triple_ema_filter = config.params.get("use_triple_ema_filter", False)

    def _passes_triple_ema_filter(self, indicators: dict, signal_type: SignalType) -> bool:
        """Check triple EMA alignment. Returns True if signal passes filter."""
        if not self._use_triple_ema_filter:
            return True
        ema_9 = indicators.get("ema_9")
        ema_21 = indicators.get("ema_21")
        sma_50 = indicators.get("sma_50")
        if ema_9 is None or ema_21 is None:
            return True  # Missing data = don't block
        if signal_type == SignalType.BUY:
            if ema_9 <= ema_21:
                return False
            if sma_50 is not None and ema_21 <= sma_50:
                return False
        elif signal_type == SignalType.SELL:
            if ema_9 >= ema_21:
                return False
            if sma_50 is not None and ema_21 >= sma_50:
                return False
        return True

    def _build_atr_metadata(self, indicators: dict, price: float, signal_type: SignalType) -> dict:
        """Build ATR-based stop_loss / take_profit metadata if feature enabled."""
        metadata: dict[str, Any] = {}
        if not self._use_atr_stops:
            return metadata
        atr = indicators.get("atr_14", 0.0)
        if atr > 0:
            if signal_type == SignalType.BUY:
                metadata["stop_loss"] = price - self._atr_stop_mult * atr
                metadata["take_profit"] = price + self._atr_target_mult * atr
            else:
                metadata["stop_loss"] = price + self._atr_stop_mult * atr
                metadata["take_profit"] = price - self._atr_target_mult * atr
        return metadata

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if getattr(self, "_disabled", False):
            return None
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        macd = indicators.get("macd")
        macd_signal = indicators.get("macd_signal")
        macd_histogram = indicators.get("macd_histogram")
        volume_ratio = indicators.get("volume_ratio")

        if macd is None or macd_signal is None or macd_histogram is None:
            return None

        macd_above = macd > macd_signal
        prev = self._prev_macd_above.get(tick.symbol)
        self._prev_macd_above[tick.symbol] = macd_above

        # Need previous state to detect crossover
        if prev is None:
            return None

        # Cooldown check
        now = tick.timestamp
        last = self._last_signal_at.get(tick.symbol, 0)
        if now - last < self._min_interval_ms:
            return None

        sid = self.config.strategy_id if self.config else ""

        # BUY: MACD crosses above signal with volume confirmation
        if macd_above and not prev:
            vol = volume_ratio if volume_ratio is not None else 0.0
            if vol < self._volume_threshold:
                return None
            if not self._passes_triple_ema_filter(indicators, SignalType.BUY):
                return None
            confidence = min(1.0, abs(macd_histogram) * 10)
            self._last_signal_at[tick.symbol] = now
            metadata: dict[str, Any] = {
                "macd": macd,
                "macd_signal": macd_signal,
                "histogram": macd_histogram,
                "volume_ratio": vol,
            }
            metadata.update(self._build_atr_metadata(indicators, tick.price, SignalType.BUY))
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=confidence,
                metadata=metadata,
            )

        # SELL: MACD crosses below signal (no volume requirement)
        if not macd_above and prev:
            if not self._passes_triple_ema_filter(indicators, SignalType.SELL):
                return None
            confidence = min(1.0, abs(macd_histogram) * 10)
            self._last_signal_at[tick.symbol] = now
            metadata = {
                "macd": macd,
                "macd_signal": macd_signal,
                "histogram": macd_histogram,
            }
            metadata.update(self._build_atr_metadata(indicators, tick.price, SignalType.SELL))
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=confidence,
                metadata=metadata,
            )

        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Adjust MACD periods and ATR multipliers based on market regime.

        CRISIS: Disable strategy entirely.
        LOW_VOL_RANGE: Widen periods (16, 34, 12) to filter noise.
        HIGH_VOL_RANGE: Widen ATR stop/target multipliers by 50% (if enabled).
        TRENDING_UP/DOWN: Tighten periods (10, 22, 7) for faster reaction;
                          restore ATR multipliers to config defaults.
        Other: Restore config defaults.
        """
        self._disabled = regime == MarketRegime.CRISIS
        if self._disabled:
            return

        cfg = self.config.params if self.config else {}
        if regime == MarketRegime.LOW_VOL_RANGE:
            self._fast_period = 16
            self._slow_period = 34
            self._signal_period = 12
        elif regime in (MarketRegime.TRENDING_UP, MarketRegime.TRENDING_DOWN):
            self._fast_period = 10
            self._slow_period = 22
            self._signal_period = 7
            # Restore ATR multipliers to config defaults on trend regimes
            self._atr_stop_mult = cfg.get("atr_stop_mult", 2.0)
            self._atr_target_mult = cfg.get("atr_target_mult", 3.0)
        else:
            self._fast_period = cfg.get("fast_period", 12)
            self._slow_period = cfg.get("slow_period", 26)
            self._signal_period = cfg.get("signal_period", 9)

        # HIGH_VOL_RANGE: widen ATR stops by 50% for wider breathing room
        if regime == MarketRegime.HIGH_VOL_RANGE and self._use_atr_stops:
            self._atr_stop_mult = cfg.get("atr_stop_mult", 2.0) * 1.5
            self._atr_target_mult = cfg.get("atr_target_mult", 3.0) * 1.5

    def on_stop(self) -> None:
        self._prev_macd_above.clear()
        self._last_signal_at.clear()
