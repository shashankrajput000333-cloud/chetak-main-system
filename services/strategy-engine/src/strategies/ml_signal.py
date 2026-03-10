"""ML Signal Strategy -- pure ML-based trading from trained models.

Uses the ModelServer to score each tick and generates signals when the
ML confidence exceeds the threshold.  No rule-based conditions -- the
model output is the sole decision driver.

Feature computation uses ``LiveFeatureComputer`` (42 pandas-ta features)
to match the training pipeline's ``EnhancedFeatureEngineer``.  This
ensures training-serving parity: same features, same order, same count.

Parameters:
  * ``confidence_threshold``: Minimum ML confidence to act (default 0.6)
  * ``model_name``: Which model to use (default "xgboost_signal")
"""

from __future__ import annotations

from ..ml.enhanced_feature_computer import LiveFeatureComputer
from ..ml.model_server import ModelServer
from ..ml.signal_scorer import SignalScorer
from ..models import NormalizedTick, Signal, SignalType, StrategyConfig
from .base import BaseStrategy


class MLSignalStrategy(BaseStrategy):
    """Pure ML-based strategy using trained models.

    Uses ``LiveFeatureComputer`` for 42-feature vectors that match
    the training pipeline (EnhancedFeatureEngineer).
    """

    name = "ml_signal"
    version = "2.0.0"
    # Declares dependency keys that engine.deploy_strategy() will inject
    required_deps: tuple[str, ...] = ("model_server",)

    def __init__(self, model_server: ModelServer | None = None) -> None:
        super().__init__()
        self._feature_computer = LiveFeatureComputer()
        self._model_server = model_server or ModelServer()
        self._signal_scorer = SignalScorer()
        self._confidence_threshold: float = 0.6
        # Deferred outcome evaluation: {symbol: (model_type, score, price)}
        self._last_predictions: dict[str, tuple[str, float, float]] = {}

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._confidence_threshold = config.params.get("confidence_threshold", 0.6)
        self._signal_scorer = SignalScorer(
            confidence_threshold=self._confidence_threshold,
        )

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if not self._model_server.has_models:
            return None

        # Feed tick to rolling candle buffer (closes candle on minute boundary)
        self._feature_computer.update(tick)

        # Get cached 42-feature vector (recomputed only on candle close)
        features = self._feature_computer.get_features(tick.symbol)
        if features is None:
            return None

        # Run ML inference
        model_scores = self._model_server.predict(features)
        if not model_scores:
            return None

        # Evaluate previous prediction for this symbol (deferred outcome)
        prev = self._last_predictions.get(tick.symbol)
        if prev is not None:
            model_type, predicted_score, prev_price = prev
            actual_direction = tick.price - prev_price
            self._model_server.record_outcome(model_type, predicted_score, actual_direction)

        # Store current prediction for next-tick evaluation
        for model_type, score in model_scores.items():
            self._last_predictions[tick.symbol] = (model_type, score, tick.price)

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
        self._feature_computer.reset()
