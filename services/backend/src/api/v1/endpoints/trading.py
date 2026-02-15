"""Trading endpoints -- manual order placement and management."""
from __future__ import annotations
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, model_validator
from ....core.auth import require_roles, verify_trading_pin
from ....core.rate_limit import rate_limiter
from ....notifications.in_app_notifier import in_app_notifier
from ...deps import get_order_repo
from ....repositories.postgres import PgOrderRepository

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


class OrderListItem(BaseModel):
    order_id: str
    symbol: str
    side: str
    quantity: int
    price_paisa: int
    order_type: str
    status: str


@router.post("/orders", response_model=OrderResponse)
async def place_order(
    request: Request,
    req: PlaceOrderRequest,
    user: dict = Depends(require_roles("admin", "trader")),
    _: None = Depends(verify_trading_pin),
    __: None = Depends(order_limiter),
    repo: PgOrderRepository = Depends(get_order_repo),
):
    """Submit an order to OMS and persist to DB."""
    from ....repositories.base import OrderRecord

    order_id = str(uuid4())
    now_ms = int(time.time() * 1000)

    record = OrderRecord(
        order_id=order_id,
        symbol=req.symbol,
        side=req.side,
        quantity=req.quantity,
        price_paisa=req.normalized_price_paisa(),
        order_type=req.order_type,
        status="submitted",
        user_id=user.get("sub", ""),
        strategy_id="manual",
        broker_order_id="",
        created_at=now_ms,
    )
    await repo.insert(record)

    event = {
        "type": "order_update",
        "schema_version": "1.1",
        "request_id": request.headers.get("X-Request-ID", str(uuid4())),
        "ts_ms": now_ms,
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


@router.get("/orders", response_model=list[OrderListItem])
async def list_orders(
    symbol: str | None = None,
    status: str | None = None,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    repo: PgOrderRepository = Depends(get_order_repo),
):
    """List orders from the database with optional filters."""
    records = await repo.list_orders(symbol=symbol, status=status, limit=100)
    return [
        OrderListItem(
            order_id=r.order_id, symbol=r.symbol, side=r.side,
            quantity=r.quantity, price_paisa=r.price_paisa,
            order_type=r.order_type, status=r.status,
        )
        for r in records
    ]


@router.get("/orders/{order_id}")
async def get_order(
    order_id: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    repo: PgOrderRepository = Depends(get_order_repo),
):
    """Retrieve a specific order by ID."""
    record = await repo.get_by_id(order_id)
    if not record:
        raise HTTPException(status_code=404, detail="Order not found")
    return OrderListItem(
        order_id=record.order_id, symbol=record.symbol, side=record.side,
        quantity=record.quantity, price_paisa=record.price_paisa,
        order_type=record.order_type, status=record.status,
    )


@router.delete("/orders/{order_id}")
async def cancel_order(
    request: Request,
    order_id: str,
    user: dict = Depends(require_roles("admin", "trader")),
    _: None = Depends(verify_trading_pin),
    __: None = Depends(cancel_limiter),
    repo: PgOrderRepository = Depends(get_order_repo),
):
    """Cancel an order and update its status in the DB."""
    record = await repo.get_by_id(order_id)
    if not record:
        raise HTTPException(status_code=404, detail="Order not found")

    await repo.update_status(order_id, "cancelled")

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
    """List current positions. Populated from fill tracker aggregation."""
    # Positions are derived from order fills -- requires fill aggregation
    # which will be fully wired when the OMS gateway is integrated in Phase 8.
    return []
