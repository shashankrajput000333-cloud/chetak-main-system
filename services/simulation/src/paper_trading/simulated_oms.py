"""SimulatedOMS -- realistic mock OMS for paper trading.

Simulates:
- Configurable latency (mean + jitter)
- Slippage (fixed BPS or volume-impact)
- Indian transaction costs (STT, GST, stamp, exchange)
- Partial fills (for large orders vs volume)
- Rejections (when capital insufficient)
"""
from __future__ import annotations

import asyncio
import logging
import random
import time
import uuid
from dataclasses import dataclass, field

from ..backtesting.transaction_costs import IndianTransactionCostModel

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class SimulatedOrder:
    """Paper trading order with fill details."""

    order_id: str
    symbol: str
    side: str  # BUY or SELL
    quantity: int
    requested_price: float
    fill_price: float
    slippage_bps: float
    fees: float
    latency_ms: float
    status: str  # pending, filled, partial, rejected
    filled_qty: int = 0
    timestamp: float = 0.0


@dataclass
class SimulatedOMSConfig:
    """Configuration for simulated OMS."""

    # Latency simulation
    mean_latency_ms: float = 50.0  # average latency in ms
    latency_jitter_ms: float = 20.0  # random jitter +/-
    # Slippage
    slippage_bps: float = 5.0  # fixed basis points
    volume_impact_bps: float = 0.0  # additional slippage per 1% of ADV
    # Fill simulation
    partial_fill_probability: float = 0.05  # 5% chance of partial fill
    min_partial_fill_pct: float = 0.5  # minimum 50% on partial
    # Rejection
    reject_probability: float = 0.01  # 1% random rejection (market conditions)
    # Cost model
    use_indian_cost_model: bool = True


class SimulatedOMS:
    """Simulates order management for paper trading with realistic market behavior."""

    def __init__(self, config: SimulatedOMSConfig | None = None) -> None:
        self._config = config or SimulatedOMSConfig()
        self._orders: list[SimulatedOrder] = []
        self._rng = random.Random(42)
        self._cost_model = IndianTransactionCostModel() if self._config.use_indian_cost_model else None
        self._fill_count = 0

    async def submit(
        self,
        symbol: str,
        side: str,
        quantity: int,
        price: float,
        available_capital: float = float("inf"),
    ) -> SimulatedOrder:
        """Submit a paper order with realistic simulation.

        Args:
            symbol: Trading symbol.
            side: 'BUY' or 'SELL'.
            quantity: Order quantity.
            price: Current market price.
            available_capital: Available capital for margin check.

        Returns:
            SimulatedOrder with fill details.
        """
        # ── Simulate latency ──────────────────────────────────────────
        latency_ms = max(0, self._config.mean_latency_ms + self._rng.gauss(0, self._config.latency_jitter_ms))
        await asyncio.sleep(latency_ms / 1000.0)

        order_id = f"paper-{uuid.uuid4().hex[:8]}"

        # ── Check for random rejection ────────────────────────────────
        if self._rng.random() < self._config.reject_probability:
            order = SimulatedOrder(
                order_id=order_id,
                symbol=symbol,
                side=side.upper(),
                quantity=quantity,
                requested_price=price,
                fill_price=0.0,
                slippage_bps=0.0,
                fees=0.0,
                latency_ms=round(latency_ms, 1),
                status="rejected",
                timestamp=time.time(),
            )
            self._orders.append(order)
            logger.info("Paper order REJECTED (simulated): %s", order_id)
            return order

        # ── Capital check (buy side) ──────────────────────────────────
        if side.upper() == "BUY":
            required = price * quantity
            if required > available_capital:
                order = SimulatedOrder(
                    order_id=order_id,
                    symbol=symbol,
                    side=side.upper(),
                    quantity=quantity,
                    requested_price=price,
                    fill_price=0.0,
                    slippage_bps=0.0,
                    fees=0.0,
                    latency_ms=round(latency_ms, 1),
                    status="rejected",
                    timestamp=time.time(),
                )
                self._orders.append(order)
                logger.info("Paper order REJECTED (insufficient capital): %s", order_id)
                return order

        # ── Compute slippage ──────────────────────────────────────────
        base_slippage = self._config.slippage_bps
        # Add random component (0 to 100% of base)
        actual_slippage_bps = base_slippage * self._rng.uniform(0.2, 1.0)

        # Volume impact (if configured)
        if self._config.volume_impact_bps > 0:
            # Assume ADV of 1M shares; impact increases with order size
            volume_fraction = quantity / 1_000_000
            actual_slippage_bps += self._config.volume_impact_bps * volume_fraction * 100

        slippage_factor = actual_slippage_bps / 10_000.0
        if side.upper() == "BUY":
            fill_price = price * (1.0 + slippage_factor)
        else:
            fill_price = price * (1.0 - slippage_factor)
        fill_price = round(fill_price, 2)

        # ── Partial fills ─────────────────────────────────────────────
        filled_qty = quantity
        status = "filled"
        if self._rng.random() < self._config.partial_fill_probability:
            fill_pct = self._rng.uniform(self._config.min_partial_fill_pct, 0.95)
            filled_qty = max(1, int(quantity * fill_pct))
            status = "partial"

        # ── Compute fees ──────────────────────────────────────────────
        if self._cost_model:
            fees = self._cost_model.calculate(fill_price, filled_qty, side.upper())
        else:
            fees = fill_price * filled_qty * 0.0003  # flat 0.03%

        self._fill_count += 1
        order = SimulatedOrder(
            order_id=order_id,
            symbol=symbol,
            side=side.upper(),
            quantity=quantity,
            requested_price=price,
            fill_price=fill_price,
            slippage_bps=round(actual_slippage_bps, 2),
            fees=round(fees, 2),
            latency_ms=round(latency_ms, 1),
            status=status,
            filled_qty=filled_qty,
            timestamp=time.time(),
        )
        self._orders.append(order)
        logger.info(
            "Paper order %s: %s %s %s qty=%d/%d @ %.2f (slip=%.1fbps, fee=%.2f, lat=%.0fms)",
            status.upper(),
            order_id,
            side.upper(),
            symbol,
            filled_qty,
            quantity,
            fill_price,
            actual_slippage_bps,
            fees,
            latency_ms,
        )
        return order

    @property
    def orders(self) -> list[SimulatedOrder]:
        return list(self._orders)

    @property
    def order_count(self) -> int:
        return len(self._orders)

    @property
    def fill_count(self) -> int:
        return self._fill_count

    def reset(self) -> None:
        """Clear all orders and reset counters."""
        self._orders.clear()
        self._fill_count = 0
