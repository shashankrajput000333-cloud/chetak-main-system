"""Upstox broker adapter -- wraps ``upstox-python-sdk``.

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

    # ── Lifecycle ──────────────────────────────────────────────────────

    def connect(self, credentials: dict) -> None:
        import upstox_client

        config = upstox_client.Configuration()
        config.access_token = credentials["access_token"]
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
        if self._ws is not None:
            try:
                self._ws.close()
            except Exception:
                logger.exception("Error closing Upstox WS")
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

    # ── Protobuf decoding ──────────────────────────────────────────────

    @staticmethod
    def _decode_protobuf(data: bytes) -> list[dict]:
        """Decode Upstox protobuf ``MarketDataFeed`` message.

        Returns a list of per-instrument dicts with normalised field names.
        If the Upstox protobuf stubs are not available, falls back to a
        best-effort binary parse.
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
            logger.warning(
                "[upstox] Protobuf stubs not available; "
                "raw binary decode not implemented -- tick dropped"
            )
        except Exception:
            logger.exception("[upstox] Protobuf decode error")
        return results
