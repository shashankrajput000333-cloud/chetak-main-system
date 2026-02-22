"""Zerodha (Kite Connect) broker execution adapter.

Uses Kite Connect API v3 for order placement, cancellation, and status polling.
Docs: https://kite.trade/docs/connect/v3/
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

_KITE_BASE = "https://api.kite.trade"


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
            "product": _map_product("MIS"),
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
            resp = await self._client.get(f"/orders/{broker_order_id}")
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
            resp = await self._client.get("/portfolio/positions")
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
            resp = await self._client.get("/trades")
            data = resp.json()
            fills = []
            for t in data.get("data", []):
                if str(t.get("order_id")) == broker_order_id:
                    fills.append(FillRecord(
                        order_id=broker_order_id,
                        fill_price=float(t.get("average_price", 0)),
                        fill_qty=int(t.get("quantity", 0)),
                        timestamp=int(time.time() * 1000),
                        broker_fill_id=str(t.get("trade_id", "")),
                    ))
            return fills
        except httpx.HTTPError:
            logger.exception("Zerodha get_fills error")
            return []

    async def shutdown(self) -> None:
        if self._client:
            await self._client.aclose()
