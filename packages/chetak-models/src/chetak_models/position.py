"""Position DTOs shared between Strategy Engine (Pod 6) and OMS (Pod 5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from chetak_models.enums import OrderSide

_ZERO = Decimal("0")


@dataclass(slots=True)
class Entry:
    """A single fill entry in a position. Mutable (tracked in list)."""

    fill_price: Decimal
    quantity: int
    timestamp: int
    order_id: str = ""


@dataclass(slots=True)
class Position:
    """Live position state for one symbol in one strategy. Mutable."""

    strategy_id: str
    symbol: str
    side: OrderSide = OrderSide.BUY
    entries: list[Entry] = field(default_factory=list)
    current_qty: int = 0
    avg_entry_price: Decimal = _ZERO
    unrealized_pnl: Decimal = _ZERO
    realized_pnl: Decimal = _ZERO
    trailing_stop: float = 0.0
    max_favorable_excursion: Decimal = _ZERO  # peak unrealized profit
    last_price: float = 0.0


@dataclass(slots=True, frozen=True)
class PositionSnapshot:
    """Immutable position snapshot for persistence/recovery."""

    strategy_id: str
    symbol: str
    side: str
    current_qty: int
    avg_entry_price: float
    realized_pnl: float
    unrealized_pnl: float
    timestamp: int = 0
