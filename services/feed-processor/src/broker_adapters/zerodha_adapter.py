"""Zerodha broker adapter -- wraps ``kiteconnect.KiteTicker``.

KiteTicker runs a threaded WebSocket and delivers ticks as a list of
dicts via ``on_ticks(ws, ticks)``.  This adapter normalises each dict
and bridges it to the asyncio tick queue.

SDK docs: https://kite.trade/docs/pykiteconnect/v4/
"""

from __future__ import annotations

import asyncio
import logging

from ..models import ConnectionState, NormalizedTick
from .base import BrokerAdapterBase

logger = logging.getLogger(__name__)


class ZerodhaAdapter(BrokerAdapterBase):
    """Wraps ``kiteconnect.KiteTicker``."""

    broker_name = "zerodha"

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        super().__init__(loop)
        self._kws = None
        self._instrument_cache: dict[str, int] = {}  # symbol -> token
        self._token_to_symbol: dict[int, str] = {}    # token -> symbol

    # ── Lifecycle ──────────────────────────────────────────────────────

    def connect(self, credentials: dict) -> None:
        from kiteconnect import KiteTicker

        api_key = credentials["api_key"]
        access_token = credentials["access_token"]

        self._kws = KiteTicker(api_key, access_token)
        self._kws.on_ticks = self._on_ticks
        self._kws.on_order_update = self._on_order_update
        self._kws.on_connect = self._on_ws_connect
        self._kws.on_close = self._on_close
        self._kws.on_error = self._on_error
        self._kws.on_reconnect = self._on_reconnect
        self._kws.connect(threaded=True)  # SDK runs in its own thread

    def subscribe(self, symbols: list[str], mode: str = "MODE_L2_FULL") -> None:
        if self._kws is None:
            logger.error("Cannot subscribe: Zerodha WS not connected")
            return
        tokens = self._resolve_tokens(symbols)
        if tokens:
            self._kws.subscribe(tokens)
            if mode == "MODE_L1_QUOTE":
                self._kws.set_mode(self._kws.MODE_QUOTE, tokens)
            else:
                self._kws.set_mode(self._kws.MODE_FULL, tokens)
            self._subscribed_symbols.update(symbols)
            logger.info("[zerodha] Subscribed to %d instruments in %s mode", len(tokens), mode)

    def disconnect(self) -> None:
        if self._kws is not None:
            try:
                self._kws.close()
            except Exception:
                logger.exception("Error closing Zerodha WS")
        self._state = ConnectionState.DISCONNECTED

    # ── Normalisation ──────────────────────────────────────────────────

    def normalize(self, raw: dict) -> NormalizedTick:
        token = raw.get("instrument_token", 0)
        symbol = self._token_to_symbol.get(token, str(token))

        # last_trade_time may be a datetime object or epoch int/float
        ltt = raw.get("last_trade_time")
        if ltt is None:
            ts = 0
        elif isinstance(ltt, (int, float)):
            ts = int(ltt * 1_000) if ltt < 1e12 else int(ltt)
        else:
            ts = int(ltt.timestamp() * 1_000)

        depth = raw.get("depth", {})
        buy_depth = depth.get("buy", [{}])
        sell_depth = depth.get("sell", [{}])

        return NormalizedTick(
            symbol=symbol,
            timestamp=ts,
            price=raw.get("last_price", 0.0),
            volume=int(raw.get("volume_traded", 0)),
            bid=buy_depth[0].get("price", 0.0) if buy_depth else 0.0,
            ask=sell_depth[0].get("price", 0.0) if sell_depth else 0.0,
            broker="zerodha",
            sequence=int(raw.get("exchange_timestamp", 0)),
        )

    # ── SDK callbacks (run in SDK thread) ──────────────────────────────

    def _on_ticks(self, _ws, ticks: list[dict]) -> None:
        """KiteTicker sends ticks as a list."""
        for raw in ticks:
            try:
                tick = self.normalize(raw)
                self._bridge_tick(tick)
            except Exception:
                logger.exception("[zerodha] Error normalising tick")

    def _on_ws_connect(self, ws, response) -> None:  # noqa: ARG002
        self._on_connect()

    def _on_order_update(self, ws, data: dict) -> None:
        """Called by KiteTicker when an order is updated."""
        try:
            # We must publish this to Redis pub/sub for the OMS Gateway to intercept
            if self._redis:
                import orjson
                # Transform to standard internal webhook schema or forward as-is.
                # Here we forward as is, wrapped with a broker stamp.
                payload = {
                    "broker": "zerodha",
                    "event_type": "order_update_ws",
                    "raw_data": data,
                }
                asyncio.run_coroutine_threadsafe(
                    self._redis.publish("orders:updates", orjson.dumps(payload)),
                    self._loop
                )
        except Exception:
            logger.exception("[zerodha] Error handling order update push")

    # ── Instrument token resolution ────────────────────────────────────

    def _resolve_tokens(self, symbols: list[str]) -> list[int]:
        """Convert canonical symbols to Zerodha instrument tokens.

        Symbols are expected in ``EXCHANGE:SYMBOL`` format (e.g.
        ``NSE:RELIANCE-EQ``).  We strip the exchange prefix and look up
        the numeric token.
        """
        tokens: list[int] = []
        for sym in symbols:
            cached = self._instrument_cache.get(sym)
            if cached is not None:
                tokens.append(cached)
            else:
                # In production, instrument tokens come from kite.instruments()
                # or a Redis cache populated at session start.
                logger.warning(
                    "[zerodha] No instrument token for %s -- "
                    "register via set_instrument_map()",
                    sym,
                )
        return tokens

    def set_instrument_map(self, mapping: dict[str, int]) -> None:
        """Pre-populate instrument token cache.

        Args:
            mapping: ``{ "NSE:RELIANCE-EQ": 738561, ... }``
        """
        self._instrument_cache.update(mapping)
        self._token_to_symbol.update(
            {token: sym for sym, token in mapping.items()}
        )
