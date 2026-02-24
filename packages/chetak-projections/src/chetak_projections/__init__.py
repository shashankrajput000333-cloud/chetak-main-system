"""
Chetak Projections - CQRS Read Models

This package provides projection logic for maintaining read-optimized views
of the trading system state (e.g., positions, order books, P&L).
"""

from __future__ import annotations

__version__ = "0.1.0"

from .base import BaseProjection
from .consumer import EventConsumer
from .projections.order_book_view import OrderBookView
from .projections.pnl_view import PnLView
from .projections.position_view import PositionView

__all__ = [
    "BaseProjection",
    "EventConsumer",
    "PositionView",
    "OrderBookView",
    "PnLView",
]
