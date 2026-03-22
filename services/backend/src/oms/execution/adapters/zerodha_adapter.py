"""Zerodha (Kite Connect) broker execution adapter.

Uses Kite Connect API v3 for order placement, cancellation, and status polling.
Docs: https://kite.trade/docs/connect/v3/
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

_KITE_BASE = "https://api.kite.trade"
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
                    "Zerodha %s %s returned %d, retrying in %.1fs (%d/%d)",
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
                    "Zerodha %s %s transient error: %s, retrying in %.1fs (%d/%d)",
                    method, url, type(exc).__name__, delay, attempt, _MAX_RETRIES,
                )
                await asyncio.sleep(delay)
    raise last_exc or httpx.HTTPError("All retries exhausted")


def _map_side(side: str) -> str:
    return "BUY" if side.upper() == "BUY" else "SELL"


def _map_order_type(order_type: str) -> str:
    mapping = {"MARKET": "MARKET", "LIMIT": "LIMIT", "SL": "SL", "SL_M": "SL-M"}
    return mapping.get(order_type.upper(), "MARKET")


def _map_product(product_type: str) -> str:
    mapping = {"MIS": "MIS", "CNC": "CNC", "NRML": "NRML"}
    return mapping.get(product_type.upper(), "MIS")


def _map_status(kite_status: str) -> str:
    mapping = {
        "OPEN": "open",
        "COMPLETE": "filled",
        "CANCELLED": "cancelled",
        "REJECTED": "rejected",
        "TRIGGER PENDING": "open",
    }
    return mapping.get(kite_status.upper(), "open")


@register_execution_adapter("zerodha")
class ZerodhaExecution(BrokerExecutionBase):
    """Kite Connect API v3 order execution adapter."""

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None
        self._api_key: str = ""

    async def initialize(self, credentials: dict[str, str]) -> None:
        self._api_key = credentials.get("api_key", "")
        access_token = credentials.get("access_token", "")
        self._client = httpx.AsyncClient(
            base_url=_KITE_BASE,
            headers={
                "X-Kite-Version": "3",
                "Authorization": f"token {self._api_key}:{access_token}",
            },
            timeout=15.0,
        )
        logger.info("Zerodha adapter initialized")

    async def place_order(self, order: ManagedOrder) -> BrokerOrderAck:
        assert self._client is not None
        req = order.request
        side_val = req.side.value if hasattr(req.side, "value") else str(req.side)
        otype_val = req.order_type.value if hasattr(req.order_type, "value") else str(req.order_type)
        payload = {
            "tradingsymbol": order.broker_symbol or (req.symbol.split(":")[-1] if ":" in req.symbol else req.symbol),
            "exchange": "NSE",
            "transaction_type": _map_side(side_val),
            "order_type": _map_order_type(otype_val),
            "quantity": req.quantity,
            "product": _map_product(req.product_type.value if hasattr(req, "product_type") else "MIS"),
            "validity": "DAY",
        }
        if otype_val.upper() == "LIMIT":
            payload["price"] = req.price
        if req.stop_loss:
            payload["trigger_price"] = req.stop_loss
        try:
            resp = await self._client.post("/orders/regular", data=payload)
            data = resp.json()
            if data.get("status") == "success":
                broker_id = data.get("data", {}).get("order_id", "")
                return BrokerOrderAck(broker_order_id=str(broker_id), status="accepted", raw=data)
            return BrokerOrderAck(
                broker_order_id="", status="rejected", message=data.get("message", "Unknown error"), raw=data
            )
        except httpx.HTTPError as exc:
            logger.exception("Zerodha place_order HTTP error")
            return BrokerOrderAck(broker_order_id="", status="rejected", message=str(exc))

    async def cancel_order(self, broker_order_id: str) -> bool:
        assert self._client is not None
        try:
            resp = await self._client.delete(f"/orders/regular/{broker_order_id}")
            data = resp.json()
            return data.get("status") == "success"
        except httpx.HTTPError:
            logger.exception("Zerodha cancel_order error")
            return False

    async def get_order_status(self, broker_order_id: str) -> str:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", f"/orders/{broker_order_id}")
            data = resp.json()
            order_info = data.get("data", [])
            if isinstance(order_info, list) and order_info:
                return _map_status(order_info[-1].get("status", "OPEN"))
            return "open"
        except httpx.HTTPError:
            logger.exception("Zerodha get_order_status error")
            return "open"

    async def get_positions(self) -> list[BrokerPosition]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/portfolio/positions")
            data = resp.json()
            positions = []
            for p in data.get("data", {}).get("net", []):
                positions.append(BrokerPosition(
                    symbol=p.get("tradingsymbol", ""),
                    quantity=int(p.get("quantity", 0)),
                    avg_price=float(p.get("average_price", 0)),
                    pnl=float(p.get("pnl", 0)),
                    broker_data=p,
                ))
            return positions
        except httpx.HTTPError:
            logger.exception("Zerodha get_positions error")
            return []

    async def get_fills(self, broker_order_id: str) -> list[FillRecord]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/trades")
            data = resp.json()
            fills = []
            for t in data.get("data", []):
                if str(t.get("order_id")) == broker_order_id:
                    fills.append(FillRecord(
                        order_id=broker_order_id,
                        fill_price=float(t.get("average_price", 0)),
                        fill_qty=int(t.get("quantity", 0)),
                        timestamp=now_ms(),
                        broker_fill_id=str(t.get("trade_id", "")),
                    ))
            return fills
        except httpx.HTTPError:
            logger.exception("Zerodha get_fills error")
            return []

    async def modify_order(self, broker_order_id: str, changes: dict) -> BrokerOrderAck:
        assert self._client is not None
        payload: dict = {}
        if "quantity" in changes:
            payload["quantity"] = changes["quantity"]
        if "price" in changes:
            payload["price"] = changes["price"]
        if "trigger_price" in changes:
            payload["trigger_price"] = changes["trigger_price"]
        if "order_type" in changes:
            payload["order_type"] = _map_order_type(changes["order_type"])
        try:
            resp = await self._client.put(f"/orders/regular/{broker_order_id}", data=payload)
            data = resp.json()
            if data.get("status") == "success":
                return BrokerOrderAck(broker_order_id=broker_order_id, status="accepted", raw=data)
            return BrokerOrderAck(
                broker_order_id=broker_order_id, status="rejected",
                message=data.get("message", "Unknown error"), raw=data,
            )
        except httpx.HTTPError as exc:
            logger.exception("Zerodha modify_order error")
            return BrokerOrderAck(broker_order_id=broker_order_id, status="rejected", message=str(exc))

    async def get_holdings(self) -> list[BrokerPosition]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/portfolio/holdings")
            data = resp.json()
            holdings = []
            for h in data.get("data", []):
                holdings.append(BrokerPosition(
                    symbol=h.get("tradingsymbol", ""),
                    quantity=int(h.get("quantity", 0)),
                    avg_price=float(h.get("average_price", 0)),
                    pnl=float(h.get("pnl", 0)),
                    broker_data=h,
                ))
            return holdings
        except httpx.HTTPError:
            logger.exception("Zerodha get_holdings error")
            return []

    async def get_funds(self) -> BrokerFunds:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/user/margins")
            data = resp.json()
            equity = data.get("data", {}).get("equity", {})
            available = float(equity.get("available", {}).get("cash", 0))
            used = float(equity.get("utilised", {}).get("debits", 0))
            net = float(equity.get("net", 0))
            return BrokerFunds(
                available_cash=available, used_margin=used,
                total_balance=net, broker_data=data,
            )
        except httpx.HTTPError as exc:
            logger.exception("Zerodha get_funds error")
            raise RuntimeError("Failed to fetch Zerodha funds") from exc

    async def get_order_book(self) -> list[dict]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/orders")
            data = resp.json()
            return data.get("data", [])
        except httpx.HTTPError:
            logger.exception("Zerodha get_order_book error")
            return []

    async def position_convert(self, symbol: str, qty: int, from_product: str, to_product: str) -> bool:
        assert self._client is not None
        payload = {
            "tradingsymbol": symbol,
            "exchange": "NSE",
            "transaction_type": "BUY" if qty > 0 else "SELL",
            "quantity": abs(qty),
            "old_product": _map_product(from_product),
            "new_product": _map_product(to_product),
            "position_type": "day",
        }
        try:
            resp = await self._client.put("/portfolio/positions", data=payload)
            data = resp.json()
            return data.get("status") == "success"
        except httpx.HTTPError:
            logger.exception("Zerodha position_convert error")
            return False

    async def shutdown(self) -> None:
        if self._client:
            await self._client.aclose()
