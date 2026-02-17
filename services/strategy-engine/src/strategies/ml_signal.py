"""ML Signal Strategy -- pure ML-based trading from trained models.

Uses the ModelServer to score each tick and generates signals when the
ML confidence exceeds the threshold.  No rule-based conditions -- the
model output is the sole decision driver.

Parameters:
  * ``confidence_threshold``: Minimum ML confidence to act (default 0.6)
  * ``model_name``: Which model to use (default "xgboost_signal")
"""

from __future__ import annotations

from ..ml.feature_computer import FeatureComputer
from ..ml.model_server import ModelServer
from ..ml.signal_scorer import SignalScorer
from ..models import NormalizedTick, Signal, SignalType, StrategyConfig
from ..signal_pipeline.indicator_engine import IndicatorEngine
from .base import BaseStrategy


class MLSignalStrategy(BaseStrategy):
    """Pure ML-based strategy using trained models."""

    name = "ml_signal"
    version = "1.0.0"
    # Declares dependency keys that engine.deploy_strategy() will inject
    required_deps: tuple[str, ...] = ("model_server",)

    def __init__(self, model_server: ModelServer | None = None) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._feature_computer = FeatureComputer()
        self._model_server = model_server or ModelServer()
        self._signal_scorer = SignalScorer()
        self._confidence_threshold: float = 0.6

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._confidence_threshold = config.params.get("confidence_threshold", 0.6)
        self._signal_scorer = SignalScorer(
            confidence_threshold=self._confidence_threshold,
        )

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if not self._model_server.has_models:
            return None

        # Use shared indicators from engine, else compute locally
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        # Compute feature vector
        features = self._feature_computer.compute(indicators, tick.price)
        if features is None:
            return None

        # Run ML inference
        model_scores = self._model_server.predict(features)
        if not model_scores:
            return None

        # Score to signal
        signal_type, confidence = self._signal_scorer.score(model_scores)
        if signal_type == SignalType.HOLD:
            return None

        sid = self.config.strategy_id if self.config else ""
        return Signal(
            strategy_id=sid,
            symbol=tick.symbol,
            signal_type=signal_type,
            price=tick.price,
            confidence=confidence,
            metadata={"model_scores": model_scores},
        )

    def on_stop(self) -> None:
        pass
