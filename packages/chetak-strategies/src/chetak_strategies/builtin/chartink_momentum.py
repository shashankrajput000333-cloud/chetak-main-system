"""ChartInk Momentum -- trades scanner-confirmed momentum stocks.

Only generates BUY signals for symbols present in the latest ChartInk scan
results.  External code calls ``set_scan_results()`` to push the symbol list;
``on_tick`` filters on that set before evaluating momentum conditions.

Entry (BUY only):
    volume_ratio > threshold AND rsi > min_rsi AND ema_9 > ema_21
    AND price > vwap

No SELL signals -- scanner picks are mostly longs.
"""
from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("chartink_momentum")
class ChartInkMomentumStrategy(BaseStrategy):
    """Momentum strategy gated by ChartInk scanner results."""

    name = "chartink_momentum"
    version = "1.0.0"
    required_indicators = (
        "volume_ratio",
        "rsi_14",
        "ema_9",
        "ema_21",
        "vwap",
        "atr_14",
    )
    regime_affinity = {
        MarketRegime.TRENDING_UP: 1.1,
        MarketRegime.TRENDING_DOWN: 0.5,
        MarketRegime.LOW_VOL_RANGE: 0.4,
        MarketRegime.HIGH_VOL_RANGE: 0.8,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._scan_symbols: set[str] = set()
        self._volume_threshold: float = 1.5
        self._min_rsi: float = 55.0
        self._target_pct: float = 1.5
        self._cooldown_ms: int = 300_000
        self._last_signal_at: dict[str, int] = {}
        self._disabled: bool = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_scan_results(self, symbols: list[str]) -> None:
        """Replace the active scan-symbol set with *symbols*."""
        self._scan_symbols = set(symbols)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._volume_threshold = config.params.get("volume_threshold", 1.5)
        self._min_rsi = config.params.get("min_rsi", 55.0)
        self._target_pct = config.params.get("target_pct", 1.5)
        self._cooldown_ms = config.params.get("cooldown_ms", 300_000)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:  # noqa: C901
        if self._disabled:
            return None

        # Gate: only trade symbols present in the latest scan
        if tick.symbol not in self._scan_symbols:
            return None

        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        vol_ratio = indicators.get("volume_ratio")
        rsi = indicators.get("rsi_14")
        ema_9 = indicators.get("ema_9")
        ema_21 = indicators.get("ema_21")
        vwap = indicators.get("vwap")

        if any(v is None for v in (vol_ratio, rsi, ema_9, ema_21, vwap)):
            return None

        # Cooldown
        now = tick.timestamp
        last = self._last_signal_at.get(tick.symbol, 0)
        if now - last < self._cooldown_ms:
            return None

        # BUY conditions
        if (
            vol_ratio > self._volume_threshold
            and rsi > self._min_rsi
            and ema_9 > ema_21
            and tick.price > vwap
        ):
            confidence = min(1.0, 0.5 + vol_ratio / 5.0)
            self._last_signal_at[tick.symbol] = now
            sid = self.config.strategy_id if self.config else ""
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "scanner": "chartink",
                    "stop": vwap,
                    "target": tick.price * (1 + self._target_pct / 100),
                },
            )

        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Disable in CRISIS; otherwise restore defaults."""
        self._disabled = regime == MarketRegime.CRISIS

    def on_stop(self) -> None:
        self._last_signal_at.clear()
        self._scan_symbols.clear()
