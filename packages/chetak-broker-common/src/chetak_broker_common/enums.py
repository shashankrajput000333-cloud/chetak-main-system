"""Broker enums shared across Feed Processor and OMS."""

from enum import Enum


class BrokerName(str, Enum):
    """Supported broker identifiers."""

    FYERS = "fyers"
    ZERODHA = "zerodha"
    UPSTOX = "upstox"
    SHOONYA = "shoonya"


class ConnectionState(str, Enum):
    """WebSocket connection lifecycle states."""

    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    ERROR = "error"
