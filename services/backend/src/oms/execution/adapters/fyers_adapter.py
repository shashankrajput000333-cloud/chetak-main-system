"""Fyers broker execution adapter.

Uses Fyers API v3 for order placement, cancellation, and status polling.
Docs: https://myapi.fyers.in/docs/
"""
from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from ..base import (
    BrokerExecutionBase,
    BrokerOrderAck,
    BrokerPosition,
    register_execution_adapter,
)
from ...models import FillRecord, ManagedOrder

logger = logging.getLogger(__name__)

_FYERS_BASE = "https://api-t1.fyers.in/api/v3"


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
            "productType": _map_product("MIS"),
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
            resp = await self._client.get("/orders", params={"id": broker_order_id})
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
            resp = await self._client.get("/positions")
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
            resp = await self._client.get("/tradebook")
            data = resp.json()
            fills = []
            for t in data.get("tradeBook", []):
                if str(t.get("orderNumber")) == broker_order_id:
                    fills.append(FillRecord(
                        order_id=broker_order_id,
                        fill_price=float(t.get("tradePrice", 0)),
                        fill_qty=int(t.get("tradedQty", 0)),
                        timestamp=int(time.time() * 1000),
                        broker_fill_id=str(t.get("tradeNumber", "")),
                    ))
            return fills
        except httpx.HTTPError:
            logger.exception("Fyers get_fills error")
            return []

    async def shutdown(self) -> None:
        if self._client:
            await self._client.aclose()
