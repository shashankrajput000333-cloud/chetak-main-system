"""SimulatedExecution -- order fill simulation with slippage for backtesting."""
from __future__ import annotations
import logging
import random
from dataclasses import dataclass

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

class SimulatedExecution:
    """Simulate order execution with configurable slippage and fees."""
    
    def __init__(self, slippage_bps: float = 5.0, fee_pct: float = 0.03, seed: int | None = None):
        self._slippage_bps = slippage_bps
        self._fee_pct = fee_pct / 100
        self._rng = random.Random(seed)
        self._fill_count = 0
    
    def execute(self, symbol: str, side: str, quantity: int, price: float, timestamp: int) -> SimulatedFill:
        """Simulate a fill with random slippage."""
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
        )
