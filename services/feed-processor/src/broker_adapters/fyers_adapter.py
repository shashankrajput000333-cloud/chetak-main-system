"""Fyers broker adapter -- wraps ``fyers-apiv3`` FyersDataSocket.

The Fyers SDK runs its WebSocket in a **background thread** with callbacks.
This adapter normalises the callback payloads and bridges them into the
asyncio tick queue via ``_bridge_tick()``.

SDK docs: https://myapi.fyers.in/docs/
"""

from __future__ import annotations

import asyncio
import logging
import threading

from ..metrics import BROKER_CONNECTED
from ..models import ConnectionState, NormalizedTick
from .base import BrokerAdapterBase

logger = logging.getLogger(__name__)


def _normalize_ts(ts: int | float) -> int:
    """Convert to epoch milliseconds.  Fyers may send seconds or ms."""
    ts_int = int(ts)
    if 0 < ts_int < 1_000_000_000_000:  # < 1e12 means seconds
        return ts_int * 1_000
    return ts_int


class FyersAdapter(BrokerAdapterBase):
    """Wraps ``fyers_apiv3.FyersWebsocket.data_ws.FyersDataSocket``."""

    broker_name = "fyers"

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        super().__init__(loop)
        self._ws = None
        self._ws_thread: threading.Thread | None = None

    # ── Lifecycle ──────────────────────────────────────────────────────

    def connect(self, credentials: dict) -> None:
        from fyers_apiv3.FyersWebsocket import data_ws

        access_token = credentials["access_token"]
        client_id = credentials.get("client_id", "")

        # Fyers expects token in format "CLIENT_ID:ACCESS_TOKEN"
        if client_id and ":" not in access_token:
            token = f"{client_id}:{access_token}"
        else:
            token = access_token

        self._ws = data_ws.FyersDataSocket(
            access_token=token,
            write_to_file=False,
            reconnect=True,          # SDK-managed reconnection
            litemode=False,          # full tick (not just LTP)
            on_connect=self._on_connect,
            on_close=self._on_close,
            on_error=self._on_error,
            on_message=self._on_message,
            log_path="",
        )
        self._ws.connect()
        # The SDK's keep_running() blocks; run in a daemon thread
        self._ws_thread = threading.Thread(
            target=self._ws.keep_running,
            daemon=True,
            name="fyers-ws",
        )
        self._ws_thread.start()

    def subscribe(self, symbols: list[str], mode: str = "MODE_L2_FULL") -> None:
        if self._ws is None:
            logger.error("Cannot subscribe: Fyers WS not connected")
            return

        # Fyers SDK has two data types:
        #   "SymbolUpdate" → ltp, volume, bid, ask, ohlc, timestamps (what normalize() expects)
        #   "DepthUpdate"  → bid_price1..5, ask_price1..5, bid_size1..5 (L2 order book only)
        # DepthUpdate does NOT include ltp/volume, causing price=0.0 in normalize().
        # Always use SymbolUpdate for the primary tick feed.
        data_type = "SymbolUpdate"
        self._ws.subscribe(symbols=symbols, data_type=data_type)
        self._subscribed_symbols.update(symbols)
        logger.info("[fyers] Subscribed to %d symbols as %s (requested %s)",
                    len(symbols), data_type, mode)

    def disconnect(self) -> None:
        if self._ws is not None:
            try:
                self._ws.close_connection()
            except Exception:
                logger.exception("Error closing Fyers WS")
        self._state = ConnectionState.DISCONNECTED
        BROKER_CONNECTED.labels(broker=self.broker_name).set(0)

    def unsubscribe(self, symbols: list[str]) -> None:
        if self._ws is None:
            return
        self._ws.unsubscribe(symbols=symbols, data_type="SymbolUpdate")
        self._subscribed_symbols -= set(symbols)
        logger.info("[fyers] Unsubscribed from %d symbols", len(symbols))

    # ── Normalisation ──────────────────────────────────────────────────

    def normalize(self, raw: dict) -> NormalizedTick:
        # Fyers SymbolUpdate field names (confirmed from live ticks 2026-02-23):
        #   ltp, vol_traded_today, exch_feed_time, bid_price, ask_price, bid_size,
        #   ask_size, last_traded_time, last_traded_qty, avg_trade_price,
        #   high_price, low_price, open_price, prev_close_price, ch, chp, type, symbol
        # Note: Index ticks (type="if") have fewer fields (no volume, no bid/ask).
        return NormalizedTick(
            symbol=raw.get("symbol", ""),
            timestamp=_normalize_ts(raw.get("exch_feed_time", 0)),
            price=raw.get("ltp", 0.0),
            volume=int(raw.get("vol_traded_today", 0)),
            bid=raw.get("bid_price", 0.0),
            ask=raw.get("ask_price", 0.0),
            broker="fyers",
            sequence=0,  # Fyers SymbolUpdate has no sequence number
        )

    # ── SDK callbacks (run in SDK thread) ──────────────────────────────

    def _on_message(self, message: dict) -> None:
        """Called by the Fyers SDK in its thread on every tick."""
        try:
            # Skip empty messages (subscription acks, heartbeats)
            if not message.get("symbol"):
                return
            tick = self.normalize(message)
            self._bridge_tick(tick)
        except Exception:
            logger.exception("[fyers] Error normalising tick")

