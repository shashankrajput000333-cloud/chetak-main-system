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


def _strip_segment_suffix(symbol: str) -> str:
    """Strip Fyers/Zerodha segment suffixes to produce canonical symbols.

    ``NSE:RELIANCE-EQ`` → ``NSE:RELIANCE``, ``NSE:NIFTY50-INDEX`` → ``NSE:NIFTY50``.
    """
    if symbol.endswith("-EQ"):
        return symbol[:-3]
    if symbol.endswith("-INDEX"):
        return symbol[:-6]
    return symbol


class ZerodhaAdapter(BrokerAdapterBase):
    """Wraps ``kiteconnect.KiteTicker``."""

    broker_name = "zerodha"

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        super().__init__(loop)
        self._kws = None
        self._kite = None  # KiteConnect REST client (for instrument fetch etc.)
        self._instrument_cache: dict[str, int] = {}  # symbol -> token
        self._token_to_symbol: dict[int, str] = {}    # token -> symbol

    # ── Lifecycle ──────────────────────────────────────────────────────

    def connect(self, credentials: dict) -> None:
        from kiteconnect import KiteConnect, KiteTicker

        api_key = credentials["api_key"]
        access_token = credentials["access_token"]

        if not access_token:
            raise ConnectionError(
                "[zerodha] No access_token provided. Generate via backend OAuth: "
                "GET /api/v1/brokers/zerodha/auth-url -> browser login -> "
                "POST /api/v1/brokers/zerodha/exchange-token"
            )

        # Initialise REST client for instrument fetch and other API calls
        self._kite = KiteConnect(api_key=api_key)
        self._kite.set_access_token(access_token)

        # Fetch instrument tokens from KiteConnect REST API
        self._fetch_instruments()

        # Start WebSocket
        self._kws = KiteTicker(api_key, access_token)
        self._kws.on_ticks = self._on_ticks
        self._kws.on_order_update = self._on_order_update
        self._kws.on_connect = self._on_ws_connect
        self._kws.on_close = self._on_close
        self._kws.on_error = self._on_error
        self._kws.on_reconnect = self._on_reconnect
        self._kws.connect(threaded=True)  # SDK runs in its own thread

    def _fetch_instruments(self) -> None:
        """Fetch instrument tokens from Kite REST API (NSE + NFO).

        Populates ``_instrument_cache`` so ``_resolve_tokens()`` can
        convert canonical symbols to numeric tokens.

        NSE gives ~2000 equity instruments.
        NFO gives ~50,000+ futures & options (needed for F&O strategies).
        """
        if self._kite is None:
            return

        mapping: dict[str, int] = {}
        exchanges = ["NSE", "NFO"]

        for exchange in exchanges:
            try:
                instruments = self._kite.instruments(exchange)
                count = 0
                for inst in instruments:
                    tsym = inst.get("tradingsymbol", "")
                    token = inst.get("instrument_token", 0)
                    if not (token and tsym):
                        continue

                    # Build canonical symbol: "NSE:RELIANCE-EQ", "NFO:NIFTY24FEB18000CE"
                    segment = inst.get("segment", exchange)
                    canonical = f"{segment}:{tsym}-EQ" if exchange == "NSE" else f"{segment}:{tsym}"

                    mapping[canonical] = token
                    count += 1

                logger.info(
                    "[zerodha] Loaded %d instrument tokens from %s",
                    count, exchange,
                )
            except Exception:
                logger.exception(
                    "[zerodha] Failed to fetch %s instruments", exchange
                )

        if mapping:
            self.set_instrument_map(mapping)
            logger.info(
                "[zerodha] Total instrument cache: %d symbols", len(mapping)
            )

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

    def unsubscribe(self, symbols: list[str]) -> None:
        if self._kws is None:
            return
        tokens = self._resolve_tokens(symbols)
        if tokens:
            self._kws.unsubscribe(tokens)
        self._subscribed_symbols -= set(symbols)
        logger.info("[zerodha] Unsubscribed from %d instruments", len(symbols))

    # ── REST API methods ───────────────────────────────────────────────

    def get_quote(self, symbols: list[str]) -> dict[str, dict]:
        """Get point-in-time quote snapshots via Kite REST API."""
        if self._kite is None:
            raise NotImplementedError("Kite REST client not initialised")
        try:
            # Resolve canonical symbols to instrument tokens
            tokens = self._resolve_tokens(symbols)
            if not tokens:
                return {}
            raw = self._kite.quote(tokens)
            result: dict[str, dict] = {}
            for key, q in raw.items():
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
            logger.exception("[zerodha] get_quote error")
            return {}

    def get_historical(
        self, symbol: str, interval: str, from_date: str, to_date: str,
    ) -> list[dict]:
        """Fetch historical OHLCV candles via Kite REST API."""
        if self._kite is None:
            raise NotImplementedError("Kite REST client not initialised")
        # Map interval to Kite format
        interval_map = {"1m": "minute", "5m": "5minute", "15m": "15minute", "1h": "60minute", "1d": "day"}
        kite_interval = interval_map.get(interval, "day")
        # Resolve symbol to token
        token = self._instrument_cache.get(symbol)
        if token is None:
            logger.warning("[zerodha] No instrument token for %s", symbol)
            return []
        try:
            data = self._kite.historical_data(
                instrument_token=token,
                from_date=from_date,
                to_date=to_date,
                interval=kite_interval,
            )
            return [
                {
                    "date": str(c.get("date", "")),
                    "open": float(c.get("open", 0)),
                    "high": float(c.get("high", 0)),
                    "low": float(c.get("low", 0)),
                    "close": float(c.get("close", 0)),
                    "volume": int(c.get("volume", 0)),
                }
                for c in data
            ]
        except Exception:
            logger.exception("[zerodha] get_historical error")
            return []

    # ── Normalisation ──────────────────────────────────────────────────

    def normalize(self, raw: dict) -> NormalizedTick:
        # Zerodha KiteTicker field names (from SDK docs):
        #   MODE_FULL: instrument_token, last_price, volume, last_trade_time,
        #     average_price, buy_quantity, sell_quantity, ohlc{open,high,low,close},
        #     depth{buy[]{price,quantity,orders}, sell[]{price,quantity,orders}},
        #     oi, change, tradable
        #   MODE_QUOTE: Same as FULL but without depth
        #   MODE_LTP: instrument_token, last_price only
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
        buy_depth = depth.get("buy", [])
        sell_depth = depth.get("sell", [])

        return NormalizedTick(
            symbol=_strip_segment_suffix(symbol),
            timestamp=ts,
            price=raw.get("last_price", 0.0),
            volume=int(raw.get("volume", 0)),
            bid=buy_depth[0].get("price", 0.0) if buy_depth else 0.0,
            ask=sell_depth[0].get("price", 0.0) if sell_depth else 0.0,
            broker="zerodha",
            sequence=0,  # KiteTicker has no per-tick sequence number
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
            if self._redis and self._loop and self._loop.is_running():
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
            elif self._redis:
                logger.warning("[zerodha] Event loop closed — dropping order update event")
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
