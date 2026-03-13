"""Shared DTOs for Chetak Trading Platform.

All pods consume these immutable dataclasses for tick, order, and position data.
Schema changes require version bump to trigger CI parity tests.
"""

from chetak_models.enums import OrderSide, OrderType, ProductType, SignalType
from chetak_models.fundamental import FundamentalData
from chetak_models.kill_switch import (
    GlobalHaltProtocol,
    KillSwitchSource,
    KillSwitchSyncMessage,
)
from chetak_models.market_calendar import IndianMarketCalendar
from chetak_models.order import OrderAck, OrderFill, OrderRequest
from chetak_models.position import Entry, Position, PositionSnapshot
from chetak_models.sentiment import NewsArticle, SentimentResult
from chetak_models.strategy import StrategyConfig, StrategyState
from chetak_models.tick import NormalizedTick, TickData

__all__ = [
    # Tick
    "NormalizedTick",
    "TickData",
    # Order
    "OrderRequest",
    "OrderAck",
    "OrderFill",
    # Position
    "Entry",
    "Position",
    "PositionSnapshot",
    # Strategy
    "StrategyConfig",
    "StrategyState",
    # Market
    "IndianMarketCalendar",
    # Fundamental
    "FundamentalData",
    # Sentiment
    "NewsArticle",
    "SentimentResult",
    # Kill Switch
    "GlobalHaltProtocol",
    "KillSwitchSource",
    "KillSwitchSyncMessage",
    # Enums
    "OrderSide",
    "OrderType",
    "ProductType",
    "SignalType",
]
