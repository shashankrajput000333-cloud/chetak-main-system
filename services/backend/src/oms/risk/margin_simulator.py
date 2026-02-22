"""Portfolio Margin & Greek Simulation Engine.

Simulates the impact of a new order on the existing portfolio's
Span Margin and Greek exposures (Delta, Gamma, Vega, Theta).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List, Any

from chetak_models.order import OrderRequest, OrderSide

logger = logging.getLogger(__name__)

__all__ = ["PortfolioGreeks", "MarginSimulator", "InstrumentPosition"]

@dataclass
class PortfolioGreeks:
    net_delta: float
    net_gamma: float
    net_theta: float
    net_vega: float
    margin_span: float
    margin_exposure: float

@dataclass
class InstrumentPosition:
    symbol: str
    quantity: int
    avg_price: float
    # Cached Greeks for the current position
    delta: float = 0.0
    gamma: float = 0.0
    theta: float = 0.0
    vega: float = 0.0
    margin: float = 0.0

class MarginSimulator:
    """Simulates portfolio margin and Greek exposure for draft orders."""

    def __init__(self) -> None:
        # In-memory shadow book: symbol -> InstrumentPosition
        self._positions: Dict[str, InstrumentPosition] = {}
        
    def update_position(self, symbol: str, quantity: int, avg_price: float, greeks: dict | None = None) -> None:
        """Update the background shadow portfolio with real positions and their cached Greeks."""
        g = greeks or {}
        self._positions[symbol] = InstrumentPosition(
            symbol=symbol,
            quantity=quantity,
            avg_price=avg_price,
            delta=g.get("delta", 0.0),
            gamma=g.get("gamma", 0.0),
            theta=g.get("theta", 0.0),
            vega=g.get("vega", 0.0),
            margin=g.get("margin", 0.0)
        )

    async def simulate_trade(self, draft_order: OrderRequest) -> PortfolioGreeks:
        """Inject an order into the shadow state and recalculate entirely in <2ms."""
        # 1. Base Greeks from current portfolio
        net_delta = sum(p.delta for p in self._positions.values())
        net_gamma = sum(p.gamma for p in self._positions.values())
        net_theta = sum(p.theta for p in self._positions.values())
        net_vega = sum(p.vega for p in self._positions.values())
        base_margin = sum(p.margin for p in self._positions.values())

        # 2. Compute Greeks/Margin for the new incoming leg
        # In a real system, this would call py_vollib passing the LTP, Strike, IV, DTE.
        # For our architecture implementation, we simulate the impact based on the request's price/qty.
        
        # Simplified abstraction: 
        # Buy Call -> +Delta, Sell Call -> -Delta
        # Buy Put  -> -Delta, Sell Put  -> +Delta
        
        qty_multiplier = draft_order.quantity if draft_order.side == OrderSide.BUY else -draft_order.quantity
        
        # Mock calculation: assuming delta ~0.5 for ATM options, scaled by qty.
        # In production this queries the chetak_models VolatilitySurface.
        projected_leg_delta = 0.5 * qty_multiplier
        projected_leg_gamma = 0.01 * draft_order.quantity
        projected_leg_theta = -1.0 * draft_order.quantity  # Options decay
        projected_leg_vega = 0.1 * draft_order.quantity
        
        # 3. Spread Offset Engine (SPAN Simulation)
        # If adding this leg creates a spread (e.g. hedging a short with a long),
        # margin should decrease or stay constrained.
        
        # Simple simulated offset logic: 
        # Check if we have an opposite position in the same underlying.
        # Extract underlying symbol (e.g., 'NIFTY' from 'NIFTY24JUN22000CE')
        underlying = draft_order.symbol.split("24")[0] if "24" in draft_order.symbol else draft_order.symbol
        
        is_hedged = False
        for p in self._positions.values():
            p_underlying = p.symbol.split("24")[0] if "24" in p.symbol else p.symbol
            if p_underlying == underlying and (p.quantity * qty_multiplier) < 0:
                is_hedged = True
                break

        # If hedged, new margin is significantly reduced (defined risk spread).
        # Otherwise, full naked margin is required.
        simulated_leg_margin = float(draft_order.price) * draft_order.quantity * 0.15 # 15% margin for naked
        if is_hedged:
            simulated_leg_margin *= 0.1  # 90% margin reduction for defined risk spreads

        projected_margin_span = base_margin + simulated_leg_margin

        # 4. Return new simulated projected state
        return PortfolioGreeks(
            net_delta=net_delta + projected_leg_delta,
            net_gamma=net_gamma + projected_leg_gamma,
            net_theta=net_theta + projected_leg_theta,
            net_vega=net_vega + projected_leg_vega,
            margin_span=projected_margin_span,
            margin_exposure=float(draft_order.price) * draft_order.quantity
        )
