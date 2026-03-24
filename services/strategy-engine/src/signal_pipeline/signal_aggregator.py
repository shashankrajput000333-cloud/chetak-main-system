"""SignalAggregator -- combine rule-based and ML signals with weighting.

When multiple signal sources exist (strategy conditions, ML model, scanner),
the aggregator produces a single final ``Signal`` with a combined confidence
score.

Weighting scheme::

    final_confidence = (w_rules * rule_confidence + w_ml * ml_confidence)
                       / (w_rules + w_ml)

If ML inference is disabled, only rule-based confidence is used.
"""

from __future__ import annotations

import logging

from ..models import NormalizedTick, Signal, SignalType

logger = logging.getLogger(__name__)


class SignalAggregator:
    """Combine multiple signal sources into a single decision.

    Usage::

        agg = SignalAggregator(rule_weight=0.6, ml_weight=0.4, min_confidence=0.5)
        signal = agg.combine(
            strategy_id="ema_1",
            symbol="NSE:RELIANCE-EQ",
            tick=tick,
            rule_signal_type=SignalType.BUY,
            rule_confidence=0.8,
            ml_signal_type=SignalType.BUY,   # optional
            ml_confidence=0.7,               # optional
        )
    """

    def __init__(
        self,
        rule_weight: float = 0.7,
        ml_weight: float = 0.3,
        min_confidence: float = 0.5,
    ) -> None:
        self._rule_weight = rule_weight
        self._ml_weight = ml_weight
        self._min_confidence = min_confidence

    def combine(
        self,
        strategy_id: str,
        symbol: str,
        tick: NormalizedTick,
        rule_signal_type: SignalType,
        rule_confidence: float,
        ml_signal_type: SignalType | None = None,
        ml_confidence: float = 0.0,
    ) -> Signal | None:
        """Combine rule-based and ML signals.

        Returns ``None`` if the combined confidence is below threshold
        or if the final signal is HOLD.
        """
        # If ML is not available, use rule-only
        if ml_signal_type is None or ml_confidence <= 0:
            final_type = rule_signal_type
            final_confidence = rule_confidence
        else:
            # Both sources agree on direction
            if rule_signal_type == ml_signal_type:
                total = self._rule_weight + self._ml_weight
                final_confidence = (
                    self._rule_weight * rule_confidence
                    + self._ml_weight * ml_confidence
                ) / total
                final_type = rule_signal_type
            # Disagree -> use the stronger one, penalised
            elif rule_confidence >= ml_confidence:
                final_type = rule_signal_type
                final_confidence = rule_confidence * 0.7  # penalty for disagreement
            else:
                final_type = ml_signal_type
                final_confidence = ml_confidence * 0.7

        # Filter
        if final_type == SignalType.HOLD:
            return None
        if final_confidence < self._min_confidence:
            return None

        return Signal(
            strategy_id=strategy_id,
            symbol=symbol,
            signal_type=final_type,
            price=tick.price,
            confidence=round(final_confidence, 4),
            metadata={
                "rule_conf": rule_confidence,
                "ml_conf": ml_confidence,
            },
        )

    def combine_confidence(
        self,
        rule_confidence: float,
        ml_confidence: float,
    ) -> float:
        """Blend rule-based and ML confidences into a single score.

        Unlike :meth:`combine`, this returns a raw float (0.0-1.0) without
        constructing a Signal.  Used by SignalService when the aggregator is
        opted-in via ``ENGINE_USE_AGGREGATOR=true``.

        If *ml_confidence* is non-positive the rule confidence is returned
        unchanged (ML not available).
        """
        if ml_confidence <= 0:
            return float(rule_confidence)
        total = self._rule_weight + self._ml_weight
        blended = (
            self._rule_weight * rule_confidence
            + self._ml_weight * ml_confidence
        ) / total
        return max(0.0, min(1.0, blended))
