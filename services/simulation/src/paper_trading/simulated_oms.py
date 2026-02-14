"""SimulatedOMS -- mock OMS for paper trading orders."""
from __future__ import annotations
import logging
import uuid

logger = logging.getLogger(__name__)

class SimulatedOMS:
    """Simulates order management for paper trading.
    
    Immediately fills all orders at the requested price (no slippage).
    """
    
    def __init__(self):
        self._orders: list[dict] = []
    
    async def submit(self, symbol: str, side: str, quantity: int, price: float) -> dict:
        order_id = str(uuid.uuid4())[:8]
        order = {
            "order_id": order_id,
            "symbol": symbol,
            "side": side,
            "quantity": quantity,
            "price": price,
            "status": "filled",
            "fill_price": price,
        }
        self._orders.append(order)
        logger.info("Paper order filled: %s %s %s qty=%d @ %.2f", order_id, side, symbol, quantity, price)
        return order
    
    @property
    def order_count(self) -> int:
        return len(self._orders)
