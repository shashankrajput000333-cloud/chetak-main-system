"""Shoonya (Finvasia) broker execution adapter.

Uses Shoonya/NorenOMS REST API for order placement, cancellation, and status.
Docs: https://www.shoonya.com/api-documentation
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

_SHOONYA_BASE = "https://api.shoonya.com/NorenWClientTP"


def _map_side(side: str) -> str:
    return "B" if side.upper() == "BUY" else "S"


def _map_order_type(order_type: str) -> str:
    mapping = {"MARKET": "MKT", "LIMIT": "LMT", "SL": "SL-LMT", "SL_M": "SL-MKT"}
    return mapping.get(order_type.upper(), "MKT")


def _map_product(product_type: str) -> str:
    mapping = {"MIS": "I", "CNC": "C", "NRML": "M"}
    return mapping.get(product_type.upper(), "I")


def _map_status(shoonya_status: str) -> str:
    mapping = {
        "OPEN": "open",
        "COMPLETE": "filled",
        "CANCELED": "cancelled",
        "CANCELLED": "cancelled",
        "REJECTED": "rejected",
        "TRIGGER_PENDING": "open",
        "PENDING": "open",
    }
    return mapping.get(shoonya_status.upper(), "open")


@register_execution_adapter("shoonya")
class ShoonyaExecution(BrokerExecutionBase):
    """Shoonya/Finvasia NorenOMS order execution adapter."""

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None
        self._susertoken: str = ""

    async def initialize(self, credentials: dict[str, str]) -> None:
        self._susertoken = credentials.get("susertoken", "")
        uid = credentials.get("uid", "")
        self._uid = uid
        self._client = httpx.AsyncClient(
            base_url=_SHOONYA_BASE,
            timeout=15.0,
        )
        logger.info("Shoonya adapter initialized (uid=%s)", uid[:6] if uid else "?")

    def _jdata(self, payload: dict) -> dict:
        """Wrap payload with auth token in Shoonya format."""
        payload["uid"] = self._uid
        payload["actid"] = self._uid
        return {"jData": str(payload).replace("'", '"'), "jKey": self._susertoken}

    async def place_order(self, order: ManagedOrder) -> BrokerOrderAck:
        assert self._client is not None
        req = order.request
        side_val = req.side.value if hasattr(req.side, "value") else str(req.side)
        otype_val = req.order_type.value if hasattr(req.order_type, "value") else str(req.order_type)
        symbol = order.broker_symbol or (req.symbol.split(":")[-1] if ":" in req.symbol else req.symbol)
        payload = {
            "exch": "NSE",
            "tsym": symbol,
            "qty": str(req.quantity),
            "prc": str(req.price) if otype_val.upper() == "LIMIT" else "0",
            "trgprc": str(req.stop_loss or 0),
            "prd": _map_product("MIS"),
            "trantype": _map_side(side_val),
            "prctyp": _map_order_type(otype_val),
            "ret": "DAY",
        }
        try:
            resp = await self._client.post("/PlaceOrder", data=self._jdata(payload))
            data = resp.json()
            if data.get("stat") == "Ok":
                broker_id = data.get("norenordno", "")
                return BrokerOrderAck(broker_order_id=str(broker_id), status="accepted", raw=data)
            return BrokerOrderAck(
                broker_order_id="", status="rejected", message=data.get("emsg", "Unknown error"), raw=data
            )
        except httpx.HTTPError as exc:
            logger.exception("Shoonya place_order HTTP error")
            return BrokerOrderAck(broker_order_id="", status="rejected", message=str(exc))

    async def cancel_order(self, broker_order_id: str) -> bool:
        assert self._client is not None
        try:
            payload = {"norenordno": broker_order_id}
            resp = await self._client.post("/CancelOrder", data=self._jdata(payload))
            data = resp.json()
            return data.get("stat") == "Ok"
        except httpx.HTTPError:
            logger.exception("Shoonya cancel_order error")
            return False

    async def get_order_status(self, broker_order_id: str) -> str:
        assert self._client is not None
        try:
            payload = {"norenordno": broker_order_id}
            resp = await self._client.post("/SingleOrderHistory", data=self._jdata(payload))
            data = resp.json()
            if isinstance(data, list) and data:
                return _map_status(data[-1].get("status", "OPEN"))
            return "open"
        except httpx.HTTPError:
            logger.exception("Shoonya get_order_status error")
            return "open"

    async def get_positions(self) -> list[BrokerPosition]:
        assert self._client is not None
        try:
            resp = await self._client.post("/PositionBook", data=self._jdata({}))
            data = resp.json()
            if not isinstance(data, list):
                return []
            positions = []
            for p in data:
                positions.append(BrokerPosition(
                    symbol=p.get("tsym", ""),
                    quantity=int(p.get("netqty", 0)),
                    avg_price=float(p.get("netavgprc", 0)),
                    pnl=float(p.get("rpnl", 0)) + float(p.get("urmtom", 0)),
                    broker_data=p,
                ))
            return positions
        except httpx.HTTPError:
            logger.exception("Shoonya get_positions error")
            return []

    async def get_fills(self, broker_order_id: str) -> list[FillRecord]:
        assert self._client is not None
        try:
            resp = await self._client.post("/TradeBook", data=self._jdata({}))
            data = resp.json()
            if not isinstance(data, list):
                return []
            fills = []
            for t in data:
                if str(t.get("norenordno")) == broker_order_id:
                    fills.append(FillRecord(
                        order_id=broker_order_id,
                        fill_price=float(t.get("flprc", 0)),
                        fill_qty=int(t.get("flqty", 0)),
                        timestamp=int(time.time() * 1000),
                        broker_fill_id=str(t.get("flid", "")),
                    ))
            return fills
        except httpx.HTTPError:
            logger.exception("Shoonya get_fills error")
            return []

    async def shutdown(self) -> None:
        if self._client:
            await self._client.aclose()
