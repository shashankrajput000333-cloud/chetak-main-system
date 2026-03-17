"""Trading endpoints -- manual order placement and management."""
from __future__ import annotations

import logging
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, model_validator

from ....core.auth import require_roles, verify_trading_pin
from ....core.rate_limit import rate_limiter
from ....notifications.in_app_notifier import in_app_notifier
from ....repositories.base import FillRepository, OrderRepository
from ...deps import get_fill_repo, get_order_repo

logger = logging.getLogger(__name__)

router = APIRouter()
order_limiter = rate_limiter.dependency("trading_orders", max_requests=30, window_seconds=60)
cancel_limiter = rate_limiter.dependency("trading_cancel", max_requests=30, window_seconds=60)


class PlaceOrderRequest(BaseModel):
    model_config = {"strict": True}  # Prevent implicit type coercion on financial data

    symbol: str
    side: str  # "buy" or "sell"
    quantity: int
    price_paisa: int | None = None
    price: float | None = None
    order_type: str = "MARKET"

    @model_validator(mode="after")
    def validate_price_fields(self) -> PlaceOrderRequest:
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
    id: str = ""
    order_id: str
    symbol: str
    side: str
    quantity: int
    price: float | None = None
    price_paisa: int
    order_type: str
    status: str
    strategy_id: str = ""
    created_at: int = 0
    updated_at: int = 0


@router.post("/orders", response_model=OrderResponse)
async def place_order(
    request: Request,
    req: PlaceOrderRequest,
    user: dict = Depends(require_roles("admin", "trader")),
    _: None = Depends(verify_trading_pin),
    __: None = Depends(order_limiter),
    repo: OrderRepository = Depends(get_order_repo),
):
    """Submit an order to OMS and persist to DB."""
    # Kill switch guard
    oms_gateway = getattr(request.app.state, "oms_gateway", None)
    if oms_gateway is not None and oms_gateway.kill_switch.is_active:
        raise HTTPException(
            status_code=403,
            detail=f"Trading halted: {oms_gateway.kill_switch.reason}",
        )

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
        "id": order_id,
        "order_id": order_id,
        "status": "submitted",
        "symbol": req.symbol,
        "side": req.side,
        "order_type": req.order_type,
        "quantity": req.quantity,
        "qty": req.quantity,
        "price": req.normalized_price_paisa() / 100.0,
        "price_paisa": req.normalized_price_paisa(),
        "strategy_id": "manual",
        "created_at": now_ms,
        "user": user.get("sub"),
    }
    await in_app_notifier.broadcast_channel("orders", event)
    return OrderResponse(order_id=order_id, status="submitted", message="Order queued")


@router.get("/orders", response_model=list[OrderListItem])
async def list_orders(
    symbol: str | None = None,
    status: str | None = None,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    repo: OrderRepository = Depends(get_order_repo),
):
    """List orders from the database with optional filters."""
    records = await repo.list_orders(symbol=symbol, status=status, limit=100)
    return [
        OrderListItem(
            id=r.order_id, order_id=r.order_id, symbol=r.symbol, side=r.side,
            quantity=r.quantity, price=r.price_paisa / 100.0 if r.price_paisa else None,
            price_paisa=r.price_paisa, order_type=r.order_type, status=r.status,
            strategy_id=r.strategy_id, created_at=r.created_at, updated_at=r.updated_at,
        )
        for r in records
    ]


@router.get("/orders/{order_id}")
async def get_order(
    order_id: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    repo: OrderRepository = Depends(get_order_repo),
):
    """Retrieve a specific order by ID."""
    record = await repo.get_by_id(order_id)
    if not record:
        raise HTTPException(status_code=404, detail="Order not found")
    return OrderListItem(
        id=record.order_id, order_id=record.order_id, symbol=record.symbol,
        side=record.side, quantity=record.quantity,
        price=record.price_paisa / 100.0 if record.price_paisa else None,
        price_paisa=record.price_paisa, order_type=record.order_type,
        status=record.status, strategy_id=record.strategy_id,
        created_at=record.created_at, updated_at=record.updated_at,
    )


@router.delete("/orders/{order_id}")
async def cancel_order(
    request: Request,
    order_id: str,
    user: dict = Depends(require_roles("admin", "trader")),
    _: None = Depends(verify_trading_pin),
    __: None = Depends(cancel_limiter),
    repo: OrderRepository = Depends(get_order_repo),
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
            "id": order_id,
            "order_id": order_id,
            "symbol": record.symbol,
            "side": record.side,
            "order_type": record.order_type,
            "quantity": record.quantity,
            "price": record.price_paisa / 100.0 if record.price_paisa else None,
            "price_paisa": record.price_paisa,
            "status": "cancelled",
            "strategy_id": record.strategy_id,
            "user": user.get("sub"),
        },
    )
    return OrderResponse(order_id=order_id, status="cancelled")


class PositionItem(BaseModel):
    symbol: str
    side: str
    quantity: int
    avg_price: float | None = None
    avg_entry: float | None = None
    avg_price_paisa: int
    ltp: float | None = None
    pnl: float | None = None
    pnl_percent: float | None = None
    realized_pnl: float = 0.0
    strategy_id: str = ""


class LivePnLResponse(BaseModel):
    total_realized_pnl: float = 0.0
    total_unrealized_pnl: float = 0.0
    net_pnl: float = 0.0
    positions: list[PositionItem] = []
    open_order_count: int = 0
    filled_order_count: int = 0
    timestamp_ms: int = 0


@router.get("/positions", response_model=list[PositionItem])
async def list_positions(
    request: Request,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    fill_repo: FillRepository = Depends(get_fill_repo),
):
    """List current positions aggregated from fills."""
    try:
        fills = await fill_repo.list_recent(limit=10000)
    except Exception:
        logger.warning("list_positions fill_repo read failed", exc_info=True)
        return []

    # Aggregate fills into net positions per symbol
    positions: dict[str, dict] = {}
    for f in fills:
        key = f"{f.symbol}:{f.side}"
        if key not in positions:
            positions[key] = {
                "symbol": f.symbol,
                "side": f.side,
                "total_qty": 0,
                "total_cost": 0,
                "strategy_id": getattr(f, "strategy_id", ""),
            }
        positions[key]["total_qty"] += f.quantity
        positions[key]["total_cost"] += f.price_paisa * f.quantity

    result = []
    for p in positions.values():
        if p["total_qty"] <= 0:
            continue
        avg_paisa = p["total_cost"] // p["total_qty"] if p["total_qty"] else 0
        avg_price = avg_paisa / 100.0 if avg_paisa else None
        result.append(PositionItem(
            symbol=p["symbol"],
            side=p["side"],
            quantity=p["total_qty"],
            avg_price=avg_price,
            avg_entry=avg_price,
            avg_price_paisa=avg_paisa,
            strategy_id=p["strategy_id"],
        ))
    return result


class ClosePositionRequest(BaseModel):
    pin: str = ""


@router.post("/positions/{symbol}/close", response_model=OrderResponse)
async def close_position(
    request: Request,
    symbol: str,
    req: ClosePositionRequest | None = None,
    user: dict = Depends(require_roles("admin", "trader")),
    _: None = Depends(verify_trading_pin),
    __: None = Depends(order_limiter),
    order_repo: OrderRepository = Depends(get_order_repo),
    fill_repo: FillRepository = Depends(get_fill_repo),
):
    """Close an open position by placing a counter-order at market price."""
    # Aggregate fills to find net position for symbol
    try:
        fills = await fill_repo.list_recent(limit=10000)
    except Exception:
        raise HTTPException(status_code=503, detail="Could not load fills")

    net_qty: dict[str, int] = {}
    net_side: dict[str, str] = {}
    for f in fills:
        if f.symbol != symbol:
            continue
        key = f.side
        net_qty[key] = net_qty.get(key, 0) + f.quantity
        net_side[key] = f.side

    # Determine position to close (buy fills minus sell fills, or vice versa)
    buy_qty = net_qty.get("buy", 0)
    sell_qty = net_qty.get("sell", 0)
    net = buy_qty - sell_qty

    if net == 0:
        raise HTTPException(status_code=400, detail=f"No open position for {symbol}")

    # Counter-order: if net > 0 (long), sell; if net < 0 (short), buy
    close_side = "sell" if net > 0 else "buy"
    close_qty = abs(net)

    from ....repositories.base import OrderRecord

    order_id = str(uuid4())
    now_ms = int(time.time() * 1000)
    record = OrderRecord(
        order_id=order_id,
        symbol=symbol,
        side=close_side,
        quantity=close_qty,
        price_paisa=0,
        order_type="MARKET",
        status="submitted",
        user_id=user.get("sub", ""),
        strategy_id="manual_close",
        broker_order_id="",
        created_at=now_ms,
    )
    await order_repo.insert(record)

    await in_app_notifier.broadcast_channel(
        "orders",
        {
            "type": "order_update",
            "id": order_id,
            "order_id": order_id,
            "status": "submitted",
            "symbol": symbol,
            "side": close_side,
            "quantity": close_qty,
            "order_type": "MARKET",
            "strategy_id": "manual_close",
        },
    )
    return OrderResponse(
        order_id=order_id, status="submitted",
        message=f"Close order placed: {close_side} {close_qty} {symbol}",
    )


@router.get("/live-pnl", response_model=LivePnLResponse)
async def get_live_pnl(
    request: Request,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    order_repo: OrderRepository = Depends(get_order_repo),
):
    """Get real-time P&L summary across all positions and orders.

    Aggregates data from the OMS gateway and order repository.
    """
    oms_gateway = getattr(request.app.state, "oms_gateway", None)
    now_ms = int(time.time() * 1000)

    # Count orders by status from DB
    try:
        all_orders = await order_repo.list_orders(limit=1000)
        open_count = sum(1 for o in all_orders if o.status in ("submitted", "open", "partial"))
        filled_count = sum(1 for o in all_orders if o.status == "filled")
    except Exception:
        logger.warning("get_live_pnl order count failed", exc_info=True)
        open_count = 0
        filled_count = 0

    # Get position data from OMS gateway
    positions: list[PositionItem] = []
    realized_pnl = 0.0
    if oms_gateway is not None:
        for order in oms_gateway._orders.values():
            if order.filled_qty > 0:
                avg_paisa = int(order.avg_fill_price * 100)
                avg_price = float(order.avg_fill_price) if order.avg_fill_price else None
                positions.append(PositionItem(
                    symbol=order.request.symbol,
                    side=order.request.side.value if hasattr(order.request.side, "value") else str(order.request.side),
                    quantity=order.filled_qty,
                    avg_price=avg_price,
                    avg_entry=avg_price,
                    avg_price_paisa=avg_paisa,
                    strategy_id=order.request.strategy_id,
                ))

    return LivePnLResponse(
        total_realized_pnl=realized_pnl,
        total_unrealized_pnl=0.0,
        net_pnl=realized_pnl,
        positions=positions,
        open_order_count=open_count,
        filled_order_count=filled_count,
        timestamp_ms=now_ms,
    )


class ReconciliationDiscrepancy(BaseModel):
    type: str
    severity: str
    symbol: str = ""
    broker: str = ""
    message: str = ""


class ReconciliationResponse(BaseModel):
    total_discrepancies: int
    has_critical: bool
    brokers_checked: list[str]
    duration_ms: int
    position_discrepancies: list[ReconciliationDiscrepancy] = []
    order_discrepancies: list[ReconciliationDiscrepancy] = []


@router.post("/reconcile", response_model=ReconciliationResponse)
async def run_reconciliation(
    request: Request,
    _: dict = Depends(require_roles("admin")),
):
    """Trigger a manual reconciliation between OMS and broker state.

    Compares positions and open orders with all connected brokers.
    """
    oms_gateway = getattr(request.app.state, "oms_gateway", None)
    if oms_gateway is None:
        raise HTTPException(status_code=503, detail="OMS gateway not available")

    report = await oms_gateway.run_reconciliation()
    return ReconciliationResponse(
        total_discrepancies=report.total_discrepancies,
        has_critical=report.has_critical,
        brokers_checked=report.brokers_checked,
        duration_ms=report.duration_ms,
        position_discrepancies=[
            ReconciliationDiscrepancy(
                type=d.discrepancy_type.value,
                severity=d.severity.value,
                symbol=d.symbol,
                broker=d.broker,
                message=d.message,
            )
            for d in report.position_discrepancies
        ],
        order_discrepancies=[
            ReconciliationDiscrepancy(
                type=d.discrepancy_type.value,
                severity=d.severity.value,
                symbol=getattr(d, "symbol", ""),
                broker=d.broker,
                message=d.message,
            )
            for d in report.order_discrepancies
        ],
    )


# ---------------------------------------------------------------------------
# Tier 2: Broker Webhooks (Postbacks)
# ---------------------------------------------------------------------------

@router.post("/webhooks/{broker}/orders", status_code=202)
async def broker_order_webhook(
    request: Request,
    broker: str,
):
    """
    Tier 2 Backup: Receive order updates directly from brokers via HTTP push.
    This protects against WebSocket disconnects or dropped packets.
    """
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    # Access Redis from application state
    redis_manager = getattr(request.app.state, "redis_manager", None)
    if not redis_manager:
        raise HTTPException(status_code=503, detail="Message broker unavailable")

    try:

        import orjson
        pubsub_payload = {
            "broker": broker.lower(),
            "event_type": "order_update_webhook",
            "raw_data": payload,
        }
        # Push to the exact same channel as Tier 1. The OMS Gateway handles idempotency.
        await redis_manager.publish("orders:updates", orjson.dumps(pubsub_payload))
        return {"status": "accepted", "message": "Webhook payload received and queued"}
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to publish webhook payload")


# ---------------------------------------------------------------------------
# Latency Waterfall
# ---------------------------------------------------------------------------


class LatencyWaterfallResponse(BaseModel):
    order_id: str
    waterfall: dict[str, int] = {}
    total_latency_ms: int = 0


@router.get("/orders/{order_id}/latency", response_model=LatencyWaterfallResponse)
async def get_order_latency(
    order_id: str,
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
):
    """Get latency waterfall breakdown for an order."""
    gateway = request.app.state.oms_gateway
    managed = gateway.get_order(order_id)
    if not managed:
        raise HTTPException(status_code=404, detail="Order not found")

    wf = managed.latency_waterfall
    total = 0
    if wf.get("oms_received") and wf.get("fill_received"):
        total = wf["fill_received"] - wf["oms_received"]
    elif wf.get("oms_received") and wf.get("broker_ack"):
        total = wf["broker_ack"] - wf["oms_received"]

    return LatencyWaterfallResponse(
        order_id=order_id,
        waterfall=wf,
        total_latency_ms=total,
    )


# ── Decision Context ──────────────────────────────────────────


class DecisionContextResponse(BaseModel):
    order_id: str
    decision: dict = {}


@router.get("/orders/{order_id}/decision", response_model=DecisionContextResponse)
async def get_order_decision(
    order_id: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    order_repo: OrderRepository = Depends(get_order_repo),
):
    """Get decision context (signal confidence, regime, penalties) for an order.

    Reads the ``metadata`` JSONB column from the orders table. Populated
    by signal_service when the order is created.
    """
    record = await order_repo.get_by_order_id(order_id)
    if not record:
        raise HTTPException(status_code=404, detail="Order not found")
    metadata = getattr(record, "metadata", None) or {}
    if isinstance(metadata, str):
        import orjson

        try:
            metadata = orjson.loads(metadata)
        except Exception:
            metadata = {}
    return DecisionContextResponse(order_id=order_id, decision=metadata)
