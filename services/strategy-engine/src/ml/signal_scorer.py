"""SignalScorer -- combine ML model scores into a signal type + confidence.

Takes raw model scores (in [-1, 1] range) and converts them to a
``SignalType`` with confidence level.  Supports multi-model ensembling.

Score interpretation:
  * score > +threshold  -> BUY
  * score < -threshold  -> SELL
  * |score| < threshold -> HOLD
"""

from __future__ import annotations

import logging

from ..models import SignalType

logger = logging.getLogger(__name__)


class SignalScorer:
    """Convert raw ML scores to signal type + confidence.

    Usage::

        scorer = SignalScorer(confidence_threshold=0.6)
        signal_type, confidence = scorer.score({"xgboost_signal": 0.7, "lightgbm_signal": 0.65})
    """

    def __init__(
        self,
        confidence_threshold: float = 0.6,
        buy_threshold: float = 0.3,
        sell_threshold: float = -0.3,
    ) -> None:
        self._confidence_threshold = confidence_threshold
        self._buy_threshold = buy_threshold
        self._sell_threshold = sell_threshold

    def score(
        self, model_scores: dict[str, float]
    ) -> tuple[SignalType, float]:
        """Ensemble model scores into a single signal.

        Returns:
            (signal_type, confidence) where confidence is in [0, 1].
        """
        if not model_scores:
            return SignalType.HOLD, 0.0

        # Simple average ensemble
        avg_score = sum(model_scores.values()) / len(model_scores)

        # Map to signal type
        if avg_score > self._buy_threshold:
            signal_type = SignalType.BUY
            # Confidence: how far above threshold, normalised to [0, 1]
            confidence = min(1.0, (avg_score - self._buy_threshold) / (1.0 - self._buy_threshold))
        elif avg_score < self._sell_threshold:
            signal_type = SignalType.SELL
            confidence = min(1.0, (self._sell_threshold - avg_score) / (1.0 + self._sell_threshold))
        else:
            return SignalType.HOLD, abs(avg_score)

        if confidence < self._confidence_threshold:
            return SignalType.HOLD, confidence

        return signal_type, confidence
