"""Trading endpoints -- manual order placement and management."""
from __future__ import annotations
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, model_validator
from ....core.auth import require_roles, verify_trading_pin
from ....core.rate_limit import rate_limiter
from ....notifications.in_app_notifier import in_app_notifier

router = APIRouter()
order_limiter = rate_limiter.dependency("trading_orders", max_requests=30, window_seconds=60)
cancel_limiter = rate_limiter.dependency("trading_cancel", max_requests=30, window_seconds=60)


class PlaceOrderRequest(BaseModel):
    symbol: str
    side: str  # "buy" or "sell"
    quantity: int
    price_paisa: int | None = None
    price: float | None = None
    order_type: str = "MARKET"

    @model_validator(mode="after")
    def validate_price_fields(self) -> "PlaceOrderRequest":
        if self.price_paisa is None and self.price is None:
            raise ValueError("Either price_paisa or price must be provided")
        return self

    def normalized_price_paisa(self) -> int:
        if self.price_paisa is not None:
            return self.price_paisa
        return int(round(float(self.price or 0.0) * 100))


class OrderResponse(BaseModel):
    order_id: str
    status: str
    message: str = ""


@router.post("/orders", response_model=OrderResponse)
async def place_order(
    request: Request,
    req: PlaceOrderRequest,
    user: dict = Depends(require_roles("admin", "trader")),
    _: None = Depends(verify_trading_pin),
    __: None = Depends(order_limiter),
):
    # TODO: Submit to OMS gateway
    order_id = str(uuid4())
    event = {
        "type": "order_update",
        "schema_version": "1.1",
        "request_id": request.headers.get("X-Request-ID", str(uuid4())),
        "ts_ms": int(time.time() * 1000),
        "order_id": order_id,
        "status": "submitted",
        "symbol": req.symbol,
        "side": req.side,
        "qty": req.quantity,
        "price_paisa": req.normalized_price_paisa(),
        "user": user.get("sub"),
    }
    await in_app_notifier.broadcast_channel("orders", event)
    return OrderResponse(order_id=order_id, status="submitted", message="Order queued")


@router.get("/orders")
async def list_orders(
    symbol: str | None = None,
    status: str | None = None,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
):
    return []


@router.get("/orders/{order_id}")
async def get_order(order_id: str, _: dict = Depends(require_roles("admin", "trader", "viewer"))):
    raise HTTPException(status_code=404, detail="Order not found")


@router.delete("/orders/{order_id}")
async def cancel_order(
    request: Request,
    order_id: str,
    user: dict = Depends(require_roles("admin", "trader")),
    _: None = Depends(verify_trading_pin),
    __: None = Depends(cancel_limiter),
):
    await in_app_notifier.broadcast_channel(
        "orders",
        {
            "type": "order_update",
            "schema_version": "1.1",
            "request_id": request.headers.get("X-Request-ID", str(uuid4())),
            "ts_ms": int(time.time() * 1000),
            "order_id": order_id,
            "status": "cancelled",
            "user": user.get("sub"),
        },
    )
    return OrderResponse(order_id=order_id, status="cancelled")


@router.get("/positions")
async def list_positions(_: dict = Depends(require_roles("admin", "trader", "viewer"))):
    return []
