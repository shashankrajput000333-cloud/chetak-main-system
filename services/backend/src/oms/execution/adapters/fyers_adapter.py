"""Fyers broker execution adapter.

Uses Fyers API v3 for order placement, cancellation, and status polling.
Docs: https://myapi.fyers.in/docs/
"""
from __future__ import annotations

import asyncio
import logging

import httpx

from chetak_config_common.clock import now_ms

from ...models import FillRecord, ManagedOrder
from ..base import (
    BrokerExecutionBase,
    BrokerFunds,
    BrokerOrderAck,
    BrokerPosition,
    register_execution_adapter,
)

logger = logging.getLogger(__name__)

_FYERS_BASE = "https://api-t1.fyers.in/api/v3"
_MAX_RETRIES = 3
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


async def _request_with_retry(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    **kwargs,
) -> httpx.Response:
    """Execute HTTP request with exponential backoff on transient errors."""
    last_exc: Exception | None = None
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            resp = await client.request(method, url, **kwargs)
            if resp.status_code not in _RETRYABLE_STATUS:
                return resp
            if attempt < _MAX_RETRIES:
                delay = min(0.5 * (2 ** (attempt - 1)), 4.0)
                logger.warning(
                    "Fyers %s %s returned %d, retrying in %.1fs (%d/%d)",
                    method, url, resp.status_code, delay, attempt, _MAX_RETRIES,
                )
                await asyncio.sleep(delay)
            else:
                return resp
        except (httpx.ConnectError, httpx.ReadTimeout, httpx.WriteTimeout) as exc:
            last_exc = exc
            if attempt < _MAX_RETRIES:
                delay = min(0.5 * (2 ** (attempt - 1)), 4.0)
                logger.warning(
                    "Fyers %s %s transient error: %s, retrying in %.1fs (%d/%d)",
                    method, url, type(exc).__name__, delay, attempt, _MAX_RETRIES,
                )
                await asyncio.sleep(delay)
    raise last_exc or httpx.HTTPError("All retries exhausted")


def _map_side(side: str) -> int:
    """Map BUY/SELL to Fyers numeric side (1=Buy, -1=Sell)."""
    return 1 if side.upper() == "BUY" else -1


def _map_order_type(order_type: str) -> int:
    """Map order type string to Fyers numeric (1=Limit, 2=Market, 3=SL, 4=SL-M)."""
    mapping = {"LIMIT": 1, "MARKET": 2, "SL": 3, "SL_M": 4}
    return mapping.get(order_type.upper(), 2)


def _map_product(product_type: str) -> str:
    """Map product type to Fyers product string."""
    mapping = {"MIS": "INTRADAY", "CNC": "CNC", "NRML": "MARGIN"}
    return mapping.get(product_type.upper(), "INTRADAY")


def _map_status(fyers_status: int) -> str:
    """Map Fyers numeric status to internal status string.

    Fyers: 1=Cancelled, 2=Traded/Filled, 3=Unknown, 4=Transit, 5=Rejected, 6=Pending
    """
    mapping = {1: "cancelled", 2: "filled", 4: "open", 5: "rejected", 6: "open"}
    return mapping.get(fyers_status, "open")


@register_execution_adapter("fyers")
class FyersExecution(BrokerExecutionBase):
    """Fyers API v3 order execution adapter."""

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None
        self._app_id: str = ""
        self._access_token: str = ""

    async def initialize(self, credentials: dict[str, str]) -> None:
        self._app_id = credentials.get("app_id", "")
        self._access_token = credentials.get("access_token", "")
        self._client = httpx.AsyncClient(
            base_url=_FYERS_BASE,
            headers={"Authorization": f"{self._app_id}:{self._access_token}"},
            timeout=15.0,
        )
        logger.info("Fyers adapter initialized (app_id=%s...)", self._app_id[:8])

    async def place_order(self, order: ManagedOrder) -> BrokerOrderAck:
        assert self._client is not None
        req = order.request
        payload = {
            "symbol": order.broker_symbol or req.symbol,
            "qty": req.quantity,
            "type": _map_order_type(req.order_type.value if hasattr(req.order_type, "value") else str(req.order_type)),
            "side": _map_side(req.side.value if hasattr(req.side, "value") else str(req.side)),
            "productType": _map_product(req.product_type.value if hasattr(req, "product_type") else "MIS"),
            "limitPrice": req.price if req.order_type.value == "LIMIT" else 0,
            "stopPrice": req.stop_loss or 0,
            "validity": "DAY",
            "offlineOrder": False,
        }
        try:
            resp = await self._client.post("/orders", json=payload)
            data = resp.json()
            if data.get("s") == "ok":
                broker_id = data.get("id", "")
                return BrokerOrderAck(broker_order_id=str(broker_id), status="accepted", raw=data)
            return BrokerOrderAck(
                broker_order_id="", status="rejected", message=data.get("message", "Unknown error"), raw=data
            )
        except httpx.HTTPError as exc:
            logger.exception("Fyers place_order HTTP error")
            return BrokerOrderAck(broker_order_id="", status="rejected", message=str(exc))

    async def cancel_order(self, broker_order_id: str) -> bool:
        assert self._client is not None
        try:
            resp = await self._client.delete("/orders", json={"id": broker_order_id})
            data = resp.json()
            return data.get("s") == "ok"
        except httpx.HTTPError:
            logger.exception("Fyers cancel_order error")
            return False

    async def get_order_status(self, broker_order_id: str) -> str:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/orders", params={"id": broker_order_id})
            data = resp.json()
            order_data = data.get("orderBook", [{}])
            if isinstance(order_data, list) and order_data:
                return _map_status(order_data[0].get("status", 6))
            return "open"
        except httpx.HTTPError:
            logger.exception("Fyers get_order_status error")
            return "open"

    async def get_positions(self) -> list[BrokerPosition]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/positions")
            data = resp.json()
            positions = []
            for p in data.get("netPositions", []):
                positions.append(BrokerPosition(
                    symbol=p.get("symbol", ""),
                    quantity=int(p.get("netQty", 0)),
                    avg_price=float(p.get("avgPrice", 0)),
                    pnl=float(p.get("pl", 0)),
                    broker_data=p,
                ))
            return positions
        except httpx.HTTPError:
            logger.exception("Fyers get_positions error")
            return []

    async def get_fills(self, broker_order_id: str) -> list[FillRecord]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/tradebook")
            data = resp.json()
            fills = []
            for t in data.get("tradeBook", []):
                if str(t.get("orderNumber")) == broker_order_id:
                    fills.append(FillRecord(
                        order_id=broker_order_id,
                        fill_price=float(t.get("tradePrice", 0)),
                        fill_qty=int(t.get("tradedQty", 0)),
                        timestamp=now_ms(),
                        broker_fill_id=str(t.get("tradeNumber", "")),
                    ))
            return fills
        except httpx.HTTPError:
            logger.exception("Fyers get_fills error")
            return []

    async def modify_order(self, broker_order_id: str, changes: dict) -> BrokerOrderAck:
        assert self._client is not None
        payload: dict = {"id": broker_order_id}
        if "quantity" in changes:
            payload["qty"] = changes["quantity"]
        if "price" in changes:
            payload["limitPrice"] = changes["price"]
        if "trigger_price" in changes:
            payload["stopPrice"] = changes["trigger_price"]
        if "order_type" in changes:
            payload["type"] = _map_order_type(changes["order_type"])
        try:
            resp = await self._client.put("/orders", json=payload)
            data = resp.json()
            if data.get("s") == "ok":
                return BrokerOrderAck(broker_order_id=broker_order_id, status="accepted", raw=data)
            return BrokerOrderAck(
                broker_order_id=broker_order_id, status="rejected",
                message=data.get("message", "Unknown error"), raw=data,
            )
        except httpx.HTTPError as exc:
            logger.exception("Fyers modify_order error")
            return BrokerOrderAck(broker_order_id=broker_order_id, status="rejected", message=str(exc))

    async def get_holdings(self) -> list[BrokerPosition]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/holdings")
            data = resp.json()
            holdings = []
            for h in data.get("holdings", []):
                holdings.append(BrokerPosition(
                    symbol=h.get("symbol", ""),
                    quantity=int(h.get("quantity", 0)),
                    avg_price=float(h.get("costPrice", 0)),
                    pnl=float(h.get("pl", 0)),
                    broker_data=h,
                ))
            return holdings
        except httpx.HTTPError:
            logger.exception("Fyers get_holdings error")
            return []

    async def get_funds(self) -> BrokerFunds:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/funds")
            data = resp.json()
            limits = data.get("fund_limit", [])
            available = 0.0
            used = 0.0
            total = 0.0
            for entry in limits:
                title = entry.get("title", "")
                if title == "Total Balance":
                    total = float(entry.get("equityAmount", 0))
                elif title == "Available Balance":
                    available = float(entry.get("equityAmount", 0))
                elif title == "Used Margin":
                    used = float(entry.get("equityAmount", 0))
            return BrokerFunds(
                available_cash=available, used_margin=used,
                total_balance=total, broker_data=data,
            )
        except httpx.HTTPError as exc:
            logger.exception("Fyers get_funds error")
            raise RuntimeError("Failed to fetch Fyers funds") from exc

    async def get_order_book(self) -> list[dict]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/orders")
            data = resp.json()
            return data.get("orderBook", [])
        except httpx.HTTPError:
            logger.exception("Fyers get_order_book error")
            return []

    async def position_convert(self, symbol: str, qty: int, from_product: str, to_product: str) -> bool:
        assert self._client is not None
        payload = {
            "symbol": symbol,
            "positionSide": 1 if qty > 0 else -1,
            "convertQty": abs(qty),
            "convertFrom": _map_product(from_product),
            "convertTo": _map_product(to_product),
        }
        try:
            resp = await self._client.put("/positions", json=payload)
            data = resp.json()
            return data.get("s") == "ok"
        except httpx.HTTPError:
            logger.exception("Fyers position_convert error")
            return False

    async def get_option_chain(self, symbol: str, expiry: str) -> list[dict]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(
                self._client, "GET", "/data/options",
                params={"symbol": symbol, "strikecount": 10, "timestamp": expiry},
            )
            data = resp.json()
            return data.get("data", {}).get("optionsChain", [])
        except httpx.HTTPError:
            logger.exception("Fyers get_option_chain error")
            return []

    async def shutdown(self) -> None:
        if self._client:
            await self._client.aclose()
