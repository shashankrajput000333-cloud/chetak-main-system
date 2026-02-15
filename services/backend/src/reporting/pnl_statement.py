"""P&L Statement Generator -- SEBI-compliant realized/unrealized P&L.

Generates:
  - Realized P&L per trade (FIFO matching)
  - Unrealized P&L for open positions
  - Per-strategy breakdown
  - Summary with charges deducted
"""
from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class MatchedTrade:
    """A buy-sell pair matched via FIFO."""

    symbol: str
    buy_date: str
    buy_price: float
    sell_date: str
    sell_price: float
    quantity: int
    gross_pnl: float  # (sell - buy) * qty
    charges: float
    net_pnl: float  # gross - charges
    holding_days: int = 0
    is_intraday: bool = False
    strategy_id: str = ""


@dataclass
class OpenPosition:
    """Unrealized position."""

    symbol: str
    side: str  # "LONG" or "SHORT"
    quantity: int
    avg_price: float
    current_price: float
    unrealized_pnl: float
    strategy_id: str = ""


@dataclass
class PnLStatement:
    """Complete P&L statement."""

    period_start: str = ""
    period_end: str = ""
    realized_trades: list[MatchedTrade] = field(default_factory=list)
    open_positions: list[OpenPosition] = field(default_factory=list)
    total_realized_pnl: float = 0.0
    total_unrealized_pnl: float = 0.0
    total_charges: float = 0.0
    net_pnl: float = 0.0
    by_strategy: dict[str, float] = field(default_factory=dict)
    by_symbol: dict[str, float] = field(default_factory=dict)
    intraday_pnl: float = 0.0
    delivery_pnl: float = 0.0


@dataclass
class _FIFOEntry:
    date: str
    price: float
    quantity: int
    charges_per_unit: float
    strategy_id: str = ""


class PnLStatementGenerator:
    """FIFO-based P&L statement generator.

    Usage::

        gen = PnLStatementGenerator()
        gen.add_buy("RELIANCE", "2025-01-10", 2500.0, 10, charges=50.0, strategy_id="s1")
        gen.add_sell("RELIANCE", "2025-01-15", 2600.0, 10, charges=50.0, strategy_id="s1")
        stmt = gen.generate(current_prices={"RELIANCE": 2650.0})
    """

    def __init__(self) -> None:
        # FIFO queues per symbol
        self._buys: dict[str, list[_FIFOEntry]] = defaultdict(list)
        self._matched: list[MatchedTrade] = []
        self._open_positions: dict[str, _FIFOEntry] = {}  # residual

    def add_buy(
        self, symbol: str, date: str, price: float, quantity: int,
        charges: float = 0.0, strategy_id: str = "",
    ) -> None:
        per_unit = charges / quantity if quantity > 0 else 0.0
        self._buys[symbol].append(
            _FIFOEntry(date, price, quantity, per_unit, strategy_id)
        )

    def add_sell(
        self, symbol: str, date: str, price: float, quantity: int,
        charges: float = 0.0, strategy_id: str = "",
    ) -> None:
        remaining = quantity
        sell_charges_per_unit = charges / quantity if quantity > 0 else 0.0

        while remaining > 0 and self._buys.get(symbol):
            entry = self._buys[symbol][0]
            match_qty = min(remaining, entry.quantity)

            gross = (price - entry.price) * match_qty
            total_charges = (entry.charges_per_unit + sell_charges_per_unit) * match_qty

            # Compute holding days
            try:
                buy_dt = datetime.fromisoformat(entry.date[:10])
                sell_dt = datetime.fromisoformat(date[:10])
                holding = (sell_dt - buy_dt).days
            except Exception:
                holding = 0

            self._matched.append(
                MatchedTrade(
                    symbol=symbol,
                    buy_date=entry.date,
                    buy_price=entry.price,
                    sell_date=date,
                    sell_price=price,
                    quantity=match_qty,
                    gross_pnl=round(gross, 2),
                    charges=round(total_charges, 2),
                    net_pnl=round(gross - total_charges, 2),
                    holding_days=holding,
                    is_intraday=(holding == 0),
                    strategy_id=entry.strategy_id or strategy_id,
                )
            )

            remaining -= match_qty
            entry.quantity -= match_qty
            if entry.quantity <= 0:
                self._buys[symbol].pop(0)

    def generate(self, current_prices: dict[str, float] | None = None) -> PnLStatement:
        """Generate the full P&L statement."""
        stmt = PnLStatement()

        # Realized
        stmt.realized_trades = list(self._matched)
        stmt.total_realized_pnl = round(sum(m.net_pnl for m in self._matched), 2)
        stmt.total_charges = round(sum(m.charges for m in self._matched), 2)
        stmt.intraday_pnl = round(sum(m.net_pnl for m in self._matched if m.is_intraday), 2)
        stmt.delivery_pnl = round(sum(m.net_pnl for m in self._matched if not m.is_intraday), 2)

        # By strategy
        by_strat: dict[str, float] = defaultdict(float)
        for m in self._matched:
            by_strat[m.strategy_id or "manual"] += m.net_pnl
        stmt.by_strategy = {k: round(v, 2) for k, v in by_strat.items()}

        # By symbol
        by_sym: dict[str, float] = defaultdict(float)
        for m in self._matched:
            by_sym[m.symbol] += m.net_pnl
        stmt.by_symbol = {k: round(v, 2) for k, v in by_sym.items()}

        # Open positions (unrealized)
        prices = current_prices or {}
        for sym, entries in self._buys.items():
            total_qty = sum(e.quantity for e in entries if e.quantity > 0)
            if total_qty <= 0:
                continue
            avg_price = sum(e.price * e.quantity for e in entries if e.quantity > 0) / total_qty
            cmp = prices.get(sym, avg_price)
            unrealized = (cmp - avg_price) * total_qty
            stmt.open_positions.append(
                OpenPosition(
                    symbol=sym,
                    side="LONG",
                    quantity=total_qty,
                    avg_price=round(avg_price, 2),
                    current_price=cmp,
                    unrealized_pnl=round(unrealized, 2),
                    strategy_id=entries[0].strategy_id,
                )
            )
        stmt.total_unrealized_pnl = round(sum(p.unrealized_pnl for p in stmt.open_positions), 2)
        stmt.net_pnl = round(stmt.total_realized_pnl + stmt.total_unrealized_pnl, 2)

        if self._matched:
            stmt.period_start = min(m.buy_date for m in self._matched)
            stmt.period_end = max(m.sell_date for m in self._matched)

        return stmt
