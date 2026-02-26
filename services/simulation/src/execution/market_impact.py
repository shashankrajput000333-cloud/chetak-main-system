"""Market impact model -- realistic slippage based on order size vs volume.

Implements the square-root impact model:
  impact_bps = eta * sigma * sqrt(Q / ADV)
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ImpactEstimate:
    """Breakdown of market impact for a single order."""

    temporary_bps: float
    permanent_bps: float
    spread_bps: float
    total_bps: float
    estimated_fill_price: float
    participation_rate: float


class SquareRootImpactModel:
    """Square-root market impact model calibrated for Indian equities."""

    def __init__(
        self,
        eta: float = 0.5,
        gamma: float = 0.6,
        min_spread_bps: float = 1.0,
    ) -> None:
        self._eta = eta
        self._gamma = gamma
        self._min_spread_bps = min_spread_bps

    def estimate(
        self,
        price: float,
        quantity: int,
        side: str,
        daily_volume: int = 1_000_000,
        volatility_pct: float = 1.5,
        spread_bps: float = 3.0,
        bar_volume: int | None = None,
    ) -> ImpactEstimate:
        """Estimate market impact for an order."""
        if daily_volume <= 0 or quantity <= 0 or price <= 0:
            return ImpactEstimate(
                temporary_bps=0, permanent_bps=0, spread_bps=0,
                total_bps=0, estimated_fill_price=price, participation_rate=0,
            )

        participation = quantity / daily_volume
        sigma = volatility_pct / 100

        raw_impact_bps = self._eta * sigma * math.sqrt(participation) * 10_000
        temporary_bps = raw_impact_bps * self._gamma
        permanent_bps = raw_impact_bps * (1 - self._gamma)
        half_spread = max(spread_bps / 2, self._min_spread_bps / 2)
        total_bps = temporary_bps + permanent_bps + half_spread

        impact_factor = total_bps / 10_000
        if side.lower() == "buy":
            fill_price = price * (1 + impact_factor)
        else:
            fill_price = price * (1 - impact_factor)

        bar_part = quantity / bar_volume if bar_volume and bar_volume > 0 else 0

        return ImpactEstimate(
            temporary_bps=round(temporary_bps, 2),
            permanent_bps=round(permanent_bps, 2),
            spread_bps=round(half_spread, 2),
            total_bps=round(total_bps, 2),
            estimated_fill_price=round(fill_price, 2),
            participation_rate=round(bar_part, 4) if bar_volume else round(participation, 6),
        )


class VolumeProfileImpact(SquareRootImpactModel):
    """Extended impact model with NSE intraday volume profile for VWAP."""

    # NSE typical intraday volume profile (12 half-hour buckets, 09:15-15:15)
    NSE_VOLUME_PROFILE = [
        0.15, 0.10, 0.08, 0.07, 0.06, 0.05,
        0.05, 0.06, 0.07, 0.08, 0.10, 0.13,
    ]

    def expected_volume_at(self, daily_volume: int, bucket_index: int) -> int:
        """Expected volume for a 30-minute bucket (0-11)."""
        if bucket_index < 0 or bucket_index >= len(self.NSE_VOLUME_PROFILE):
            return daily_volume // 12
        return int(daily_volume * self.NSE_VOLUME_PROFILE[bucket_index])

    def optimal_vwap_slices(
        self, total_quantity: int, daily_volume: int,
    ) -> list[tuple[int, int]]:
        """Compute VWAP-proportional slice sizes."""
        slices: list[tuple[int, int]] = []
        remaining = total_quantity

        for i, pct in enumerate(self.NSE_VOLUME_PROFILE):
            qty = int(total_quantity * pct)
            qty = min(qty, remaining)
            if qty > 0:
                slices.append((i, qty))
                remaining -= qty

        if remaining > 0 and slices:
            bi, q = slices[-1]
            slices[-1] = (bi, q + remaining)

        return slices
