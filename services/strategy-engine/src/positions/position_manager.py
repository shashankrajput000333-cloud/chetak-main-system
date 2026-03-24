"""PositionManager -- track per-strategy, per-symbol positions.

Responsibilities:
  * Record entries (fills) and compute average entry price
  * Mark-to-market unrealised P&L on every tick
  * Track realised P&L when positions are closed
  * Determine position sizing for new orders
  * Expose position state for risk manager and reporting

All monetary calculations use Decimal to prevent float accumulation errors.
"""

from __future__ import annotations

import logging
from decimal import Decimal

from chetak_analytics_common.fill_math import (
    realized_pnl as _realized_pnl,
)
from chetak_analytics_common.fill_math import (
    unrealized_pnl as _unrealized_pnl,
)
from chetak_analytics_common.fill_math import (
    update_avg_price,
)
from chetak_infra_common.precision import ZERO as _ZERO
from chetak_infra_common.precision import to_money
from chetak_strategies.position_sizing import (
    fixed_fractional,
    half_kelly,
    kelly_criterion,
    volatility_adjusted,
)

from ..metrics import DAILY_PNL, OPEN_POSITIONS
from ..models import Entry, NormalizedTick, OrderFill, OrderSide, Position

logger = logging.getLogger(__name__)


def _to_decimal(value: float | Decimal | int) -> Decimal:
    """Convert a numeric value to Decimal safely (delegates to precision.to_money)."""
    return to_money(value)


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
        risk_budget: float = 20_000.0,
        sizing_method: str = "simple",
        sizing_params: dict | None = None,
    ) -> None:
        self.strategy_id = strategy_id
        self.max_position_size = max_position_size
        self.risk_budget = risk_budget
        self._sizing_method = sizing_method
        self._sizing_params = sizing_params or {}
        self._positions: dict[str, Position] = {}
        self._daily_realized_pnl: Decimal = _ZERO
        # Track for Kelly criterion
        self._win_count: int = 0
        self._loss_count: int = 0
        self._total_wins: Decimal = _ZERO
        self._total_losses: Decimal = _ZERO

    # ── Fill handling ──────────────────────────────────────────────────

    def on_fill(self, fill: OrderFill) -> None:
        """Update position state based on an order fill."""
        pos = self._positions.get(fill.symbol)
        fill_price = fill.fill_price  # already Decimal

        if pos is None:
            # New position
            pos = Position(
                strategy_id=self.strategy_id,
                symbol=fill.symbol,
                side=fill.side,
            )
            self._positions[fill.symbol] = pos

        entry = Entry(
            fill_price=fill_price,
            quantity=fill.quantity,
            timestamp=fill.timestamp,
            order_id=fill.order_id,
        )

        if fill.side == pos.side or pos.current_qty == 0:
            # Adding to position
            pos.entries.append(entry)
            pos.avg_entry_price = update_avg_price(
                pos.avg_entry_price, pos.current_qty, fill_price, fill.quantity,
            )
            pos.current_qty += fill.quantity
            pos.side = fill.side
        else:
            # Reducing / closing position
            close_qty = min(fill.quantity, pos.current_qty)
            realized = _realized_pnl(
                pos.avg_entry_price, fill_price, close_qty,
                is_long=(pos.side == OrderSide.BUY),
                fees=getattr(fill, 'fees', _ZERO),
            )

            pos.realized_pnl += realized
            self._daily_realized_pnl += realized
            pos.current_qty -= close_qty

            if pos.current_qty == 0:
                pos.avg_entry_price = _ZERO
                pos.entries.clear()

            self.record_trade_result(float(realized))

            # If fill quantity exceeds position, flip direction
            remaining = fill.quantity - close_qty
            if remaining > 0:
                pos.side = fill.side
                pos.current_qty = remaining
                pos.avg_entry_price = fill_price
                pos.entries = [Entry(fill_price, remaining, fill.timestamp, fill.order_id)]

        OPEN_POSITIONS.labels(strategy_id=self.strategy_id).set(
            len(self.open_positions)
        )
        logger.info(
            "[%s] Fill: %s %s %d @ %s -> qty=%d avg=%s",
            self.strategy_id,
            fill.side.value,
            fill.symbol,
            fill.quantity,
            fill_price,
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
        tick_price = _to_decimal(tick.price)
        pos.unrealized_pnl = _unrealized_pnl(
            pos.avg_entry_price, tick_price, pos.current_qty,
            is_long=(pos.side == OrderSide.BUY),
        )

        # Track max favorable excursion
        if pos.unrealized_pnl > pos.max_favorable_excursion:
            pos.max_favorable_excursion = pos.unrealized_pnl

        # Update Prometheus (convert to float for metrics)
        total_pnl = float(self._daily_realized_pnl) + sum(
            float(p.unrealized_pnl) for p in self._positions.values()
        )
        DAILY_PNL.labels(strategy_id=self.strategy_id).set(total_pnl)

    # ── Position sizing ────────────────────────────────────────────────

    def calculate_quantity(
        self, symbol: str, price: float, atr: float = 0.0,
    ) -> int:
        """Determine order quantity based on configured sizing method.

        Sizing methods:
            simple: risk_budget / price (default)
            fixed_fractional: risk fixed % of capital using stop distance
            kelly: Kelly criterion based on historical win rate
            half_kelly: Conservative half-Kelly
            volatility_adjusted: ATR-based sizing

        Args:
            symbol: Trading symbol.
            price: Current price.
            atr: Average True Range (required for volatility_adjusted sizing).
        """
        if price <= 0:
            return 0
        pos = self._positions.get(symbol)
        current_qty = pos.current_qty if pos else 0
        available = self.max_position_size - current_qty

        if self._sizing_method == "fixed_fractional":
            risk_pct = self._sizing_params.get("risk_pct", 1.0)
            stop_distance = self._sizing_params.get("stop_distance", price * 0.02)
            if atr > 0:
                stop_distance = atr * 2
            qty = fixed_fractional(self.risk_budget, risk_pct, stop_distance)

        elif self._sizing_method == "kelly":
            win_rate = self._win_rate
            avg_win = self._avg_win
            avg_loss = self._avg_loss
            fraction = kelly_criterion(win_rate, avg_win, avg_loss)
            qty = int(float(fraction) * self.risk_budget / price)

        elif self._sizing_method == "half_kelly":
            win_rate = self._win_rate
            avg_win = self._avg_win
            avg_loss = self._avg_loss
            fraction = half_kelly(win_rate, avg_win, avg_loss)
            qty = int(float(fraction) * self.risk_budget / price)

        elif self._sizing_method == "volatility_adjusted":
            risk_per_trade = self._sizing_params.get("risk_per_trade", self.risk_budget * 0.01)
            if atr > 0:
                qty = volatility_adjusted(atr, risk_per_trade)
            else:
                qty = int(self.risk_budget / price)

        else:
            # Default simple sizing
            qty = int(self.risk_budget / price)

        return max(0, min(available, qty))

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
        total = sum(
            (
                Decimal(abs(p.current_qty)) * Decimal(str(p.last_price))
                for p in self._positions.values()
                if p.current_qty > 0
            ),
            Decimal("0"),
        )
        return float(total)

    @property
    def daily_realized_pnl(self) -> float:
        return float(self._daily_realized_pnl)

    @property
    def total_unrealized_pnl(self) -> float:
        return float(sum(p.unrealized_pnl for p in self._positions.values()))

    @property
    def _win_rate(self) -> float:
        total = self._win_count + self._loss_count
        return self._win_count / total if total > 0 else 0.5

    @property
    def _avg_win(self) -> float:
        return float(self._total_wins / self._win_count) if self._win_count > 0 else 1.0

    @property
    def _avg_loss(self) -> float:
        return float(self._total_losses / self._loss_count) if self._loss_count > 0 else 1.0

    def record_trade_result(self, pnl: float) -> None:
        """Record a trade result for Kelly criterion calculation."""
        d_pnl = _to_decimal(pnl)
        if d_pnl > 0:
            self._win_count += 1
            self._total_wins += d_pnl
        elif d_pnl < 0:
            self._loss_count += 1
            self._total_losses += abs(d_pnl)

    def restore_positions(self, snapshot_positions: list[dict]) -> int:
        """Restore positions from a v2 snapshot. Returns count restored.

        Pure Logic — receives deserialized data, no infrastructure imports.
        """
        restored = 0
        for pos_data in snapshot_positions:
            entries = [
                Entry(
                    fill_price=Decimal(e["fill_price"]),
                    quantity=e["quantity"],
                    timestamp=e["timestamp"],
                    order_id=e.get("order_id", ""),
                )
                for e in pos_data.get("entries", [])
            ]
            side = OrderSide(pos_data["side"]) if isinstance(pos_data["side"], str) else pos_data["side"]
            position = Position(
                strategy_id=self.strategy_id,
                symbol=pos_data["symbol"],
                side=side,
                entries=entries,
                current_qty=pos_data["quantity"],
                avg_entry_price=Decimal(pos_data["avg_entry_price"]),
                realized_pnl=Decimal(pos_data.get("realized_pnl", "0")),
                unrealized_pnl=Decimal(pos_data.get("unrealized_pnl", "0")),
            )
            # Restore last_price so exposure calculations work after recovery
            if "last_price" in pos_data:
                position.last_price = float(pos_data["last_price"])
            self._positions[pos_data["symbol"]] = position
            restored += 1
        OPEN_POSITIONS.labels(strategy_id=self.strategy_id).set(
            len(self.open_positions)
        )
        return restored

    def reset_daily(self) -> None:
        """Called at start of trading day to reset daily P&L."""
        self._daily_realized_pnl = _ZERO
        for pos in self._positions.values():
            pos.realized_pnl = _ZERO
