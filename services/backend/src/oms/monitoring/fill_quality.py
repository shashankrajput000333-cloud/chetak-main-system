"""Fill Quality Scorer -- rolling fill quality analysis per broker+symbol.

Aggregates per-fill slippage, latency, and fill rates into a composite
quality score (0-100).  Detects broker degradation for alerting.

Wired into FillTracker.record_fill() and DailyOrchestrator._post_market().
"""
from __future__ import annotations

import logging
import time
from collections import deque
from dataclasses import dataclass, field
from decimal import Decimal

logger = logging.getLogger(__name__)

__all__ = ["FillQualityScore", "FillQualityScorer"]

# Rolling window size (max samples per broker+symbol)
_WINDOW_SIZE = 500


@dataclass(slots=True)
class FillQualityScore:
    """Snapshot of fill quality for a broker+symbol pair."""

    broker_id: str
    symbol: str
    avg_slippage_bps: Decimal
    fill_rate: float           # fills / (fills + rejects)
    avg_latency_ms: float      # order_submit -> fill_received
    score: float               # 0-100 composite
    sample_count: int
    period: str = "rolling"    # "rolling" or "1d"


@dataclass(slots=True)
class _FillSample:
    """Single fill observation."""

    slippage_bps: Decimal
    latency_ms: float
    was_filled: bool
    timestamp: float = field(default_factory=time.monotonic)


class FillQualityScorer:
    """Rolling window fill quality analysis per broker+symbol.

    Usage::

        scorer = FillQualityScorer()
        scorer.record_fill("fyers", "RELIANCE", Decimal("5.2"), 120.0, True)
        score = scorer.get_score("fyers", "RELIANCE")
        degraded = scorer.get_degraded_brokers(threshold=50.0)
    """

    def __init__(self, window_size: int = _WINDOW_SIZE) -> None:
        self._window_size = window_size
        self._samples: dict[str, deque[_FillSample]] = {}

    @staticmethod
    def _key(broker_id: str, symbol: str) -> str:
        return f"{broker_id}:{symbol}"

    def record_fill(
        self,
        broker_id: str,
        symbol: str,
        slippage_bps: Decimal,
        latency_ms: float,
        was_filled: bool,
    ) -> None:
        """Record a fill/reject observation for quality scoring."""
        key = self._key(broker_id, symbol)
        if key not in self._samples:
            self._samples[key] = deque(maxlen=self._window_size)
        self._samples[key].append(
            _FillSample(
                slippage_bps=slippage_bps,
                latency_ms=latency_ms,
                was_filled=was_filled,
            )
        )

    def get_score(self, broker_id: str, symbol: str) -> FillQualityScore:
        """Compute composite fill quality score for a broker+symbol pair."""
        key = self._key(broker_id, symbol)
        samples = self._samples.get(key)

        if not samples:
            return FillQualityScore(
                broker_id=broker_id,
                symbol=symbol,
                avg_slippage_bps=Decimal("0"),
                fill_rate=1.0,
                avg_latency_ms=0.0,
                score=100.0,
                sample_count=0,
            )

        filled = [s for s in samples if s.was_filled]
        total = len(samples)
        fill_count = len(filled)

        # Averages (only from filled orders)
        avg_slip = (
            sum(s.slippage_bps for s in filled) / Decimal(str(fill_count))
            if fill_count > 0
            else Decimal("0")
        )
        avg_lat = (
            sum(s.latency_ms for s in filled) / fill_count
            if fill_count > 0
            else 0.0
        )
        fill_rate = fill_count / total if total > 0 else 1.0

        # Composite score (0-100):
        #   40% fill rate
        #   30% slippage (lower = better, capped at 50 bps)
        #   30% latency (lower = better, capped at 1000ms)
        # When no fills exist, slippage/latency are unmeasurable → scored as 0
        fill_rate_score = fill_rate * 100.0
        if fill_count > 0:
            slip_score = max(0.0, 100.0 - float(avg_slip) * 2.0)  # 50bps -> 0
            lat_score = max(0.0, 100.0 - (avg_lat / 10.0))  # 1000ms -> 0
        else:
            slip_score = 0.0
            lat_score = 0.0

        composite = (
            0.40 * fill_rate_score
            + 0.30 * slip_score
            + 0.30 * lat_score
        )

        return FillQualityScore(
            broker_id=broker_id,
            symbol=symbol,
            avg_slippage_bps=round(avg_slip, 2),
            fill_rate=round(fill_rate, 4),
            avg_latency_ms=round(avg_lat, 2),
            score=round(min(100.0, max(0.0, composite)), 2),
            sample_count=total,
        )

    def get_degraded_brokers(self, threshold: float = 50.0) -> list[FillQualityScore]:
        """Return all broker+symbol pairs with quality score below threshold."""
        degraded: list[FillQualityScore] = []
        seen_keys: set[str] = set()
        for key in self._samples:
            parts = key.split(":", 1)
            if len(parts) != 2:
                continue
            broker_id, symbol = parts
            if key in seen_keys:
                continue
            seen_keys.add(key)
            score = self.get_score(broker_id, symbol)
            if score.score < threshold and score.sample_count > 0:
                degraded.append(score)
        return degraded

    def get_all_scores(self) -> list[FillQualityScore]:
        """Return scores for all tracked broker+symbol pairs."""
        scores: list[FillQualityScore] = []
        for key in self._samples:
            parts = key.split(":", 1)
            if len(parts) != 2:
                continue
            broker_id, symbol = parts
            scores.append(self.get_score(broker_id, symbol))
        return scores

    def reset_daily(self) -> None:
        """Clear all samples for a fresh day."""
        self._samples.clear()
