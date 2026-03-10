"""Fyers broker adapter -- wraps ``fyers-apiv3`` FyersDataSocket + FyersOrderSocket.

Two separate WebSocket connections:
  * ``FyersDataSocket``  → market data ticks (``wss://socket.fyers.in/data/v3``)
  * ``FyersOrderSocket`` → order/trade/position updates (``wss://socket.fyers.in/trade/v3``)

Both are singletons -- only ONE instance per process.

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


def _normalize_fyers_symbol(raw_symbol: str) -> str:
    """Convert Fyers symbol to canonical format.

    Fyers uses segment suffixes that other services don't:
      ``NSE:RELIANCE-EQ``    → ``NSE:RELIANCE``     (equity)
      ``NSE:NIFTY50-INDEX``  → ``NSE:NIFTY50``      (index)
      ``NSE:NIFTY24FEB18CE`` → ``NSE:NIFTY24FEB18CE`` (F&O, unchanged)
    """
    if raw_symbol.endswith("-EQ"):
        return raw_symbol[:-3]
    if raw_symbol.endswith("-INDEX"):
        return raw_symbol[:-6]
    return raw_symbol


# Known index symbols that need -INDEX suffix for Fyers REST API
_INDEX_SYMBOLS = frozenset({"NIFTY50", "NIFTYBANK", "NIFTY", "BANKNIFTY", "FINNIFTY",
                            "MIDCPNIFTY", "NIFTY100", "NIFTYNXT50", "INDIA VIX"})


def _to_fyers_symbol(canonical: str) -> str:
    """Convert canonical symbol to Fyers REST API format.

    Reverse of ``_normalize_fyers_symbol()``:
      ``NSE:RELIANCE``  → ``NSE:RELIANCE-EQ``    (equity)
      ``NSE:NIFTY50``   → ``NSE:NIFTY50-INDEX``  (index)
    Symbols that already have -EQ/-INDEX suffix are unchanged.
    """
    if canonical.endswith(("-EQ", "-INDEX")):
        return canonical
    # Extract tradingsymbol part after exchange prefix
    parts = canonical.split(":", 1)
    tradingsymbol = parts[1] if len(parts) == 2 else canonical
    if tradingsymbol in _INDEX_SYMBOLS:
        return f"{canonical}-INDEX"
    return f"{canonical}-EQ"


class FyersAdapter(BrokerAdapterBase):
    """Wraps ``fyers_apiv3.FyersWebsocket.data_ws.FyersDataSocket``."""

    broker_name = "fyers"

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        super().__init__(loop)
        self._ws = None
        self._ws_thread: threading.Thread | None = None
        self._order_ws = None
        self._order_ws_thread: threading.Thread | None = None
        self._fyers_model = None  # REST client for quotes/history

    # ── Lifecycle ──────────────────────────────────────────────────────

    def connect(self, credentials: dict) -> None:
        from fyers_apiv3.FyersWebsocket import data_ws

        access_token = credentials["access_token"]
        client_id = credentials.get("client_id", "")

        # Fyers expects token in format "CLIENT_ID:ACCESS_TOKEN"
        token = f"{client_id}:{access_token}" if client_id and ":" not in access_token else access_token

        # Initialise Fyers REST client for quotes + historical data
        # FyersModel internally constructs header as "client_id:token", so pass
        # only the raw access_token (without client_id: prefix) to avoid
        # double-prefixing.  WebSocket uses the full "client_id:access_token".
        raw_token = token.split(":", 1)[1] if ":" in token else token
        try:
            from fyers_apiv3 import fyersModel

            self._fyers_model = fyersModel.FyersModel(
                client_id=client_id,
                token=raw_token,
                is_async=False,
                log_path="",
            )
            logger.info("[fyers] REST client (FyersModel) initialised")
        except ImportError:
            logger.warning("[fyers] fyers_apiv3.fyersModel not available -- REST APIs disabled")

        self._ws = data_ws.FyersDataSocket(
            access_token=token,
            write_to_file=False,
            reconnect=True,          # SDK-managed reconnection
            litemode=credentials.get("litemode", False),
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

        # ── Order/Trade/Position WebSocket ──
        self._start_order_ws(token)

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

    def _start_order_ws(self, token: str) -> None:
        """Start FyersOrderSocket for order/trade/position updates.

        Separate WebSocket at ``wss://socket.fyers.in/trade/v3``.
        Publishes updates to Redis ``orders:updates`` channel.
        """
        try:
            from fyers_apiv3.FyersWebsocket import order_ws

            self._order_ws = order_ws.FyersOrderSocket(
                access_token=token,
                write_to_file=False,
                on_connect=self._on_order_ws_connect,
                on_close=self._on_order_ws_close,
                on_error=self._on_order_ws_error,
                on_orders=self._on_order_update,
                on_trades=self._on_trade_update,
                on_positions=self._on_position_update,
                on_general=self._on_general_update,
                log_path="",
            )
            self._order_ws.connect()
            self._order_ws_thread = threading.Thread(
                target=self._order_ws.keep_running,
                daemon=True,
                name="fyers-order-ws",
            )
            self._order_ws_thread.start()
            logger.info("[fyers] Order WebSocket started")
        except ImportError:
            logger.warning(
                "[fyers] FyersOrderSocket not available in this SDK version -- "
                "order updates will not be received via WebSocket"
            )
        except Exception:
            logger.exception("[fyers] Failed to start order WebSocket")

    def disconnect(self) -> None:
        if self._order_ws is not None:
            try:
                self._order_ws.close_connection()
            except Exception:
                logger.exception("Error closing Fyers order WS")
        if self._ws is not None:
            try:
                self._ws.close_connection()
            except Exception:
                logger.exception("Error closing Fyers WS")
        self._state = ConnectionState.DISCONNECTED
        BROKER_CONNECTED.labels(broker=self.broker_name).set(0)

    def _teardown_sdk(self) -> None:
        """Destroy Fyers SDK singleton state.

        ``FyersDataSocket`` is a singleton — the constructor returns the SAME
        object if one already exists.  After ``close_connection()``, the stale
        singleton reference must be cleared so the next ``connect()`` creates
        a fresh instance.
        """
        if self._ws is not None:
            try:
                self._ws.close_connection()
            except Exception:
                pass
            self._ws = None
        if self._order_ws is not None:
            try:
                self._order_ws.close_connection()
            except Exception:
                pass
            self._order_ws = None
        self._ws_thread = None
        self._order_ws_thread = None
        self._fyers_model = None
        logger.info("[fyers] SDK teardown complete (singleton cleared)")

    def unsubscribe(self, symbols: list[str]) -> None:
        if self._ws is None:
            return
        self._ws.unsubscribe(symbols=symbols, data_type="SymbolUpdate")
        self._subscribed_symbols -= set(symbols)
        logger.info("[fyers] Unsubscribed from %d symbols", len(symbols))

    # ── REST API methods ───────────────────────────────────────────────

    def get_quote(self, symbols: list[str]) -> dict[str, dict]:
        """Get point-in-time quote snapshots via Fyers REST API."""
        if self._fyers_model is None:
            raise NotImplementedError("Fyers REST client not initialised")
        try:
            # Convert canonical symbols to Fyers format (NSE:RELIANCE → NSE:RELIANCE-EQ)
            fyers_symbols = [_to_fyers_symbol(s) for s in symbols]
            data = {"symbols": ",".join(fyers_symbols)}
            resp = self._fyers_model.quotes(data)
            if resp.get("s") != "ok":
                logger.warning("[fyers] quotes() failed: %s", resp.get("message"))
                return {}
            result: dict[str, dict] = {}
            for q in resp.get("d", []):
                v = q.get("v", {})
                result[q.get("n", "")] = {
                    "ltp": v.get("lp", 0.0),
                    "open": v.get("open_price", 0.0),
                    "high": v.get("high_price", 0.0),
                    "low": v.get("low_price", 0.0),
                    "close": v.get("prev_close_price", 0.0),
                    "volume": v.get("volume", 0),
                    "bid": v.get("bid", 0.0),
                    "ask": v.get("ask", 0.0),
                    "change_pct": v.get("ch", 0.0),
                }
            return result
        except Exception:
            logger.exception("[fyers] get_quote error")
            return {}

    def get_historical(
        self, symbol: str, interval: str, from_date: str, to_date: str,
    ) -> list[dict]:
        """Fetch historical OHLCV candles via Fyers REST API.

        Args:
            from_date/to_date: Either epoch seconds (str) or YYYY-MM-DD strings.
        """
        if self._fyers_model is None:
            raise NotImplementedError("Fyers REST client not initialised")
        # Map interval to Fyers resolution string
        resolution_map = {"1m": "1", "5m": "5", "15m": "15", "1h": "60", "1d": "1D"}
        resolution = resolution_map.get(interval, "1D")
        try:
            # Convert canonical symbol to Fyers format (NSE:RELIANCE → NSE:RELIANCE-EQ)
            fyers_symbol = _to_fyers_symbol(symbol)

            # Fyers SDK: date_format=1 expects YYYY-MM-DD strings.
            # Callers may pass epoch seconds — convert if numeric.
            range_from = self._to_date_str(from_date)
            range_to = self._to_date_str(to_date)

            data = {
                "symbol": fyers_symbol,
                "resolution": resolution,
                "date_format": 1,  # 1 = YYYY-MM-DD strings
                "range_from": range_from,
                "range_to": range_to,
                "cont_flag": 1,
            }
            resp = self._fyers_model.history(data)
            if resp.get("s") != "ok":
                logger.warning("[fyers] history() failed: %s", resp.get("message"))
                return []
            candles = resp.get("candles", [])
            return [
                {
                    "date": c[0],
                    "open": c[1],
                    "high": c[2],
                    "low": c[3],
                    "close": c[4],
                    "volume": c[5],
                }
                for c in candles
                if len(c) >= 6
            ]
        except Exception:
            logger.exception("[fyers] get_historical error")
            return []

    @staticmethod
    def _to_date_str(value: str) -> str:
        """Convert epoch seconds (as string) to YYYY-MM-DD, or pass through."""
        try:
            epoch = int(value)
            if epoch > 1_000_000_000:  # looks like epoch seconds
                from datetime import datetime, timedelta, timezone

                IST = timezone(timedelta(hours=5, minutes=30))
                return datetime.fromtimestamp(epoch, tz=IST).strftime("%Y-%m-%d")
        except (ValueError, TypeError):
            pass
        return value  # Already a date string

    # ── Normalisation ──────────────────────────────────────────────────

    def normalize(self, raw: dict) -> NormalizedTick:
        # Fyers SymbolUpdate field names (confirmed from live ticks 2026-02-23):
        #   ltp, vol_traded_today, exch_feed_time, bid_price, ask_price, bid_size,
        #   ask_size, last_traded_time, last_traded_qty, avg_trade_price,
        #   high_price, low_price, open_price, prev_close_price, ch, chp, type, symbol
        # Note: Index ticks (type="if") have fewer fields (no volume, no bid/ask).
        return NormalizedTick(
            symbol=_normalize_fyers_symbol(raw.get("symbol", "")),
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

    # ── Order WebSocket callbacks (run in order-ws thread) ────────────

    def _on_order_ws_connect(self) -> None:
        logger.info("[fyers] Order WebSocket connected")

    def _on_order_ws_close(self) -> None:
        logger.warning("[fyers] Order WebSocket closed")

    def _on_order_ws_error(self, error) -> None:
        logger.error("[fyers] Order WebSocket error: %s", error)

    def _on_order_update(self, message: dict) -> None:
        """Route Fyers order updates to OMS Gateway via Redis."""
        self._publish_order_event("order_update_ws", message)

    def _on_trade_update(self, message: dict) -> None:
        """Route Fyers trade updates to OMS Gateway via Redis."""
        self._publish_order_event("trade_update_ws", message)

    def _on_position_update(self, message: dict) -> None:
        """Route Fyers position updates to OMS Gateway via Redis."""
        self._publish_order_event("position_update_ws", message)

    def _on_general_update(self, message: dict) -> None:
        """Log general updates (exchange messages, alerts)."""
        logger.info("[fyers] General update: %s", message)

    def _publish_order_event(self, event_type: str, data: dict) -> None:
        """Publish order/trade/position event to Redis orders:updates channel."""
        try:
            if self._redis and self._loop and self._loop.is_running():
                import orjson

                payload = {
                    "broker": "fyers",
                    "event_type": event_type,
                    "raw_data": data,
                }
                asyncio.run_coroutine_threadsafe(
                    self._redis.publish("orders:updates", orjson.dumps(payload)),
                    self._loop,
                )
            elif self._redis:
                logger.warning("[fyers] Event loop closed — dropping %s event", event_type)
        except Exception:
            logger.exception("[fyers] Error publishing %s", event_type)

