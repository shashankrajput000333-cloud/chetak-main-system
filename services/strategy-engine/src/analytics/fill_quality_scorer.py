"""Fill Quality Scorer -- measures execution quality per fill.

Metrics:
  * slippage_bps: basis points between signal price and fill price
  * time_to_fill_ms: latency from signal to fill
"""
from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class FillQuality:
    """Single fill quality measurement."""

    strategy_id: str
    symbol: str
    slippage_bps: float
    time_to_fill_ms: int
    side: str


class FillQualityScorer:
    """Compute and track fill quality metrics."""

    def __init__(self) -> None:
        self._scores: dict[str, list[FillQuality]] = defaultdict(list)

    def compute_slippage_bps(
        self,
        signal_price: float,
        fill_price: float,
        side: str,
    ) -> float:
        """Compute slippage in basis points. Positive = worse execution."""
        if signal_price <= 0:
            return 0.0
        if side == "BUY":
            return (fill_price - signal_price) / signal_price * 10_000
        return (signal_price - fill_price) / signal_price * 10_000

    def compute_time_to_fill(self, signal_ts: int, fill_ts: int) -> int:
        """Compute time from signal to fill in milliseconds."""
        return fill_ts - signal_ts

    def record(self, quality: FillQuality) -> None:
        """Record a fill quality measurement."""
        self._scores[quality.strategy_id].append(quality)

    def get_avg_slippage(self, strategy_id: str) -> float:
        """Get average slippage in bps for a strategy."""
        scores = self._scores.get(strategy_id, [])
        if not scores:
            return 0.0
        return sum(s.slippage_bps for s in scores) / len(scores)

    def get_avg_time_to_fill(self, strategy_id: str) -> float:
        """Get average time to fill in ms for a strategy."""
        scores = self._scores.get(strategy_id, [])
        if not scores:
            return 0.0
        return sum(s.time_to_fill_ms for s in scores) / len(scores)

    def reset_daily(self) -> None:
        """Reset daily scores."""
        self._scores.clear()
