"""Upstox broker execution adapter.

Uses Upstox API v2 for order placement, cancellation, and status polling.
Docs: https://upstox.com/developer/api-documentation/
"""
from __future__ import annotations

import logging
import time

import httpx

from ..base import (
    BrokerExecutionBase,
    BrokerOrderAck,
    BrokerPosition,
    register_execution_adapter,
)
from ...models import FillRecord, ManagedOrder

logger = logging.getLogger(__name__)

_UPSTOX_BASE = "https://api.upstox.com/v2"


def _map_side(side: str) -> str:
    return "BUY" if side.upper() == "BUY" else "SELL"


def _map_order_type(order_type: str) -> str:
    mapping = {"MARKET": "MARKET", "LIMIT": "LIMIT", "SL": "SL", "SL_M": "SL-M"}
    return mapping.get(order_type.upper(), "MARKET")


def _map_status(upstox_status: str) -> str:
    mapping = {
        "open": "open",
        "complete": "filled",
        "cancelled": "cancelled",
        "rejected": "rejected",
        "after market order req received": "open",
        "not cancelled": "open",
        "trigger pending": "open",
    }
    return mapping.get(upstox_status.lower(), "open")


@register_execution_adapter("upstox")
class UpstoxExecution(BrokerExecutionBase):
    """Upstox API v2 order execution adapter."""

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None

    async def initialize(self, credentials: dict[str, str]) -> None:
        access_token = credentials.get("access_token", "")
        self._client = httpx.AsyncClient(
            base_url=_UPSTOX_BASE,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            timeout=15.0,
        )
        logger.info("Upstox adapter initialized")

    async def place_order(self, order: ManagedOrder) -> BrokerOrderAck:
        assert self._client is not None
        req = order.request
        side_val = req.side.value if hasattr(req.side, "value") else str(req.side)
        otype_val = req.order_type.value if hasattr(req.order_type, "value") else str(req.order_type)
        # Upstox uses instrument_token format like NSE_EQ|INE009A01021
        symbol = order.broker_symbol or (req.symbol.split(":")[-1] if ":" in req.symbol else req.symbol)
        payload = {
            "quantity": req.quantity,
            "product": "I",  # I=Intraday, D=Delivery
            "validity": "DAY",
            "price": req.price if otype_val.upper() == "LIMIT" else 0,
            "trigger_price": req.stop_loss or 0,
            "instrument_token": f"NSE_EQ|{symbol}",
            "order_type": _map_order_type(otype_val),
            "transaction_type": _map_side(side_val),
            "is_amo": False,
        }
        try:
            resp = await self._client.post("/order/place", json=payload)
            data = resp.json()
            if data.get("status") == "success":
                broker_id = data.get("data", {}).get("order_id", "")
                return BrokerOrderAck(broker_order_id=str(broker_id), status="accepted", raw=data)
            return BrokerOrderAck(
                broker_order_id="",
                status="rejected",
                message=str(data.get("errors", [{}])[0].get("message", "Unknown")),
                raw=data,
            )
        except httpx.HTTPError as exc:
            logger.exception("Upstox place_order HTTP error")
            return BrokerOrderAck(broker_order_id="", status="rejected", message=str(exc))

    async def cancel_order(self, broker_order_id: str) -> bool:
        assert self._client is not None
        try:
            resp = await self._client.delete(f"/order/cancel", params={"order_id": broker_order_id})
            data = resp.json()
            return data.get("status") == "success"
        except httpx.HTTPError:
            logger.exception("Upstox cancel_order error")
            return False

    async def get_order_status(self, broker_order_id: str) -> str:
        assert self._client is not None
        try:
            resp = await self._client.get(f"/order/details", params={"order_id": broker_order_id})
            data = resp.json()
            order_info = data.get("data", {})
            return _map_status(order_info.get("status", "open"))
        except httpx.HTTPError:
            logger.exception("Upstox get_order_status error")
            return "open"

    async def get_positions(self) -> list[BrokerPosition]:
        assert self._client is not None
        try:
            resp = await self._client.get("/portfolio/short-term-positions")
            data = resp.json()
            positions = []
            for p in data.get("data", []):
                positions.append(BrokerPosition(
                    symbol=p.get("instrument_token", ""),
                    quantity=int(p.get("quantity", 0)),
                    avg_price=float(p.get("average_price", 0)),
                    pnl=float(p.get("pnl", 0)),
                    broker_data=p,
                ))
            return positions
        except httpx.HTTPError:
            logger.exception("Upstox get_positions error")
            return []

    async def get_fills(self, broker_order_id: str) -> list[FillRecord]:
        assert self._client is not None
        try:
            resp = await self._client.get("/order/trades/get-trades-for-order", params={"order_id": broker_order_id})
            data = resp.json()
            fills = []
            for t in data.get("data", []):
                fills.append(FillRecord(
                    order_id=broker_order_id,
                    fill_price=float(t.get("average_price", 0)),
                    fill_qty=int(t.get("quantity", 0)),
                    timestamp=int(time.time() * 1000),
                    broker_fill_id=str(t.get("trade_id", "")),
                ))
            return fills
        except httpx.HTTPError:
            logger.exception("Upstox get_fills error")
            return []

    async def shutdown(self) -> None:
        if self._client:
            await self._client.aclose()
