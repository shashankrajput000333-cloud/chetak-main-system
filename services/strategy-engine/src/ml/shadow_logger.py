"""Shadow logger — logs pyramid predictions without executing orders.

Used in ALPHA_PYRAMID_MODE=shadow to compare full-pyramid predictions
against baseline without risking real capital.

Logs: symbol, timestamp, baseline_prediction, pyramid_prediction,
feature_count, feature_version.

QCLAW: Q-Adapter layer (Redis write for persistence).
"""
from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ShadowPrediction:
    """Single shadow prediction record."""

    symbol: str
    timestamp: str
    baseline_score: float
    pyramid_score: float
    feature_count: int


class ShadowLogger:
    """Logs shadow predictions for pyramid mode comparison."""

    def __init__(self, max_buffer: int = 10000) -> None:
        self._buffer: deque[ShadowPrediction] = deque(maxlen=max_buffer)
        self._count = 0

    def log(
        self,
        symbol: str,
        baseline_score: float,
        pyramid_score: float,
        feature_count: int = 0,
    ) -> None:
        """Record a shadow prediction."""
        pred = ShadowPrediction(
            symbol=symbol,
            timestamp=datetime.now(tz=UTC).isoformat(),
            baseline_score=baseline_score,
            pyramid_score=pyramid_score,
            feature_count=feature_count,
        )
        self._buffer.append(pred)
        self._count += 1

        if self._count % 1000 == 0:
            logger.info(
                "Shadow logger: %d predictions buffered (latest: %s)",
                self._count, symbol,
            )

    @property
    def count(self) -> int:
        """Total predictions logged this session."""
        return self._count

    def get_summary(self) -> dict:
        """Compute comparison summary from buffered predictions."""
        if not self._buffer:
            return {"count": 0, "agreement_rate": 0.0}

        agreements = 0
        for pred in self._buffer:
            # Agreement = both predict same direction (positive/negative)
            if (pred.baseline_score >= 0.5) == (pred.pyramid_score >= 0.5):
                agreements += 1

        return {
            "count": len(self._buffer),
            "total_logged": self._count,
            "agreement_rate": agreements / len(self._buffer),
            "avg_baseline": sum(p.baseline_score for p in self._buffer) / len(self._buffer),
            "avg_pyramid": sum(p.pyramid_score for p in self._buffer) / len(self._buffer),
        }

    def reset(self) -> None:
        """Clear buffer and reset count."""
        self._buffer.clear()
        self._count = 0
