"""Anti-Corruption Layer — normalizes broker-specific data to internal domain.

Each broker returns orders, fills, and positions in its own format.
These translators ensure broker API quirks never leak into OMS core:

    Fyers:   NSE:RELIANCE-EQ → NSE:RELIANCE,  status "2" → "filled"
    Zerodha: instrument_token 738561 → NSE:RELIANCE, "COMPLETE" → "filled"
    Upstox:  NSE_EQ|RELIANCE → NSE:RELIANCE, "complete" → "filled"
    Shoonya: RELIANCE-EQ → NSE:RELIANCE, "COMPLETE" → "filled"

Usage::

    from src.oms.execution.anti_corruption import get_translator

    translator = get_translator("fyers")
    internal_fill = translator.normalize_fill(broker_fill_data)
    broker_order = translator.to_broker_order(internal_order_request)
"""
from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Normalized Domain Types (what OMS expects)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class NormalizedFill:
    """Broker-agnostic fill representation."""

    broker_fill_id: str
    broker_order_id: str
    symbol: str           # Canonical: "NSE:RELIANCE"
    side: str             # "buy" or "sell"
    quantity: int
    price: float
    timestamp_epoch_ms: int = 0
    exchange: str = "NSE"


@dataclass(frozen=True, slots=True)
class NormalizedOrderStatus:
    """Broker-agnostic order status."""

    broker_order_id: str
    status: str           # "submitted", "partial", "filled", "cancelled", "rejected"
    filled_qty: int = 0
    pending_qty: int = 0
    avg_price: float = 0.0
    message: str = ""


# ---------------------------------------------------------------------------
# Status Mapping Tables
# ---------------------------------------------------------------------------


_FYERS_STATUS_MAP: dict[str | int, str] = {
    1: "submitted", 2: "filled", 4: "cancelled",
    5: "rejected", 6: "partial",
    "1": "submitted", "2": "filled", "4": "cancelled",
    "5": "rejected", "6": "partial",
}

_ZERODHA_STATUS_MAP: dict[str, str] = {
    "COMPLETE": "filled", "OPEN": "submitted", "OPEN PENDING": "submitted",
    "VALIDATION PENDING": "submitted", "PUT ORDER REQ RECEIVED": "submitted",
    "TRIGGER PENDING": "submitted", "CANCELLED": "cancelled",
    "REJECTED": "rejected", "MODIFY VALIDATION PENDING": "submitted",
    "MODIFY PENDING": "submitted", "CANCEL PENDING": "submitted",
}

_UPSTOX_STATUS_MAP: dict[str, str] = {
    "complete": "filled", "open": "submitted", "pending": "submitted",
    "cancelled": "cancelled", "rejected": "rejected",
    "after market order req received": "submitted",
    "modify pending": "submitted", "cancel pending": "submitted",
    "not cancelled": "submitted", "not modified": "submitted",
}

_SHOONYA_STATUS_MAP: dict[str, str] = {
    "COMPLETE": "filled", "OPEN": "submitted", "PENDING": "submitted",
    "TRIGGER_PENDING": "submitted", "CANCELED": "cancelled",
    "CANCELLED": "cancelled", "REJECTED": "rejected",
}


# ---------------------------------------------------------------------------
# Abstract Translator
# ---------------------------------------------------------------------------


class BrokerTranslator(ABC):
    """Translates between broker-specific and internal formats."""

    @abstractmethod
    def normalize_symbol(self, broker_symbol: str) -> str:
        """Convert broker symbol to canonical format (e.g., ``NSE:RELIANCE``)."""
        ...

    @abstractmethod
    def to_broker_symbol(self, canonical: str) -> str:
        """Convert canonical symbol to broker format."""
        ...

    @abstractmethod
    def normalize_status(self, broker_status: str | int) -> str:
        """Normalize broker order status to internal enum value."""
        ...

    @abstractmethod
    def normalize_fill(self, raw: dict[str, Any]) -> NormalizedFill:
        """Extract a normalized fill from broker-specific fill data."""
        ...

    @abstractmethod
    def normalize_order_status(self, raw: dict[str, Any]) -> NormalizedOrderStatus:
        """Extract normalized order status from broker response."""
        ...


# ---------------------------------------------------------------------------
# Concrete Translators
# ---------------------------------------------------------------------------


# Indices that Fyers prefixes differently
_FYERS_INDEX_SYMBOLS = frozenset({
    "NIFTY50", "NIFTYBANK", "NIFTYIT", "NIFTYNXT50", "NIFTYMIDCAP",
    "NIFTY100", "NIFTYFIN", "NIFTYPVTBANK",
})

_FYERS_SUFFIX_RE = re.compile(r"-(?:EQ|INDEX|FUT|CE|PE)$")


class FyersTranslator(BrokerTranslator):
    """Fyers-specific symbol/status normalization."""

    def normalize_symbol(self, broker_symbol: str) -> str:
        return _FYERS_SUFFIX_RE.sub("", broker_symbol)

    def to_broker_symbol(self, canonical: str) -> str:
        parts = canonical.split(":")
        if len(parts) != 2:
            return canonical
        exchange, name = parts
        if name in _FYERS_INDEX_SYMBOLS:
            return f"{exchange}:{name}-INDEX"
        return f"{exchange}:{name}-EQ"

    def normalize_status(self, broker_status: str | int) -> str:
        return _FYERS_STATUS_MAP.get(broker_status, "submitted")

    def normalize_fill(self, raw: dict[str, Any]) -> NormalizedFill:
        return NormalizedFill(
            broker_fill_id=str(raw.get("id", raw.get("tradebook_id", ""))),
            broker_order_id=str(raw.get("orderNumber", raw.get("order_id", ""))),
            symbol=self.normalize_symbol(str(raw.get("symbol", ""))),
            side="buy" if str(raw.get("side", "1")) == "1" else "sell",
            quantity=int(raw.get("tradedQty", raw.get("qty", 0))),
            price=float(raw.get("tradePrice", raw.get("price", 0))),
            timestamp_epoch_ms=int(raw.get("orderDateTime", 0)),
        )

    def normalize_order_status(self, raw: dict[str, Any]) -> NormalizedOrderStatus:
        return NormalizedOrderStatus(
            broker_order_id=str(raw.get("id", raw.get("order_id", ""))),
            status=self.normalize_status(raw.get("status", 1)),
            filled_qty=int(raw.get("filledQty", 0)),
            pending_qty=int(raw.get("remainingQuantity", 0)),
            avg_price=float(raw.get("tradedPrice", 0)),
            message=str(raw.get("message", "")),
        )


class ZerodhaTranslator(BrokerTranslator):
    """Zerodha (Kite) specific normalization."""

    def normalize_symbol(self, broker_symbol: str) -> str:
        return f"NSE:{broker_symbol}" if ":" not in broker_symbol else broker_symbol

    def to_broker_symbol(self, canonical: str) -> str:
        return canonical.split(":")[-1] if ":" in canonical else canonical

    def normalize_status(self, broker_status: str | int) -> str:
        return _ZERODHA_STATUS_MAP.get(str(broker_status).upper(), "submitted")

    def normalize_fill(self, raw: dict[str, Any]) -> NormalizedFill:
        return NormalizedFill(
            broker_fill_id=str(raw.get("trade_id", raw.get("fill_id", ""))),
            broker_order_id=str(raw.get("order_id", "")),
            symbol=self.normalize_symbol(str(raw.get("tradingsymbol", ""))),
            side=str(raw.get("transaction_type", "BUY")).lower(),
            quantity=int(raw.get("filled_quantity", raw.get("quantity", 0))),
            price=float(raw.get("average_price", 0)),
        )

    def normalize_order_status(self, raw: dict[str, Any]) -> NormalizedOrderStatus:
        return NormalizedOrderStatus(
            broker_order_id=str(raw.get("order_id", "")),
            status=self.normalize_status(raw.get("status", "")),
            filled_qty=int(raw.get("filled_quantity", 0)),
            pending_qty=int(raw.get("pending_quantity", 0)),
            avg_price=float(raw.get("average_price", 0)),
            message=str(raw.get("status_message", "")),
        )


class UpstoxTranslator(BrokerTranslator):
    """Upstox-specific normalization."""

    def normalize_symbol(self, broker_symbol: str) -> str:
        # Upstox: "NSE_EQ|RELIANCE" → "NSE:RELIANCE"
        if "|" in broker_symbol:
            parts = broker_symbol.split("|")
            exchange = parts[0].split("_")[0]
            return f"{exchange}:{parts[1]}"
        return broker_symbol

    def to_broker_symbol(self, canonical: str) -> str:
        if ":" in canonical:
            exchange, name = canonical.split(":", 1)
            return f"{exchange}_EQ|{name}"
        return canonical

    def normalize_status(self, broker_status: str | int) -> str:
        return _UPSTOX_STATUS_MAP.get(str(broker_status).lower(), "submitted")

    def normalize_fill(self, raw: dict[str, Any]) -> NormalizedFill:
        return NormalizedFill(
            broker_fill_id=str(raw.get("trade_id", "")),
            broker_order_id=str(raw.get("order_id", "")),
            symbol=self.normalize_symbol(str(raw.get("instrument_token", raw.get("trading_symbol", "")))),
            side=str(raw.get("transaction_type", "BUY")).lower(),
            quantity=int(raw.get("traded_quantity", raw.get("quantity", 0))),
            price=float(raw.get("average_price", 0)),
        )

    def normalize_order_status(self, raw: dict[str, Any]) -> NormalizedOrderStatus:
        return NormalizedOrderStatus(
            broker_order_id=str(raw.get("order_id", "")),
            status=self.normalize_status(raw.get("status", "")),
            filled_qty=int(raw.get("filled_quantity", 0)),
            pending_qty=int(raw.get("pending_quantity", 0)),
            avg_price=float(raw.get("average_price", 0)),
            message=str(raw.get("status_message", "")),
        )


class ShoonyaTranslator(BrokerTranslator):
    """Shoonya-specific normalization."""

    def normalize_symbol(self, broker_symbol: str) -> str:
        clean = broker_symbol.replace("-EQ", "")
        return f"NSE:{clean}" if ":" not in clean else clean

    def to_broker_symbol(self, canonical: str) -> str:
        return canonical.split(":")[-1] if ":" in canonical else canonical

    def normalize_status(self, broker_status: str | int) -> str:
        return _SHOONYA_STATUS_MAP.get(str(broker_status).upper(), "submitted")

    def normalize_fill(self, raw: dict[str, Any]) -> NormalizedFill:
        return NormalizedFill(
            broker_fill_id=str(raw.get("flid", "")),
            broker_order_id=str(raw.get("norenordno", "")),
            symbol=self.normalize_symbol(str(raw.get("tsym", ""))),
            side="buy" if str(raw.get("trantype", "B")).upper() == "B" else "sell",
            quantity=int(raw.get("fillshares", raw.get("qty", 0))),
            price=float(raw.get("flprc", 0)),
        )

    def normalize_order_status(self, raw: dict[str, Any]) -> NormalizedOrderStatus:
        return NormalizedOrderStatus(
            broker_order_id=str(raw.get("norenordno", "")),
            status=self.normalize_status(raw.get("status", "")),
            filled_qty=int(raw.get("fillshares", 0)),
            pending_qty=int(raw.get("qty", 0)) - int(raw.get("fillshares", 0)),
            avg_price=float(raw.get("avgprc", 0)),
            message=str(raw.get("rejreason", "")),
        )


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

_TRANSLATORS: dict[str, type[BrokerTranslator]] = {
    "fyers": FyersTranslator,
    "zerodha": ZerodhaTranslator,
    "upstox": UpstoxTranslator,
    "shoonya": ShoonyaTranslator,
}


def get_translator(broker: str) -> BrokerTranslator:
    """Return a translator for the given broker name.

    Falls back to ``FyersTranslator`` if broker is unknown.
    """
    cls = _TRANSLATORS.get(broker.lower(), FyersTranslator)
    return cls()
