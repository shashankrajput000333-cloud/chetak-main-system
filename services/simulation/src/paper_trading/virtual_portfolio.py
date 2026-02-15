"""VirtualPortfolio -- virtual position tracking for paper trading."""
from __future__ import annotations
from dataclasses import dataclass, field

@dataclass(slots=True)
class VirtualPosition:
    symbol: str
    quantity: int = 0
    avg_price: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0

class VirtualPortfolio:
    """Track virtual positions and P&L for paper trading."""
    
    def __init__(self, initial_capital: float = 100_000.0):
        self._capital = initial_capital
        self._cash = initial_capital
        self._positions: dict[str, VirtualPosition] = {}
    
    def on_fill(self, symbol: str, side: str, quantity: int, price: float, fees: float = 0.0) -> None:
        pos = self._positions.setdefault(symbol, VirtualPosition(symbol=symbol))
        if side == "buy":
            total_cost = pos.avg_price * pos.quantity + price * quantity
            pos.quantity += quantity
            pos.avg_price = total_cost / pos.quantity if pos.quantity > 0 else 0
            self._cash -= price * quantity + fees
        else:
            pnl = (price - pos.avg_price) * quantity
            pos.realized_pnl += pnl
            pos.quantity -= quantity
            self._cash += price * quantity - fees
            if pos.quantity <= 0:
                pos.quantity = 0
                pos.avg_price = 0
    
    def mark_to_market(self, prices: dict[str, float]) -> None:
        for symbol, pos in self._positions.items():
            if pos.quantity > 0 and symbol in prices:
                pos.unrealized_pnl = (prices[symbol] - pos.avg_price) * pos.quantity
    
    @property
    def cash(self) -> float:
        """Current cash balance."""
        return self._cash

    @property
    def total_pnl(self) -> float:
        return sum(p.realized_pnl + p.unrealized_pnl for p in self._positions.values())
    
    @property
    def equity(self) -> float:
        return self._cash + sum(p.avg_price * p.quantity + p.unrealized_pnl for p in self._positions.values())
    
    @property
    def positions(self) -> dict[str, VirtualPosition]:
        return {s: p for s, p in self._positions.items() if p.quantity > 0}
