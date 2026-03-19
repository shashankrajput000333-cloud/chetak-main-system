"""ML Signal Strategy -- pure ML-based trading from trained models.

Uses the ModelServer to score each tick and generates signals when the
ML confidence exceeds the threshold.  No rule-based conditions -- the
model output is the sole decision driver.

Feature computation uses ``LiveFeatureComputer`` (42 pandas-ta features)
+ ``LiveMultiTFComputer`` (40 multi-timeframe features) to produce an
82-feature vector matching the training pipeline.

Parameters:
  * ``confidence_threshold``: Minimum ML confidence to act (default 0.6)
  * ``model_name``: Which model to use (default "xgboost_signal")
"""

from __future__ import annotations

import logging

import numpy as np

from ..ml.enhanced_feature_computer import LiveFeatureComputer
from ..ml.live_multi_tf_computer import LiveMultiTFComputer
from ..ml.model_server import ModelServer
from ..ml.signal_scorer import SignalScorer
from ..models import NormalizedTick, Signal, SignalType, StrategyConfig
from .base import BaseStrategy

logger = logging.getLogger(__name__)


class MLSignalStrategy(BaseStrategy):
    """Pure ML-based strategy using trained models.

    Uses ``LiveFeatureComputer`` (42) + ``LiveMultiTFComputer`` (40) = 82
    features to match the training pipeline.
    """

    name = "ml_signal"
    version = "3.0.0"
    # Declares dependency keys that engine.deploy_strategy() will inject
    required_deps: tuple[str, ...] = ("model_server", "live_multi_tf_computer")

    def __init__(
        self,
        model_server: ModelServer | None = None,
        live_multi_tf_computer: LiveMultiTFComputer | None = None,
    ) -> None:
        super().__init__()
        self._feature_computer = LiveFeatureComputer()
        self._multi_tf_computer = live_multi_tf_computer or LiveMultiTFComputer()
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
        base_features = self._feature_computer.get_features(tick.symbol)
        if base_features is None:
            return None

        # Get 40 multi-TF features (may be None if not warmed up)
        multi_tf = self._multi_tf_computer.get_features(tick.symbol)
        if multi_tf is not None:
            features = np.concatenate([base_features, multi_tf])  # (82,)
        else:
            # Pad with NaN so model input dimension is consistent
            features = np.concatenate([
                base_features, np.full(40, np.nan),
            ])  # (82,) with NaN tail

        # Replace NaN/inf for model safety
        features = np.nan_to_num(features, nan=0.0, posinf=0.0, neginf=0.0)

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
        self._multi_tf_computer.reset()
