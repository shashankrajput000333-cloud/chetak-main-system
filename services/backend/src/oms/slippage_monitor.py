"""SlippageMonitor -- tracks execution quality with advanced models.

Compares expected fill price (from OrderRequest) with actual fill price
to detect excessive slippage. Includes volume-based and time-of-day models.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass

logger = logging.getLogger(__name__)

__all__ = [
    "SlippageRecord", "SlippageMonitor",
    "VolumeSlippageModel", "MarketImpactModel",
]


@dataclass(slots=True)
class SlippageRecord:
    order_id: str
    expected_price: float
    actual_price: float
    slippage_bps: float  # basis points


class VolumeSlippageModel:
    """Volume-based slippage: higher order-to-volume ratio = more slippage.

    slippage_bps = base_bps * (order_qty / avg_volume) ^ power

    Time-of-day adjustment: 1.5x at open (9:15-9:30), 1.3x at close (15:15-15:30).
    """

    def __init__(
        self,
        base_bps: float = 5.0,
        power: float = 0.5,
    ) -> None:
        self._base_bps = base_bps
        self._power = power

    def estimate(
        self,
        order_qty: int,
        avg_daily_volume: float,
        hour: int = 12,
        minute: int = 0,
    ) -> float:
        """Return estimated slippage in basis points."""
        if avg_daily_volume <= 0 or order_qty <= 0:
            return self._base_bps

        ratio = order_qty / avg_daily_volume
        slippage = self._base_bps * (ratio ** self._power)

        # Time-of-day multiplier
        tod_mult = self._time_of_day_multiplier(hour, minute)
        return slippage * tod_mult

    @staticmethod
    def _time_of_day_multiplier(hour: int, minute: int) -> float:
        """Higher slippage at market open and close."""
        total_min = hour * 60 + minute
        # Market open: 9:15-9:30 IST
        if 555 <= total_min <= 570:
            return 1.5
        # Market close: 15:15-15:30 IST
        if 915 <= total_min <= 930:
            return 1.3
        # First 30 min: 9:30-9:45
        if 570 <= total_min <= 585:
            return 1.2
        return 1.0


class MarketImpactModel:
    """Square-root market impact model.

    impact = sigma * sqrt(order_qty / average_daily_volume)

    Based on Almgren-Chriss framework. Returns impact as a fraction of price.
    """

    def estimate_impact(
        self,
        sigma: float,
        order_qty: int,
        avg_daily_volume: float,
    ) -> float:
        """Return price impact as a fraction (e.g., 0.001 = 0.1%).

        Args:
            sigma: Daily price volatility (fraction, e.g. 0.02 for 2%).
            order_qty: Order quantity.
            avg_daily_volume: Average daily traded volume.
        """
        if avg_daily_volume <= 0 or order_qty <= 0 or sigma <= 0:
            return 0.0
        return sigma * math.sqrt(order_qty / avg_daily_volume)

    def estimate_impact_bps(
        self,
        sigma: float,
        order_qty: int,
        avg_daily_volume: float,
    ) -> float:
        """Return price impact in basis points."""
        return self.estimate_impact(sigma, order_qty, avg_daily_volume) * 10_000


class SlippageMonitor:
    def __init__(self, alert_threshold_bps: float = 50.0) -> None:
        self._threshold = alert_threshold_bps
        self._records: list[SlippageRecord] = []
        self.volume_model = VolumeSlippageModel()
        self.impact_model = MarketImpactModel()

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
