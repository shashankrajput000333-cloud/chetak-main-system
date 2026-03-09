"""MetaLabeler — secondary ML model that gates primary strategy signals.

Decides "Should I trade this signal?" based on ML confidence, regime,
win rate, and volatility.  Pure Q-Logic: zero infra imports.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from chetak_config_common.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class MetaLabelResult:
    """Result of the meta-labeling evaluation."""

    should_trade: bool
    confidence: float
    reasoning: str
    model_version: str = ""


class MetaLabeler:
    """Signal gate that uses a secondary classifier to filter strategy signals.

    When active (model loaded + sufficient trade history), it evaluates each
    signal through ``predict_proba`` and only allows signals whose predicted
    probability of success exceeds *confidence_threshold*.

    When inactive (no model or insufficient trades), signals pass through
    unmodified.
    """

    def __init__(
        self,
        confidence_threshold: float = 0.5,
        min_trades: int = 200,
    ) -> None:
        self._confidence_threshold = confidence_threshold
        self._min_trades = min_trades
        self._model: object | None = None
        self._model_version: str = ""
        self._trade_count: int = 0

    # ── Properties ──────────────────────────────────────────────────────

    @property
    def is_active(self) -> bool:
        """True when model is loaded AND enough trades have been observed."""
        return self._model is not None and self._trade_count >= self._min_trades

    # ── Configuration ───────────────────────────────────────────────────

    def load_model(self, model: object, version: str) -> None:
        """Load a trained meta-labeling model."""
        self._model = model
        self._model_version = version
        logger.info("MetaLabeler model loaded: %s", version)

    def set_trade_count(self, count: int) -> None:
        """Update the observed trade count (used for warm-up guard)."""
        self._trade_count = count

    # ── Evaluation ──────────────────────────────────────────────────────

    def evaluate(
        self,
        signal: object,
        features: np.ndarray,
        regime: str,
        strategy_win_rate: float,
        volatility: float,
    ) -> MetaLabelResult:
        """Evaluate whether a signal should be traded.

        Returns a passthrough result (should_trade=True) when:
        - No model is loaded
        - Trade count is below *min_trades* warm-up threshold

        Otherwise queries the model and gates on *confidence_threshold*.
        """
        if self._model is None:
            return MetaLabelResult(
                should_trade=True,
                confidence=1.0,
                reasoning="No meta model loaded — passthrough",
            )

        if self._trade_count < self._min_trades:
            return MetaLabelResult(
                should_trade=True,
                confidence=1.0,
                reasoning=(
                    f"Warm-up: {self._trade_count}/{self._min_trades} trades — passthrough"
                ),
            )

        try:
            meta_features = self._build_meta_features(
                features, regime, strategy_win_rate, volatility,
            )
            proba = self._model.predict_proba(meta_features.reshape(1, -1))  # type: ignore[union-attr]
            confidence = float(proba[0][1])  # P(class=1)
            should_trade = confidence >= self._confidence_threshold
            return MetaLabelResult(
                should_trade=should_trade,
                confidence=confidence,
                reasoning=(
                    f"Meta confidence {confidence:.3f} "
                    f"{'≥' if should_trade else '<'} "
                    f"threshold {self._confidence_threshold}"
                ),
                model_version=self._model_version,
            )
        except Exception:
            logger.exception("MetaLabeler prediction error — passthrough")
            return MetaLabelResult(
                should_trade=True,
                confidence=1.0,
                reasoning="Prediction error — passthrough",
            )

    # ── Internal ────────────────────────────────────────────────────────

    @staticmethod
    def _build_meta_features(
        features: np.ndarray,
        regime: str,
        strategy_win_rate: float,
        volatility: float,
    ) -> np.ndarray:
        """Concatenate base features with regime/win-rate/volatility context."""
        regime_map: dict[str, int] = {
            "low_vol": 0,
            "trending": 1,
            "high_vol": 2,
            "crisis": 3,
        }
        regime_code = regime_map.get(regime, 0)
        return np.concatenate([
            features,
            np.array([regime_code, strategy_win_rate, volatility], dtype=np.float64),
        ])
