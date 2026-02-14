"""PositionManager -- track per-strategy, per-symbol positions.

Responsibilities:
  * Record entries (fills) and compute average entry price
  * Mark-to-market unrealised P&L on every tick
  * Track realised P&L when positions are closed
  * Determine position sizing for new orders
  * Expose position state for risk manager and reporting
"""

from __future__ import annotations

import logging

from ..metrics import DAILY_PNL, OPEN_POSITIONS
from ..models import Entry, NormalizedTick, OrderFill, OrderSide, Position

logger = logging.getLogger(__name__)


class PositionManager:
    """Manage positions for a single strategy instance.

    Each strategy gets its own ``PositionManager``.  Positions are keyed
    by symbol.

    Usage::

        pm = PositionManager(strategy_id="ema_1", max_position_size=100)
        pm.on_fill(fill)
        pm.mark_to_market(tick)
        pos = pm.get_position("NSE:RELIANCE-EQ")
    """

    def __init__(
        self,
        strategy_id: str,
        max_position_size: int = 100,
        risk_budget: float = 50_000.0,
    ) -> None:
        self.strategy_id = strategy_id
        self.max_position_size = max_position_size
        self.risk_budget = risk_budget
        self._positions: dict[str, Position] = {}
        self._daily_realized_pnl: float = 0.0

    # ── Fill handling ──────────────────────────────────────────────────

    def on_fill(self, fill: OrderFill) -> None:
        """Update position state based on an order fill."""
        pos = self._positions.get(fill.symbol)

        if pos is None:
            # New position
            pos = Position(
                strategy_id=self.strategy_id,
                symbol=fill.symbol,
                side=fill.side,
            )
            self._positions[fill.symbol] = pos

        entry = Entry(
            fill_price=fill.fill_price,
            quantity=fill.quantity,
            timestamp=fill.timestamp,
            order_id=fill.order_id,
        )

        if fill.side == pos.side or pos.current_qty == 0:
            # Adding to position
            pos.entries.append(entry)
            total_cost = pos.avg_entry_price * pos.current_qty + fill.fill_price * fill.quantity
            pos.current_qty += fill.quantity
            pos.avg_entry_price = total_cost / pos.current_qty if pos.current_qty > 0 else 0.0
            pos.side = fill.side
        else:
            # Reducing / closing position
            close_qty = min(fill.quantity, pos.current_qty)
            if pos.side == OrderSide.BUY:
                realized = (fill.fill_price - pos.avg_entry_price) * close_qty
            else:
                realized = (pos.avg_entry_price - fill.fill_price) * close_qty

            pos.realized_pnl += realized
            self._daily_realized_pnl += realized
            pos.current_qty -= close_qty

            if pos.current_qty == 0:
                pos.avg_entry_price = 0.0
                pos.entries.clear()

            # If fill quantity exceeds position, flip direction
            remaining = fill.quantity - close_qty
            if remaining > 0:
                pos.side = fill.side
                pos.current_qty = remaining
                pos.avg_entry_price = fill.fill_price
                pos.entries = [Entry(fill.fill_price, remaining, fill.timestamp, fill.order_id)]

        OPEN_POSITIONS.labels(strategy_id=self.strategy_id).set(
            len(self.open_positions)
        )
        logger.info(
            "[%s] Fill: %s %s %d @ %.2f -> qty=%d avg=%.2f",
            self.strategy_id,
            fill.side.value,
            fill.symbol,
            fill.quantity,
            fill.fill_price,
            pos.current_qty,
            pos.avg_entry_price,
        )

    # ── Mark-to-market ─────────────────────────────────────────────────

    def mark_to_market(self, tick: NormalizedTick) -> None:
        """Update unrealised P&L for a symbol based on latest price."""
        pos = self._positions.get(tick.symbol)
        if pos is None or pos.current_qty == 0:
            return

        pos.last_price = tick.price
        if pos.side == OrderSide.BUY:
            pos.unrealized_pnl = (tick.price - pos.avg_entry_price) * pos.current_qty
        else:
            pos.unrealized_pnl = (pos.avg_entry_price - tick.price) * pos.current_qty

        # Track max favorable excursion
        if pos.unrealized_pnl > pos.max_favorable_excursion:
            pos.max_favorable_excursion = pos.unrealized_pnl

        # Update Prometheus
        total_pnl = self._daily_realized_pnl + sum(
            p.unrealized_pnl for p in self._positions.values()
        )
        DAILY_PNL.labels(strategy_id=self.strategy_id).set(total_pnl)

    # ── Position sizing ────────────────────────────────────────────────

    def calculate_quantity(self, symbol: str, price: float) -> int:
        """Determine order quantity based on risk budget and max position size.

        Uses a simple fixed-fraction approach: risk_budget / price, capped
        at max_position_size.
        """
        if price <= 0:
            return 0
        pos = self._positions.get(symbol)
        current_qty = pos.current_qty if pos else 0
        available = self.max_position_size - current_qty
        budget_qty = int(self.risk_budget / price)
        return max(0, min(available, budget_qty))

    # ── Queries ────────────────────────────────────────────────────────

    def get_position(self, symbol: str) -> Position | None:
        pos = self._positions.get(symbol)
        if pos is None or pos.current_qty == 0:
            return None
        return pos

    @property
    def open_positions(self) -> list[Position]:
        return [p for p in self._positions.values() if p.current_qty > 0]

    @property
    def total_exposure(self) -> float:
        return sum(
            abs(p.current_qty * p.last_price)
            for p in self._positions.values()
            if p.current_qty > 0
        )

    @property
    def daily_realized_pnl(self) -> float:
        return self._daily_realized_pnl

    @property
    def total_unrealized_pnl(self) -> float:
        return sum(p.unrealized_pnl for p in self._positions.values())

    def reset_daily(self) -> None:
        """Called at start of trading day to reset daily P&L."""
        self._daily_realized_pnl = 0.0
        for pos in self._positions.values():
            pos.realized_pnl = 0.0
