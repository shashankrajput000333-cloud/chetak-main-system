"""Upstox broker adapter -- wraps ``upstox-python-sdk``.

Two separate WebSocket connections:
  * Market data WebSocket → protobuf-encoded ticks (``MarketDataFeed``)
  * Order update WebSocket → JSON order/trade status updates

**Important**: Upstox sends market data as **protobuf-encoded** messages
over WebSocket, NOT JSON.  ``orjson.loads()`` will fail on these payloads.
The adapter must decode the protobuf ``MarketDataFeed`` message before
normalising.

SDK docs: https://upstox.com/developer/api-documentation/
"""

from __future__ import annotations

import asyncio
import logging
import threading

from ..models import ConnectionState, NormalizedTick
from .base import BrokerAdapterBase

logger = logging.getLogger(__name__)


class UpstoxAdapter(BrokerAdapterBase):
    """Wraps ``upstox_client.WebsocketApi`` with protobuf decoding."""

    broker_name = "upstox"

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        super().__init__(loop)
        self._ws = None
        self._ws_thread: threading.Thread | None = None
        self._ws_url: str = ""
        self._order_ws = None
        self._order_ws_thread: threading.Thread | None = None
        self._rest_client = None  # httpx client for REST quotes/history
        self._instrument_cache: dict[str, str] = {}  # canonical -> instrument_key

    # ── Lifecycle ──────────────────────────────────────────────────────

    def connect(self, credentials: dict) -> None:
        import upstox_client

        access_token = credentials.get("access_token", "")
        if not access_token:
            raise ConnectionError(
                "[upstox] No access_token provided. Generate via backend OAuth: "
                "GET /api/v1/brokers/upstox/auth-url -> browser login -> "
                "POST /api/v1/brokers/upstox/exchange-token"
            )

        self._api_key = credentials.get("api_key", "")

        # Initialise REST client for quotes + historical
        import httpx
        self._rest_client = httpx.Client(
            base_url="https://api.upstox.com/v2",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json",
            },
            timeout=15.0,
        )

        # Fetch instruments for symbol resolution
        self._fetch_instruments()

        config = upstox_client.Configuration()
        config.access_token = access_token
        api_client = upstox_client.ApiClient(config)

        # Obtain authorised WebSocket URL
        ws_api = upstox_client.WebsocketApi(api_client)
        api_version = credentials.get("api_version", "2.0")
        auth_response = ws_api.get_market_data_feed_authorize(
            api_version=api_version,
        )
        self._ws_url = auth_response.data.authorized_redirect_uri
        logger.info("[upstox] Authorized WS URL obtained")

        # Start WebSocket in a background thread
        self._ws_thread = threading.Thread(
            target=self._run_ws,
            daemon=True,
            name="upstox-ws",
        )
        self._ws_thread.start()

        # ── Order update WebSocket ──
        self._start_order_ws(api_client, api_version)

    def _fetch_instruments(self) -> None:
        """Fetch instrument list from Upstox for symbol resolution."""
        if self._rest_client is None:
            return
        try:
            resp = self._rest_client.get("/instruments", params={"exchange": "NSE_EQ"})
            if resp.status_code == 200:
                # CSV response: exchange,token,parent_token,symbol,name,...
                lines = resp.text.strip().split("\n")
                count = 0
                for line in lines[1:]:  # skip header
                    parts = line.split(",")
                    if len(parts) >= 4:
                        exchange = parts[0]
                        inst_key = parts[1]  # instrument_key
                        symbol = parts[3]
                        canonical = f"{exchange}:{symbol}"
                        self._instrument_cache[canonical] = inst_key
                        count += 1
                logger.info("[upstox] Loaded %d instrument mappings", count)
            else:
                logger.warning("[upstox] Instrument fetch failed: HTTP %d", resp.status_code)
        except Exception:
            logger.exception("[upstox] Failed to fetch instruments")

    def _run_ws(self) -> None:
        """Run the Upstox WebSocket connection (blocking, runs in thread)."""
        import websocket  # websocket-client library

        self._ws = websocket.WebSocketApp(
            self._ws_url,
            on_open=self._on_ws_open,
            on_message=self._on_ws_message,
            on_error=self._on_ws_error,
            on_close=self._on_ws_close,
        )
        self._ws.run_forever(ping_interval=30, ping_timeout=10)

    def _start_order_ws(self, api_client, api_version: str) -> None:
        """Start a separate WebSocket for order/trade updates.

        Uses ``WebsocketApi.get_order_update_feed_authorize()`` to get
        an authorised URL for the order update stream.
        """
        try:
            import upstox_client

            ws_api = upstox_client.WebsocketApi(api_client)
            order_auth = ws_api.get_order_update_feed_authorize(
                api_version=api_version,
            )
            order_ws_url = order_auth.data.authorized_redirect_uri
            logger.info("[upstox] Order update WS URL obtained")

            self._order_ws_thread = threading.Thread(
                target=self._run_order_ws,
                args=(order_ws_url,),
                daemon=True,
                name="upstox-order-ws",
            )
            self._order_ws_thread.start()
        except Exception:
            logger.exception(
                "[upstox] Failed to start order update WebSocket -- "
                "order updates will not be received"
            )

    def _run_order_ws(self, url: str) -> None:
        """Run the Upstox order update WebSocket (blocking, runs in thread)."""
        import websocket

        self._order_ws = websocket.WebSocketApp(
            url,
            on_open=self._on_order_ws_open,
            on_message=self._on_order_ws_message,
            on_error=self._on_order_ws_error,
            on_close=self._on_order_ws_close,
        )
        self._order_ws.run_forever(ping_interval=30, ping_timeout=10)

    def subscribe(self, symbols: list[str], mode: str = "MODE_L2_FULL") -> None:
        """Subscribe to instruments.

        Upstox requires instrument keys in ``EXCHANGE|SYMBOL`` format
        (e.g. ``NSE_EQ|INE002A01018``).  The caller is responsible for
        translating canonical symbols before passing them here.
        """
        if self._ws is None:
            logger.error("Cannot subscribe: Upstox WS not connected")
            return
        import json

        upstox_mode = "full" if mode == "MODE_L2_FULL" else "ltpc"

        payload = {
            "guid": "feed-processor",
            "method": "sub",
            "data": {
                "mode": upstox_mode,
                "instrumentKeys": symbols,
            },
        }
        self._ws.send(json.dumps(payload))
        self._subscribed_symbols.update(symbols)
        logger.info("[upstox] Subscribed to %d instruments in %s mode", len(symbols), mode)

    def disconnect(self) -> None:
        if self._order_ws is not None:
            try:
                self._order_ws.close()
            except Exception:
                logger.exception("Error closing Upstox order WS")
        if self._ws is not None:
            try:
                self._ws.close()
            except Exception:
                logger.exception("Error closing Upstox WS")
        if self._rest_client is not None:
            try:
                self._rest_client.close()
            except Exception:
                logger.exception("Error closing Upstox REST client")
        self._state = ConnectionState.DISCONNECTED

    def unsubscribe(self, symbols: list[str]) -> None:
        if self._ws is None:
            return
        import json

        payload = {
            "guid": "feed-processor",
            "method": "unsub",
            "data": {
                "instrumentKeys": symbols,
            },
        }
        self._ws.send(json.dumps(payload))
        self._subscribed_symbols -= set(symbols)
        logger.info("[upstox] Unsubscribed from %d instruments", len(symbols))

    # ── REST API methods ───────────────────────────────────────────────

    def get_quote(self, symbols: list[str]) -> dict[str, dict]:
        """Get point-in-time quote snapshots via Upstox REST API."""
        if self._rest_client is None:
            raise NotImplementedError("Upstox REST client not initialised")
        try:
            keys = ",".join(symbols)
            resp = self._rest_client.get(
                "/market-quote/quotes", params={"instrument_key": keys},
            )
            data = resp.json()
            result: dict[str, dict] = {}
            for key, q in data.get("data", {}).items():
                result[key] = {
                    "ltp": q.get("last_price", 0.0),
                    "open": q.get("ohlc", {}).get("open", 0.0),
                    "high": q.get("ohlc", {}).get("high", 0.0),
                    "low": q.get("ohlc", {}).get("low", 0.0),
                    "close": q.get("ohlc", {}).get("close", 0.0),
                    "volume": q.get("volume", 0),
                    "bid": q.get("depth", {}).get("buy", [{}])[0].get("price", 0.0) if q.get("depth") else 0.0,
                    "ask": q.get("depth", {}).get("sell", [{}])[0].get("price", 0.0) if q.get("depth") else 0.0,
                }
            return result
        except Exception:
            logger.exception("[upstox] get_quote error")
            return {}

    def get_historical(  # noqa: ARG002
        self, symbol: str, interval: str, from_date: str, to_date: str,
    ) -> list[dict]:
        """Fetch historical OHLCV candles via Upstox REST API.

        Note: ``from_date`` is accepted for ABC compatibility but Upstox
        historical candle endpoint only uses ``to_date`` in the URL path.
        """
        if self._rest_client is None:
            raise NotImplementedError("Upstox REST client not initialised")
        interval_map = {"1m": "1minute", "5m": "5minute", "15m": "15minute", "1h": "1hour", "1d": "day"}
        upstox_interval = interval_map.get(interval, "day")
        try:
            resp = self._rest_client.get(
                f"/market-quote/historical-candle/{symbol}/{upstox_interval}/{to_date}",
            )
            data = resp.json()
            candles = data.get("data", {}).get("candles", [])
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
            logger.exception("[upstox] get_historical error")
            return []

    # ── Normalisation ──────────────────────────────────────────────────

    def normalize(self, raw: dict) -> NormalizedTick:
        """Normalise a decoded Upstox feed dict.

        The raw dict is produced by ``_decode_protobuf`` after decoding the
        binary protobuf message from the WebSocket.

        Upstox protobuf MarketDataFeed field names:
          Full mode (ff): ltp (via ff.ltpc.ltp), v (volume), bp (best bid),
            ap (best ask), exchange_timestamp
          LTPC mode: ltp, ltt (last trade time), close
          instrument_key: exchange|isin format (e.g., "NSE_EQ|INE002A01018")
        """
        ts = raw.get("exchange_timestamp", 0)
        # Ensure millisecond precision (Upstox sometimes sends seconds for LTPC)
        if ts > 0 and ts < 1e12:
            ts *= 1_000

        return NormalizedTick(
            symbol=raw.get("instrument_key", ""),
            timestamp=ts,
            price=raw.get("last_traded_price", 0.0),
            volume=int(raw.get("volume", 0)),
            bid=raw.get("best_bid_price", 0.0),
            ask=raw.get("best_ask_price", 0.0),
            broker="upstox",
            sequence=0,  # Upstox has no per-tick sequence number
        )

    # ── SDK callbacks (run in WS thread) ───────────────────────────────

    def _on_ws_open(self, _ws) -> None:
        self._on_connect()

    def _on_ws_message(self, _ws, message: bytes) -> None:
        """Upstox sends protobuf-encoded messages.  Decode then normalise."""
        try:
            decoded = self._decode_protobuf(message)
            if decoded:
                for feed_data in decoded:
                    tick = self.normalize(feed_data)
                    self._bridge_tick(tick)
        except Exception:
            logger.exception("[upstox] Error decoding protobuf message")

    def _on_ws_error(self, _ws, error) -> None:
        self._on_error(str(error))

    def _on_ws_close(self, _ws, close_status_code, close_msg) -> None:
        logger.info(
            "[upstox] WS closed: %s %s", close_status_code, close_msg
        )
        self._on_close()

    # ── Order WebSocket callbacks (run in order-ws thread) ────────────

    def _on_order_ws_open(self, _ws) -> None:
        logger.info("[upstox] Order WebSocket connected")

    def _on_order_ws_message(self, _ws, message) -> None:
        """Route Upstox order updates to OMS Gateway via Redis."""
        try:
            import json

            data = json.loads(message) if isinstance(message, (str, bytes)) else message
            if self._redis and self._loop and self._loop.is_running():
                import orjson

                payload = {
                    "broker": "upstox",
                    "event_type": "order_update_ws",
                    "raw_data": data,
                }
                asyncio.run_coroutine_threadsafe(
                    self._redis.publish("orders:updates", orjson.dumps(payload)),
                    self._loop,
                )
            elif self._redis:
                logger.warning("[upstox] Event loop closed — dropping order update event")
        except Exception:
            logger.exception("[upstox] Error handling order update")

    def _on_order_ws_error(self, _ws, error) -> None:
        logger.error("[upstox] Order WebSocket error: %s", error)

    def _on_order_ws_close(self, _ws, close_status_code, close_msg) -> None:
        logger.warning(
            "[upstox] Order WS closed: %s %s", close_status_code, close_msg
        )

    # ── Protobuf decoding ──────────────────────────────────────────────

    @staticmethod
    def _decode_protobuf(data: bytes) -> list[dict]:
        """Decode Upstox protobuf ``MarketDataFeed`` message.

        Returns a list of per-instrument dicts with normalised field names.

        Strategy:
          1. Try Upstox SDK-provided protobuf stubs (fastest, most reliable)
          2. Fall back to raw protobuf wire-format parsing using
             ``google.protobuf`` (no generated stubs needed)
        """
        results: list[dict] = []
        try:
            # Attempt to use Upstox-provided protobuf stubs
            from upstox_client.feeder import (  # type: ignore[import-untyped]
                MarketDataFeed,
            )

            feed = MarketDataFeed()
            feed.ParseFromString(data)
            for key, val in feed.feeds.items():
                if val.HasField("ff"):
                    # Full-feed mode: LTP is nested under ff.ltpc.ltp or ff.ltp
                    ff = val.ff
                    ltpc = getattr(ff, "ltpc", None)
                    ltp = getattr(ltpc, "ltp", 0.0) if ltpc else getattr(ff, "ltp", 0.0)
                    ts = getattr(ff, "exchange_timestamp", 0)
                    vol = getattr(ff, "v", 0)
                    bp = getattr(ff, "bp", 0.0)
                    ap = getattr(ff, "ap", 0.0)
                else:
                    # LTPC-only mode
                    ltpc = val.ltpc
                    ltp = getattr(ltpc, "ltp", 0.0)
                    ts = getattr(ltpc, "ltt", 0)
                    vol = 0
                    bp = 0.0
                    ap = 0.0
                results.append(
                    {
                        "instrument_key": key,
                        "last_traded_price": ltp,
                        "volume": vol,
                        "exchange_timestamp": ts,
                        "best_bid_price": bp,
                        "best_ask_price": ap,
                    }
                )
        except ImportError:
            # SDK stubs not available -- use raw protobuf fallback
            logger.debug("[upstox] SDK protobuf stubs unavailable, using raw decode")
            results = _decode_protobuf_raw(data)
        except Exception:
            logger.exception("[upstox] Protobuf decode error")
        return results


# ── Raw protobuf fallback decoder ─────────────────────────────────────────

def _decode_varint(data: bytes, pos: int) -> tuple[int, int]:
    """Decode a protobuf varint starting at ``pos``. Returns (value, new_pos)."""
    result = 0
    shift = 0
    while pos < len(data):
        byte = data[pos]
        result |= (byte & 0x7F) << shift
        pos += 1
        if not (byte & 0x80):
            break
        shift += 7
    return result, pos


def _decode_fixed64(data: bytes, pos: int) -> tuple[float, int]:
    """Decode a 64-bit fixed-point (double) at ``pos``."""
    import struct
    val = struct.unpack_from("<d", data, pos)[0]
    return val, pos + 8


def _decode_protobuf_raw(data: bytes) -> list[dict]:
    """Best-effort raw protobuf decode for Upstox MarketDataFeed.

    This parser handles the wire format without generated stubs.
    The MarketDataFeed message structure (from Upstox proto):

    message MarketDataFeed {
      map<string, FeedResponse> feeds = 1;  // instrument_key -> feed
    }
    message FeedResponse {
      oneof {
        FullFeed ff = 1;
        LTPC ltpc = 2;
      }
    }
    message FullFeed {
      LTPC ltpc = 1;
      // ... many fields
    }
    message LTPC {
      double ltp = 1;      // last traded price
      int64 ltt = 2;       // last trade time
      double cp = 3;       // close price
    }

    A protobuf map<string, FeedResponse> is encoded as repeated
    sub-messages where each entry has field 1 = key (string) and
    field 2 = value (FeedResponse).
    """
    results: list[dict] = []
    try:
        pos = 0
        while pos < len(data):
            # Read field tag
            tag, pos = _decode_varint(data, pos)
            field_number = tag >> 3
            wire_type = tag & 0x07

            if field_number == 1 and wire_type == 2:
                # Length-delimited: map entry
                length, pos = _decode_varint(data, pos)
                entry_data = data[pos : pos + length]
                pos += length

                # Parse map entry: field 1 = key (string), field 2 = value (message)
                instrument_key, feed_data = _parse_map_entry(entry_data)
                if instrument_key and feed_data:
                    results.append(feed_data)
                    feed_data["instrument_key"] = instrument_key
            else:
                # Skip unknown field
                pos = _skip_field(data, pos, wire_type)
    except Exception:
        logger.exception("[upstox] Raw protobuf decode failed")
    return results


def _parse_map_entry(data: bytes) -> tuple[str, dict | None]:
    """Parse a single map<string, FeedResponse> entry."""
    key = ""
    feed_dict: dict = {
        "last_traded_price": 0.0,
        "volume": 0,
        "exchange_timestamp": 0,
        "best_bid_price": 0.0,
        "best_ask_price": 0.0,
    }

    pos = 0
    while pos < len(data):
        tag, pos = _decode_varint(data, pos)
        field_number = tag >> 3
        wire_type = tag & 0x07

        if field_number == 1 and wire_type == 2:
            # Key (string)
            length, pos = _decode_varint(data, pos)
            key = data[pos : pos + length].decode("utf-8", errors="replace")
            pos += length
        elif field_number == 2 and wire_type == 2:
            # Value (FeedResponse message)
            length, pos = _decode_varint(data, pos)
            value_data = data[pos : pos + length]
            pos += length
            _parse_feed_response(value_data, feed_dict)
        else:
            pos = _skip_field(data, pos, wire_type)

    return key, feed_dict if key else None


def _parse_feed_response(data: bytes, out: dict) -> None:
    """Parse FeedResponse: extract LTP, volume, timestamps from either ff or ltpc."""
    pos = 0
    while pos < len(data):
        tag, pos = _decode_varint(data, pos)
        field_number = tag >> 3
        wire_type = tag & 0x07

        if wire_type == 2:
            # Length-delimited sub-message (ff or ltpc)
            length, pos = _decode_varint(data, pos)
            sub_data = data[pos : pos + length]
            pos += length

            if field_number == 1:
                # FullFeed (ff) -- has nested ltpc plus volume, bid, ask
                _parse_full_feed(sub_data, out)
            elif field_number == 2:
                # LTPC only
                _parse_ltpc(sub_data, out)
        else:
            pos = _skip_field(data, pos, wire_type)


def _parse_full_feed(data: bytes, out: dict) -> None:
    """Parse FullFeed: extract ltpc + volume + bid/ask."""
    pos = 0
    while pos < len(data):
        if pos >= len(data):
            break
        tag, pos = _decode_varint(data, pos)
        field_number = tag >> 3
        wire_type = tag & 0x07

        if field_number == 1 and wire_type == 2:
            # Nested LTPC message
            length, pos = _decode_varint(data, pos)
            sub_data = data[pos : pos + length]
            pos += length
            _parse_ltpc(sub_data, out)
        elif wire_type == 1:
            # Fixed64 (double) -- various price fields
            val, pos = _decode_fixed64(data, pos)
            # Common FullFeed double fields by number:
            # We can't know exact field numbers without the .proto,
            # but volume and timestamps are typically varints
        elif wire_type == 0:
            # Varint -- volume, timestamps, counts
            val, pos = _decode_varint(data, pos)
            # Heuristic: large values > 1e9 are likely timestamps (epoch ms)
            if val > 1_000_000_000_000 and out["exchange_timestamp"] == 0:
                out["exchange_timestamp"] = val
            elif 0 < val < 1_000_000_000 and out["volume"] == 0 and field_number > 2:
                out["volume"] = val
        elif wire_type == 2:
            length, pos = _decode_varint(data, pos)
            pos += length  # skip unknown length-delimited
        else:
            pos = _skip_field(data, pos, wire_type)


def _parse_ltpc(data: bytes, out: dict) -> None:
    """Parse LTPC message: ltp (field 1, double), ltt (field 2, int64)."""
    pos = 0
    while pos < len(data):
        tag, pos = _decode_varint(data, pos)
        field_number = tag >> 3
        wire_type = tag & 0x07

        if field_number == 1 and wire_type == 1:
            # ltp (double, fixed64)
            val, pos = _decode_fixed64(data, pos)
            out["last_traded_price"] = val
        elif field_number == 2 and wire_type == 0:
            # ltt (int64, varint) -- last trade time
            val, pos = _decode_varint(data, pos)
            if val > 0:
                out["exchange_timestamp"] = val
        elif field_number == 3 and wire_type == 1:
            # cp (double, fixed64) -- close price (skip, not needed)
            _, pos = _decode_fixed64(data, pos)
        else:
            pos = _skip_field(data, pos, wire_type)


def _skip_field(data: bytes, pos: int, wire_type: int) -> int:
    """Skip an unknown protobuf field based on wire type."""
    if wire_type == 0:
        # Varint
        while pos < len(data) and data[pos] & 0x80:
            pos += 1
        pos += 1
    elif wire_type == 1:
        pos += 8  # fixed64
    elif wire_type == 2:
        length, pos = _decode_varint(data, pos)
        pos += length
    elif wire_type == 5:
        pos += 4  # fixed32
    return pos
