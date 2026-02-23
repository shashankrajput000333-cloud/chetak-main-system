"""Shoonya (Finvasia) broker adapter -- wraps ``NorenApi`` from smartapi-python.

Shoonya's WebSocket is started via ``api.start_websocket()`` which blocks
and runs in its own thread.  The ``subscribe_callback`` fires on every tick.
Authentication requires TOTP (via ``pyotp``).

SDK docs: https://www.shoonya.com/api-documentation
"""

from __future__ import annotations

import asyncio
import logging

from ..models import ConnectionState, NormalizedTick
from .base import BrokerAdapterBase

logger = logging.getLogger(__name__)


class ShoonyaAdapter(BrokerAdapterBase):
    """Wraps ``NorenApi`` (smartapi-python) for Shoonya market data."""

    broker_name = "shoonya"

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        super().__init__(loop)
        self._api = None

    # ── Lifecycle ──────────────────────────────────────────────────────

    def connect(self, credentials: dict) -> None:
        import pyotp
        from NorenRestApiPy.NorenApi import NorenApi  # type: ignore[import-untyped]

        class ShoonyaApi(NorenApi):
            """Thin subclass to set host URLs."""

            def __init__(self) -> None:
                super().__init__(
                    host="https://api.shoonya.com/NorenWClientTP/",
                    websocket="wss://api.shoonya.com/NorenWSTP/",
                )

        self._api = ShoonyaApi()

        # Generate TOTP for 2FA
        totp = pyotp.TOTP(credentials["totp_secret"]).now()

        ret = self._api.login(
            userid=credentials["user_id"],
            password=credentials["password"],
            twoFA=totp,
            vendor_code=credentials["vendor_code"],
            api_secret=credentials["api_secret"],
            imei=credentials.get("imei", "abc1234"),
        )

        if not ret or ret.get("stat") != "Ok":
            self._state = ConnectionState.ERROR
            raise ConnectionError(f"[shoonya] Login failed: {ret}")

        logger.info("[shoonya] Login successful")

        # Start WebSocket (blocking -- called from executor thread)
        self._api.start_websocket(
            order_update_callback=self._on_order_update,
            subscribe_callback=self._on_message,
            socket_open_callback=self._on_ws_open,
            socket_close_callback=self._on_ws_close,
            socket_error_callback=self._on_ws_error,
        )

    def subscribe(self, symbols: list[str], mode: str = "MODE_L2_FULL") -> None:
        """Subscribe to instruments.

        Shoonya expects tokens in ``EXCHANGE|TOKEN_NUMBER`` format
        (e.g. ``NSE|26000``).
        """
        if self._api is None:
            logger.error("Cannot subscribe: Shoonya API not initialised")
            return
        for sym in symbols:
            self._api.subscribe(sym)
        self._subscribed_symbols.update(symbols)
        
        # Shoonya API does not have a native L1/L2 parameter in the subscribe string,
        # but we must accept `mode` to comply with BrokerAdapterBase.
        logger.info("[shoonya] Subscribed to %d instruments in %s mode", len(symbols), mode)

    def disconnect(self) -> None:
        if self._api is not None:
            try:
                self._api.close_websocket()
            except Exception:
                logger.exception("Error closing Shoonya WS")
        self._state = ConnectionState.DISCONNECTED

    def unsubscribe(self, symbols: list[str]) -> None:
        if self._api is None:
            return
        for sym in symbols:
            self._api.unsubscribe(sym)
        self._subscribed_symbols -= set(symbols)
        logger.info("[shoonya] Unsubscribed from %d instruments", len(symbols))

    # ── Normalisation ──────────────────────────────────────────────────

    def normalize(self, raw: dict) -> NormalizedTick:
        # Shoonya (NorenApi) touchline field names:
        #   tk: token (NSE|26000), lp: last price, v: volume,
        #   bp1-bp5: bid prices, sp1-sp5: ask prices,
        #   bq1-bq5: bid quantities, sq1-sq5: ask quantities,
        #   ft: feed time (epoch seconds), oi: open interest,
        #   op/hp/lp/cp: open/high/low/close (note: lp overloaded with last price)
        return NormalizedTick(
            symbol=raw.get("tk", ""),
            timestamp=int(raw.get("ft", 0)) * 1_000,  # seconds -> ms
            price=float(raw.get("lp", 0)),
            volume=int(raw.get("v", 0)),
            bid=float(raw.get("bp1", 0)),
            ask=float(raw.get("sp1", 0)),
            broker="shoonya",
            sequence=0,  # Shoonya has no per-tick sequence number; ft is feed time
        )

    # ── SDK callbacks (run in SDK thread) ──────────────────────────────

    def _on_message(self, message: dict) -> None:
        try:
            tick = self.normalize(message)
            self._bridge_tick(tick)
        except Exception:
            logger.exception("[shoonya] Error normalising tick")

    def _on_order_update(self, message: dict) -> None:
        """Route Shoonya order updates to OMS Gateway."""
        try:
            if self._redis:
                import orjson
                payload = {
                    "broker": "shoonya",
                    "event_type": "order_update_ws",
                    "raw_data": message,
                }
                asyncio.run_coroutine_threadsafe(
                    self._redis.publish("orders:updates", orjson.dumps(payload)),
                    self._loop
                )
        except Exception:
            logger.exception("[shoonya] Error handling order update push")

    def _on_ws_open(self) -> None:
        self._on_connect()

    def _on_ws_close(self) -> None:
        self._on_close()

    def _on_ws_error(self, error) -> None:
        self._on_error(str(error))
