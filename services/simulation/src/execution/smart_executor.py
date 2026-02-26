"""Smart execution algorithms -- TWAP, VWAP, Iceberg, and Adaptive.

Provides realistic order slicing for backtesting large orders that would
otherwise move the market. Each algorithm splits a parent order into child
slices and simulates fills against historical bar data with the
SquareRootImpactModel for slippage.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum

from .market_impact import ImpactEstimate, SquareRootImpactModel, VolumeProfileImpact


class ExecutionAlgo(str, Enum):
    MARKET = "market"
    TWAP = "twap"
    VWAP = "vwap"
    ICEBERG = "iceberg"
    ADAPTIVE = "adaptive"


@dataclass(frozen=True, slots=True)
class SliceOrder:
    """A single child slice of a parent order."""

    slice_index: int
    bucket_index: int
    quantity: int
    scheduled_pct: float


@dataclass(frozen=True, slots=True)
class ExecutionPlan:
    """Full plan for executing a parent order."""

    algo: ExecutionAlgo
    parent_quantity: int
    slices: list[SliceOrder]
    total_sliced: int
    estimated_participation: float
    reason: str


@dataclass(slots=True)
class FillResult:
    """Result of simulating a fill for one slice."""

    slice_index: int
    fill_price: float
    quantity: int
    impact: ImpactEstimate
    cost_bps: float


@dataclass(slots=True)
class ExecutionResult:
    """Aggregated result after executing all slices."""

    algo: ExecutionAlgo
    vwap_fill_price: float
    total_quantity: int
    total_impact_bps: float
    fills: list[FillResult] = field(default_factory=list)


class SmartExecutor:
    """Orchestrates smart execution algorithms for backtesting.

    Auto-selection thresholds (participation rate = order_qty / ADV):
      - < 0.5%  ADV  -> MARKET  (negligible impact)
      - 0.5-2%  ADV  -> TWAP    (time-sliced, low urgency)
      - 2-5%    ADV  -> VWAP    (volume-weighted, medium urgency)
      - > 5%    ADV  -> ICEBERG (hidden size, high impact risk)
    """

    TWAP_DEFAULT_SLICES = 12
    ICEBERG_SHOW_PCT = 0.10

    def __init__(
        self,
        impact_model: SquareRootImpactModel | None = None,
        volume_model: VolumeProfileImpact | None = None,
    ) -> None:
        self._impact = impact_model or SquareRootImpactModel()
        self._volume = volume_model or VolumeProfileImpact()

    def select_algo(self, quantity: int, daily_volume: int) -> ExecutionAlgo:
        """Auto-select the best algorithm based on participation rate."""
        if daily_volume <= 0 or quantity <= 0:
            return ExecutionAlgo.MARKET

        participation = quantity / daily_volume
        if participation < 0.005:
            return ExecutionAlgo.MARKET
        if participation < 0.02:
            return ExecutionAlgo.TWAP
        if participation < 0.05:
            return ExecutionAlgo.VWAP
        return ExecutionAlgo.ICEBERG

    def plan(
        self,
        quantity: int,
        daily_volume: int,
        algo: ExecutionAlgo | None = None,
        num_slices: int | None = None,
    ) -> ExecutionPlan:
        """Create an execution plan for the given order."""
        if algo is None or algo == ExecutionAlgo.ADAPTIVE:
            algo = self.select_algo(quantity, daily_volume)

        participation = quantity / daily_volume if daily_volume > 0 else 0

        if algo == ExecutionAlgo.MARKET:
            return self._plan_market(quantity, participation)
        if algo == ExecutionAlgo.TWAP:
            return self._plan_twap(quantity, num_slices or self.TWAP_DEFAULT_SLICES, participation)
        if algo == ExecutionAlgo.VWAP:
            return self._plan_vwap(quantity, daily_volume, participation)
        return self._plan_iceberg(quantity, daily_volume, participation)

    def simulate_fill(
        self,
        plan: ExecutionPlan,
        price: float,
        side: str,
        daily_volume: int,
        volatility_pct: float = 1.5,
        spread_bps: float = 3.0,
    ) -> ExecutionResult:
        """Simulate fills for all slices in an execution plan."""
        fills: list[FillResult] = []
        total_cost = 0.0
        total_qty = 0

        for sl in plan.slices:
            bar_vol = self._volume.expected_volume_at(daily_volume, sl.bucket_index)
            impact = self._impact.estimate(
                price=price,
                quantity=sl.quantity,
                side=side,
                daily_volume=daily_volume,
                volatility_pct=volatility_pct,
                spread_bps=spread_bps,
                bar_volume=bar_vol if bar_vol > 0 else None,
            )
            fills.append(FillResult(
                slice_index=sl.slice_index,
                fill_price=impact.estimated_fill_price,
                quantity=sl.quantity,
                impact=impact,
                cost_bps=impact.total_bps,
            ))
            total_cost += impact.total_bps * sl.quantity
            total_qty += sl.quantity

        vwap_price = (
            sum(f.fill_price * f.quantity for f in fills) / total_qty
            if total_qty > 0
            else price
        )
        avg_impact = total_cost / total_qty if total_qty > 0 else 0

        return ExecutionResult(
            algo=plan.algo,
            vwap_fill_price=round(vwap_price, 2),
            total_quantity=total_qty,
            total_impact_bps=round(avg_impact, 2),
            fills=fills,
        )

    # ── Private plan builders ────────────────────────────────

    def _plan_market(self, quantity: int, participation: float) -> ExecutionPlan:
        """Single fill at market -- no slicing."""
        return ExecutionPlan(
            algo=ExecutionAlgo.MARKET,
            parent_quantity=quantity,
            slices=[SliceOrder(slice_index=0, bucket_index=0, quantity=quantity, scheduled_pct=1.0)],
            total_sliced=quantity,
            estimated_participation=round(participation, 6),
            reason="Order < 0.5% ADV; single market fill",
        )

    def _plan_twap(self, quantity: int, num_slices: int, participation: float) -> ExecutionPlan:
        """Equal-sized slices spread across time buckets."""
        n = min(num_slices, 12)
        base_qty = quantity // n
        remainder = quantity - base_qty * n

        slices: list[SliceOrder] = []
        for i in range(n):
            qty = base_qty + (1 if i < remainder else 0)
            if qty > 0:
                slices.append(SliceOrder(
                    slice_index=i,
                    bucket_index=i,
                    quantity=qty,
                    scheduled_pct=round(qty / quantity, 4),
                ))

        return ExecutionPlan(
            algo=ExecutionAlgo.TWAP,
            parent_quantity=quantity,
            slices=slices,
            total_sliced=sum(s.quantity for s in slices),
            estimated_participation=round(participation, 6),
            reason=f"TWAP: {n} equal slices over trading session",
        )

    def _plan_vwap(self, quantity: int, daily_volume: int, participation: float) -> ExecutionPlan:
        """Volume-weighted slices matching NSE intraday profile."""
        raw_slices = self._volume.optimal_vwap_slices(quantity, daily_volume)
        slices: list[SliceOrder] = []

        for idx, (bucket, qty) in enumerate(raw_slices):
            slices.append(SliceOrder(
                slice_index=idx,
                bucket_index=bucket,
                quantity=qty,
                scheduled_pct=round(qty / quantity, 4) if quantity > 0 else 0,
            ))

        return ExecutionPlan(
            algo=ExecutionAlgo.VWAP,
            parent_quantity=quantity,
            slices=slices,
            total_sliced=sum(s.quantity for s in slices),
            estimated_participation=round(participation, 6),
            reason="VWAP: volume-proportional slices matching NSE profile",
        )

    def _plan_iceberg(self, quantity: int, daily_volume: int, participation: float) -> ExecutionPlan:
        """Hidden order with small visible clips."""
        show_qty = max(1, int(quantity * self.ICEBERG_SHOW_PCT))
        num_clips = math.ceil(quantity / show_qty)

        slices: list[SliceOrder] = []
        remaining = quantity
        for i in range(num_clips):
            qty = min(show_qty, remaining)
            bucket = i % 12
            slices.append(SliceOrder(
                slice_index=i,
                bucket_index=bucket,
                quantity=qty,
                scheduled_pct=round(qty / quantity, 4) if quantity > 0 else 0,
            ))
            remaining -= qty

        return ExecutionPlan(
            algo=ExecutionAlgo.ICEBERG,
            parent_quantity=quantity,
            slices=slices,
            total_sliced=sum(s.quantity for s in slices),
            estimated_participation=round(participation, 6),
            reason=f"Iceberg: {num_clips} clips of ~{show_qty} shares ({self.ICEBERG_SHOW_PCT:.0%} visible)",
        )
