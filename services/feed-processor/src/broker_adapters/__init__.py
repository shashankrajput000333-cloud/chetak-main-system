"""Broker WebSocket adapters for the Feed Processor (Pod 4).

Each adapter wraps an official broker SDK library:
  * ``FyersAdapter``   – fyers-apiv3
  * ``ZerodhaAdapter`` – kiteconnect
  * ``UpstoxAdapter``  – upstox-python-sdk
  * ``ShoonyaAdapter`` – smartapi-python (NorenApi)

All adapters funnel normalised ``NormalizedTick`` objects into a shared
asyncio queue managed by ``BrokerConnectionManager``.
"""

from .base import BrokerAdapterBase
from .connection_manager import BrokerConnectionManager

__all__ = [
    "BrokerAdapterBase",
    "BrokerConnectionManager",
]
