"""Upstox broker execution adapter.

Uses Upstox API v2 for order placement, cancellation, and status polling.
Docs: https://upstox.com/developer/api-documentation/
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

_UPSTOX_BASE = "https://api.upstox.com/v2"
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
                    "Upstox %s %s returned %d, retrying in %.1fs (%d/%d)",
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
                    "Upstox %s %s transient error: %s, retrying in %.1fs (%d/%d)",
                    method, url, type(exc).__name__, delay, attempt, _MAX_RETRIES,
                )
                await asyncio.sleep(delay)
    raise last_exc or httpx.HTTPError("All retries exhausted")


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
            "product": {"MIS": "I", "CNC": "D", "NRML": "M"}.get(
                req.product_type.value if hasattr(req, "product_type") else "MIS", "I",
            ),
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
            resp = await self._client.delete("/order/cancel", params={"order_id": broker_order_id})
            data = resp.json()
            return data.get("status") == "success"
        except httpx.HTTPError:
            logger.exception("Upstox cancel_order error")
            return False

    async def get_order_status(self, broker_order_id: str) -> str:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/order/details", params={"order_id": broker_order_id})
            data = resp.json()
            order_info = data.get("data", {})
            return _map_status(order_info.get("status", "open"))
        except httpx.HTTPError:
            logger.exception("Upstox get_order_status error")
            return "open"

    async def get_positions(self) -> list[BrokerPosition]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/portfolio/short-term-positions")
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
            resp = await _request_with_retry(self._client, "GET", "/order/trades/get-trades-for-order", params={"order_id": broker_order_id})
            data = resp.json()
            fills = []
            for t in data.get("data", []):
                fills.append(FillRecord(
                    order_id=broker_order_id,
                    fill_price=float(t.get("average_price", 0)),
                    fill_qty=int(t.get("quantity", 0)),
                    timestamp=now_ms(),
                    broker_fill_id=str(t.get("trade_id", "")),
                ))
            return fills
        except httpx.HTTPError:
            logger.exception("Upstox get_fills error")
            return []

    async def modify_order(self, broker_order_id: str, changes: dict) -> BrokerOrderAck:
        assert self._client is not None
        payload: dict = {"order_id": broker_order_id, "validity": "DAY"}
        if "quantity" in changes:
            payload["quantity"] = changes["quantity"]
        if "price" in changes:
            payload["price"] = changes["price"]
        if "trigger_price" in changes:
            payload["trigger_price"] = changes["trigger_price"]
        if "order_type" in changes:
            payload["order_type"] = _map_order_type(changes["order_type"])
        try:
            resp = await self._client.put("/order/modify", json=payload)
            data = resp.json()
            if data.get("status") == "success":
                return BrokerOrderAck(broker_order_id=broker_order_id, status="accepted", raw=data)
            return BrokerOrderAck(
                broker_order_id=broker_order_id, status="rejected",
                message=str(data.get("errors", [{}])[0].get("message", "Unknown")), raw=data,
            )
        except httpx.HTTPError as exc:
            logger.exception("Upstox modify_order error")
            return BrokerOrderAck(broker_order_id=broker_order_id, status="rejected", message=str(exc))

    async def get_holdings(self) -> list[BrokerPosition]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/portfolio/long-term-holdings")
            data = resp.json()
            holdings = []
            for h in data.get("data", []):
                holdings.append(BrokerPosition(
                    symbol=h.get("instrument_token", ""),
                    quantity=int(h.get("quantity", 0)),
                    avg_price=float(h.get("average_price", 0)),
                    pnl=float(h.get("pnl", 0)),
                    broker_data=h,
                ))
            return holdings
        except httpx.HTTPError:
            logger.exception("Upstox get_holdings error")
            return []

    async def get_funds(self) -> BrokerFunds:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/user/fund-margin")
            data = resp.json()
            equity = data.get("data", {}).get("equity", {})
            available = float(equity.get("available_margin", 0))
            used = float(equity.get("used_margin", 0))
            total = available + used
            return BrokerFunds(
                available_cash=available, used_margin=used,
                total_balance=total, broker_data=data,
            )
        except httpx.HTTPError as exc:
            logger.exception("Upstox get_funds error")
            raise RuntimeError("Failed to fetch Upstox funds") from exc

    async def get_order_book(self) -> list[dict]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(self._client, "GET", "/order/retrieve-all")
            data = resp.json()
            return data.get("data", [])
        except httpx.HTTPError:
            logger.exception("Upstox get_order_book error")
            return []

    async def position_convert(self, symbol: str, qty: int, from_product: str, to_product: str) -> bool:
        assert self._client is not None
        product_map = {"MIS": "I", "CNC": "D", "NRML": "M"}
        payload = {
            "instrument_token": f"NSE_EQ|{symbol}",
            "new_product": product_map.get(to_product.upper(), "I"),
            "old_product": product_map.get(from_product.upper(), "I"),
            "transaction_type": "BUY" if qty > 0 else "SELL",
            "quantity": abs(qty),
        }
        try:
            resp = await self._client.put("/portfolio/positions-convert", json=payload)
            data = resp.json()
            return data.get("status") == "success"
        except httpx.HTTPError:
            logger.exception("Upstox position_convert error")
            return False

    async def get_option_chain(self, symbol: str, expiry: str) -> list[dict]:
        assert self._client is not None
        try:
            resp = await _request_with_retry(
                self._client, "GET", "/option/chain",
                params={"instrument_key": symbol, "expiry_date": expiry},
            )
            data = resp.json()
            return data.get("data", [])
        except httpx.HTTPError:
            logger.exception("Upstox get_option_chain error")
            return []

    async def shutdown(self) -> None:
        if self._client:
            await self._client.aclose()
