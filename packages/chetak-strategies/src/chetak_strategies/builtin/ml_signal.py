"""ML Signal Strategy -- uses FeatureComputer + external ModelServer.

This strategy is a thin wrapper: compute features, call model, emit signal.
The actual model server is injected at runtime by Pod 6.
"""

from __future__ import annotations

from typing import Any, Protocol

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


class ModelServer(Protocol):
    """Protocol for ML model inference (injected at runtime)."""

    def predict(self, features: Any) -> tuple[float, float]:
        """Return (prediction, confidence)."""
        ...


@register_strategy("ml_signal")
class MLSignalStrategy(BaseStrategy):
    """ML-based signal generation using FeatureComputer."""

    name = "ml_signal"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 0.8,
        MarketRegime.HIGH_VOL_RANGE: 0.8,
        MarketRegime.TRENDING_UP: 0.8,
        MarketRegime.TRENDING_DOWN: 0.8,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._model_server: ModelServer | None = None
        self._confidence_threshold: float = 0.6
        self._disabled: bool = False

    def set_model_server(self, server: ModelServer) -> None:
        """Inject the ML model server (called by StrategyExecutionEngine)."""
        self._model_server = server

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._confidence_threshold = config.params.get("confidence_threshold", 0.6)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if getattr(self, "_disabled", False):
            return None
        if self._model_server is None:
            return None

        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        sid = self.config.strategy_id if self.config else ""

        try:
            prediction, confidence = self._model_server.predict(indicators)
        except Exception:
            return None

        if confidence < self._confidence_threshold:
            return None

        signal_type = SignalType.BUY if prediction > 0 else SignalType.SELL
        return Signal(
            strategy_id=sid,
            symbol=tick.symbol,
            signal_type=signal_type,
            price=tick.price,
            confidence=confidence,
            metadata={"prediction": prediction},
        )

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Adjust ML confidence threshold based on market regime.

        CRISIS: Disable strategy entirely.
        LOW_VOL_RANGE: Raise confidence threshold (+0.1) for stricter filtering.
        Other: Restore config defaults.
        """
        self._disabled = regime == MarketRegime.CRISIS
        if self._disabled:
            return

        cfg = self.config.params if self.config else {}
        default_thresh = cfg.get("confidence_threshold", 0.6)

        if regime == MarketRegime.LOW_VOL_RANGE:
            self._confidence_threshold = default_thresh + 0.1
        else:
            self._confidence_threshold = default_thresh

    def on_stop(self) -> None:
        self._model_server = None
