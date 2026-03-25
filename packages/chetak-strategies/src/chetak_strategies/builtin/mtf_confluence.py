"""Multi-Timeframe Confluence Strategy -- trades when 1m+5m+15m EMAs all align.

BULLISH: ema_9 > ema_21 on ALL three timeframes, RSI > 50 on 1m+5m,
         MACD histogram > 0, volume above threshold, ADX above minimum.
BEARISH: all conditions reversed.
"""

from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy

_REQUIRED_KEYS = (
    "ema_9", "ema_21",
    "ema_9_5m", "ema_21_5m",
    "ema_9_15m", "ema_21_15m",
    "rsi_14", "rsi_14_5m",
    "macd_histogram",
    "volume_ratio",
    "adx_14",
    "atr_14",
)


@register_strategy("mtf_confluence")
class MTFConfluenceStrategy(BaseStrategy):
    """Multi-Timeframe Confluence -- 1m+5m+15m EMA alignment."""

    name = "mtf_confluence"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.TRENDING_UP: 1.2,
        MarketRegime.TRENDING_DOWN: 1.2,
        MarketRegime.LOW_VOL_RANGE: 0.2,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._min_volume_ratio: float = 1.0
        self._min_adx: float = 20.0
        self._cooldown_ms: int = 300_000
        self._last_signal_at: dict[str, int] = {}

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._min_volume_ratio = config.params.get("min_volume_ratio", 1.0)
        self._min_adx = config.params.get("min_adx", 20.0)
        self._cooldown_ms = config.params.get("cooldown_ms", 300_000)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        # All required keys must be present
        vals: dict[str, float] = {}
        for key in _REQUIRED_KEYS:
            v = indicators.get(key)
            if v is None:
                return None
            vals[key] = v

        # Filter: ADX and volume
        if vals["adx_14"] < self._min_adx:
            return None
        if vals["volume_ratio"] < self._min_volume_ratio:
            return None

        # Cooldown
        now = tick.timestamp
        last = self._last_signal_at.get(tick.symbol, 0)
        if now - last < self._cooldown_ms:
            return None

        # Detect alignment
        bullish_1m = vals["ema_9"] > vals["ema_21"]
        bullish_5m = vals["ema_9_5m"] > vals["ema_21_5m"]
        bullish_15m = vals["ema_9_15m"] > vals["ema_21_15m"]

        bearish_1m = vals["ema_9"] < vals["ema_21"]
        bearish_5m = vals["ema_9_5m"] < vals["ema_21_5m"]
        bearish_15m = vals["ema_9_15m"] < vals["ema_21_15m"]

        macd_h = vals["macd_histogram"]
        atr = vals["atr_14"]
        sid = self.config.strategy_id if self.config else ""
        confidence = min(1.0, 0.5 + abs(macd_h) / 4.0)

        if (
            bullish_1m and bullish_5m and bullish_15m
            and vals["rsi_14"] > 50
            and vals["rsi_14_5m"] > 50
            and macd_h > 0
        ):
            self._last_signal_at[tick.symbol] = now
            sig = Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "alignment": "bullish_3tf",
                    "stop": tick.price - atr,
                    "target": tick.price + 2 * atr,
                },
            )
            return self._apply_sector_adjustment(sig)

        if (
            bearish_1m and bearish_5m and bearish_15m
            and vals["rsi_14"] < 50
            and vals["rsi_14_5m"] < 50
            and macd_h < 0
        ):
            self._last_signal_at[tick.symbol] = now
            sig = Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "alignment": "bearish_3tf",
                    "stop": tick.price + atr,
                    "target": tick.price - 2 * atr,
                },
            )
            return self._apply_sector_adjustment(sig)

        return None

    def _apply_sector_adjustment(self, signal: Signal) -> Signal:
        """Reduce confidence by 15% in lagging/weakening sectors."""
        sector_phase = getattr(self, "_current_sector_phase", None)
        if sector_phase in ("lagging", "weakening"):
            signal.confidence = max(0.0, min(1.0, signal.confidence * 0.85))
        return signal

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Tighten ADX filter in ranging markets, loosen in trends."""
        if regime in (MarketRegime.TRENDING_UP, MarketRegime.TRENDING_DOWN):
            self._min_adx = 18.0
        elif regime == MarketRegime.LOW_VOL_RANGE:
            self._min_adx = 25.0
        else:
            self._min_adx = 20.0

    def on_stop(self) -> None:
        self._last_signal_at.clear()
