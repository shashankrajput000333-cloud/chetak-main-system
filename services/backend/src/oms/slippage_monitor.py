"""SlippageMonitor -- tracks execution quality.

Compares expected fill price (from OrderRequest) with actual fill price
to detect excessive slippage.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

__all__ = ["SlippageRecord", "SlippageMonitor"]


@dataclass(slots=True)
class SlippageRecord:
    order_id: str
    expected_price: float
    actual_price: float
    slippage_bps: float  # basis points


class SlippageMonitor:
    def __init__(self, alert_threshold_bps: float = 50.0) -> None:
        self._threshold = alert_threshold_bps
        self._records: list[SlippageRecord] = []

    def record_fill(self, order_id: str, expected: float, actual: float) -> SlippageRecord:
        if expected <= 0:
            slippage_bps = 0.0
        else:
            slippage_bps = abs(actual - expected) / expected * 10_000
        record = SlippageRecord(
            order_id=order_id,
            expected_price=expected,
            actual_price=actual,
            slippage_bps=slippage_bps,
        )
        self._records.append(record)
        if slippage_bps > self._threshold:
            logger.warning(
                "High slippage: %s expected=%.2f actual=%.2f (%.1f bps)",
                order_id,
                expected,
                actual,
                slippage_bps,
            )
        return record

    @property
    def avg_slippage_bps(self) -> float:
        if not self._records:
            return 0.0
        return sum(r.slippage_bps for r in self._records) / len(self._records)
