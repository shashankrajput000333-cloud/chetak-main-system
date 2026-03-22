"""Shoonya (Finvasia) broker execution adapter.

Uses Shoonya/NorenOMS REST API for order placement, cancellation, and status.
Docs: https://www.shoonya.com/api-documentation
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

_SHOONYA_BASE = "https://api.shoonya.com/NorenWClientTP"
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
                    "Shoonya %s %s returned %d, retrying in %.1fs (%d/%d)",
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
                    "Shoonya %s %s transient error: %s, retrying in %.1fs (%d/%d)",
                    method, url, type(exc).__name__, delay, attempt, _MAX_RETRIES,
                )
                await asyncio.sleep(delay)
    raise last_exc or httpx.HTTPError("All retries exhausted")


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
            "prd": _map_product(req.product_type.value if hasattr(req, "product_type") else "MIS"),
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
            resp = await _request_with_retry(self._client, "POST", "/SingleOrderHistory", data=self._jdata(payload))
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
            resp = await _request_with_retry(self._client, "POST", "/PositionBook", data=self._jdata({}))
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
            resp = await _request_with_retry(self._client, "POST", "/TradeBook", data=self._jdata({}))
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
                        timestamp=now_ms(),
                        broker_fill_id=str(t.get("flid", "")),
                    ))
            return fills
        except httpx.HTTPError:
            logger.exception("Shoonya get_fills error")
            return []

    async def modify_order(self, broker_order_id: str, changes: dict) -> BrokerOrderAck:
        assert self._client is not None
        payload: dict = {"norenordno": broker_order_id, "exch": "NSE"}
        if "quantity" in changes:
            payload["qty"] = str(changes["quantity"])
        if "price" in changes:
            payload["prc"] = str(changes["price"])
        if "trigger_price" in changes:
            payload["trgprc"] = str(changes["trigger_price"])
        if "order_type" in changes:
            payload["prctyp"] = _map_order_type(changes["order_type"])
        try:
            resp = await self._client.post("/ModifyOrder", data=self._jdata(payload))
            data = resp.json()
            if data.get("stat") == "Ok":
                return BrokerOrderAck(broker_order_id=broker_order_id, status="accepted", raw=data)
            return BrokerOrderAck(
                broker_order_id=broker_order_id, status="rejected",
                message=data.get("emsg", "Unknown error"), raw=data,
            )
        except httpx.HTTPError as exc:
            logger.exception("Shoonya modify_order error")
            return BrokerOrderAck(broker_order_id=broker_order_id, status="rejected", message=str(exc))

    async def get_holdings(self) -> list[BrokerPosition]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "POST", "/Holdings", data=self._jdata({"prd": "C"}))
            data = resp.json()
            if not isinstance(data, list):
                return []
            holdings = []
            for h in data:
                holdings.append(BrokerPosition(
                    symbol=h.get("exch_tsym", ""),
                    quantity=int(h.get("holdqty", 0)),
                    avg_price=float(h.get("upldprc", 0)),
                    pnl=float(h.get("rpnl", 0)),
                    broker_data=h,
                ))
            return holdings
        except httpx.HTTPError:
            logger.exception("Shoonya get_holdings error")
            return []

    async def get_funds(self) -> BrokerFunds:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "POST", "/Limits", data=self._jdata({}))
            data = resp.json()
            cash = float(data.get("cash", 0))
            used = float(data.get("marginused", 0))
            total = float(data.get("marginlimit", cash + used))
            return BrokerFunds(
                available_cash=cash, used_margin=used,
                total_balance=total, broker_data=data,
            )
        except httpx.HTTPError as exc:
            logger.exception("Shoonya get_funds error")
            raise RuntimeError("Failed to fetch Shoonya funds") from exc

    async def get_order_book(self) -> list[dict]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "POST", "/OrderBook", data=self._jdata({}))
            data = resp.json()
            if isinstance(data, list):
                return data
            return []
        except httpx.HTTPError:
            logger.exception("Shoonya get_order_book error")
            return []

    async def position_convert(self, symbol: str, qty: int, from_product: str, to_product: str) -> bool:
        assert self._client is not None
        payload = {
            "exch": "NSE",
            "tsym": symbol,
            "qty": str(abs(qty)),
            "prd": _map_product(from_product),
            "prevprd": _map_product(from_product),
            "newprd": _map_product(to_product),
            "trantype": "B" if qty > 0 else "S",
            "postype": "Day",
        }
        try:
            resp = await self._client.post("/ProductConversion", data=self._jdata(payload))
            data = resp.json()
            return data.get("stat") == "Ok"
        except httpx.HTTPError:
            logger.exception("Shoonya position_convert error")
            return False

    async def shutdown(self) -> None:
        if self._client:
            await self._client.aclose()
