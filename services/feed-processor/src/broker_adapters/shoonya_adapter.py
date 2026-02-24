"""Shoonya (Finvasia) broker adapter -- wraps ``NorenApi`` from smartapi-python.

Shoonya's WebSocket is started via ``api.start_websocket()`` which blocks
and runs in its own thread.  The ``subscribe_callback`` fires on every tick.
Authentication requires TOTP (via ``pyotp``).

SDK docs: https://www.shoonya.com/api-documentation
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time

from ..models import ConnectionState, NormalizedTick
from .base import BrokerAdapterBase

logger = logging.getLogger(__name__)


class ShoonyaAdapter(BrokerAdapterBase):
    """Wraps ``NorenApi`` (smartapi-python) for Shoonya market data."""

    broker_name = "shoonya"

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        super().__init__(loop)
        self._api = None
        self._ws_thread: threading.Thread | None = None
        self._stored_credentials: dict | None = None
        self._session_token: str = ""

    # ── Lifecycle ──────────────────────────────────────────────────────

    def connect(self, credentials: dict) -> None:
        self._stored_credentials = credentials
        self._login(credentials)

        # Start WebSocket in a daemon thread with reconnection
        self._ws_thread = threading.Thread(
            target=self._run_ws, daemon=True, name="shoonya-ws",
        )
        self._ws_thread.start()

    def _login(self, credentials: dict) -> None:
        """Perform Shoonya login with TOTP 2FA."""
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

        self._session_token = ret.get("susertoken", "")
        logger.info("[shoonya] Login successful")

    def _run_ws(self) -> None:
        """Blocking WS loop with reconnection on disconnect."""
        while self._auto_reconnect:
            try:
                self._api.start_websocket(
                    order_update_callback=self._on_order_update,
                    subscribe_callback=self._on_message,
                    socket_open_callback=self._on_ws_open,
                    socket_close_callback=self._on_ws_close,
                    socket_error_callback=self._on_ws_error,
                )
            except Exception:
                logger.exception("[shoonya] WS died")

            if not self._auto_reconnect:
                break

            delay = min(
                self.RECONNECT_BASE_DELAY * (2 ** self._reconnect_attempts),
                self.RECONNECT_MAX_DELAY,
            )
            self._reconnect_attempts += 1
            logger.info(
                "[shoonya] Reconnecting in %.1fs (attempt %d)",
                delay, self._reconnect_attempts,
            )
            time.sleep(delay)

            # Re-login (Shoonya sessions expire on disconnect)
            try:
                self._login(self._stored_credentials)
                # Re-subscribe to previously subscribed symbols
                for sym in list(self._subscribed_symbols):
                    self._api.subscribe(sym)
                self._reconnect_attempts = 0
            except Exception:
                logger.exception("[shoonya] Re-login failed")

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

    def get_historical(  # noqa: ARG002
        self, symbol: str, interval: str, from_date: str, to_date: str,
    ) -> list[dict]:
        """Fetch historical candles via Shoonya get_time_price_series."""
        if self._api is None:
            raise RuntimeError("Shoonya API not initialised")
        # Parse exchange|token format
        parts = symbol.split("|")
        exchange = parts[0] if len(parts) > 1 else "NSE"
        token = parts[1] if len(parts) > 1 else symbol
        try:
            data = self._api.get_time_price_series(
                exchange=exchange, token=token,
                starttime=from_date, endtime=to_date,
            )
            if not isinstance(data, list):
                return []
            return [
                {
                    "date": c.get("time", ""),
                    "open": float(c.get("into", 0)),
                    "high": float(c.get("inth", 0)),
                    "low": float(c.get("intl", 0)),
                    "close": float(c.get("intc", 0)),
                    "volume": int(c.get("intv", 0)),
                }
                for c in data
            ]
        except Exception:
            logger.exception("[shoonya] get_historical error")
            return []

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
            if self._redis and self._loop and self._loop.is_running():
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
            elif self._redis:
                logger.warning("[shoonya] Event loop closed — dropping order update event")
        except Exception:
            logger.exception("[shoonya] Error handling order update push")

    def _on_ws_open(self) -> None:
        self._on_connect()

    def _on_ws_close(self) -> None:
        self._on_close()

    def _on_ws_error(self, error) -> None:
        self._on_error(str(error))
