"""SimulatedExecution -- order fill simulation with slippage for backtesting.

Supports two modes:
  1. Random slippage (default): uniform random within [0, slippage_bps]
  2. Impact-based slippage: uses SquareRootImpactModel for realistic
     volume-dependent market impact (enabled via use_impact_model=True)
"""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass

from ..execution.market_impact import SquareRootImpactModel

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class SimulatedFill:
    order_id: str
    symbol: str
    side: str
    quantity: int
    fill_price: float
    slippage: float
    fees: float
    timestamp: int
    impact_bps: float = 0.0


class SimulatedExecution:
    """Simulate order execution with configurable slippage and fees."""

    def __init__(
        self,
        slippage_bps: float = 5.0,
        fee_pct: float = 0.03,
        seed: int | None = None,
        use_impact_model: bool = False,
    ):
        self._slippage_bps = slippage_bps
        self._fee_pct = fee_pct / 100
        self._rng = random.Random(seed)
        self._fill_count = 0
        self._impact_model = SquareRootImpactModel() if use_impact_model else None

    def execute(
        self,
        symbol: str,
        side: str,
        quantity: int,
        price: float,
        timestamp: int,
        daily_volume: int = 0,
        volatility_pct: float = 1.5,
    ) -> SimulatedFill:
        """Simulate a fill with slippage (random or impact-based)."""
        impact_bps = 0.0

        if self._impact_model and daily_volume > 0:
            estimate = self._impact_model.estimate(
                price=price,
                quantity=quantity,
                side=side,
                daily_volume=daily_volume,
                volatility_pct=volatility_pct,
            )
            fill_price = estimate.estimated_fill_price
            impact_bps = estimate.total_bps
        else:
            slippage_factor = self._rng.uniform(0, self._slippage_bps) / 10_000
            if side == "buy":
                fill_price = price * (1 + slippage_factor)
            else:
                fill_price = price * (1 - slippage_factor)

        fees = fill_price * quantity * self._fee_pct
        self._fill_count += 1

        return SimulatedFill(
            order_id=f"sim-{self._fill_count}",
            symbol=symbol, side=side, quantity=quantity,
            fill_price=round(fill_price, 2),
            slippage=round(abs(fill_price - price), 4),
            fees=round(fees, 2),
            timestamp=timestamp,
            impact_bps=round(impact_bps, 2),
        )
