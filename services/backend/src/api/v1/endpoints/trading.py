"""Trading endpoints -- manual order placement and management."""
from __future__ import annotations

import logging
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, model_validator

from chetak_config_common.clock import now_ms

from ....core.auth import require_roles, verify_trading_pin
from ....core.rate_limit import rate_limiter
from ....notifications.in_app_notifier import in_app_notifier
from ....repositories.base import OrderRepository
from ....services.base import TradingService
from ...deps import get_order_repo, get_redis_writer, get_trading_service
from ..schemas.trading import WebhookAckResponse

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
    req: PlaceOrderRequest,
    user: dict = Depends(require_roles("admin", "trader")),
    _: None = Depends(verify_trading_pin),
    __: None = Depends(order_limiter),
    svc: TradingService = Depends(get_trading_service),
):
    """Submit a manual order through the full OMS guard chain."""
    from decimal import Decimal

    price = Decimal(str(req.normalized_price_paisa())) / 100
    result = await svc.submit_manual_order(
        symbol=req.symbol, side=req.side, quantity=req.quantity,
        price=price, order_type=req.order_type, user_id=user.get("sub", ""),
    )
    if result["status"] == "accepted":
        await in_app_notifier.broadcast_channel("orders", {
            "type": "order_update", "schema_version": "1.1",
            "order_id": result["order_id"], "status": "submitted",
            "symbol": req.symbol, "side": req.side, "quantity": req.quantity,
            "price": req.normalized_price_paisa() / 100.0,
            "price_paisa": req.normalized_price_paisa(),
            "strategy_id": "manual", "user": user.get("sub"),
            "ts_ms": now_ms(),
        })
    return OrderResponse(
        order_id=result["order_id"], status=result["status"],
        message=result.get("reason", ""),
    )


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


@router.get("/orders/{order_id}", response_model=OrderListItem)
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


@router.delete("/orders/{order_id}", response_model=OrderResponse)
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
            "ts_ms": now_ms(),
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
    svc: TradingService = Depends(get_trading_service),
):
    """List current positions enriched with last traded price from Redis.

    LTP sourced from Redis DB 1 (tick relay). Falls back to None if
    no recent tick available. P&L computed from LTP when available.
    """
    summaries = await svc.list_positions()

    # Enrich with LTP from Redis ticks (Sprint 4)
    ltp_cache: dict[str, float | None] = {}
    try:
        redis_mgr = getattr(request.app.state, "redis_manager", None)
        if redis_mgr:
            import orjson

            r = await redis_mgr.get(1)  # Redis DB 1 = ticks
            for p in summaries:
                raw = await r.get(f"ticks:{p.symbol}")
                if raw:
                    try:
                        tick = orjson.loads(raw)
                        ltp_cache[p.symbol] = float(tick.get("price", tick.get("ltp", 0)))
                    except Exception:
                        pass
    except Exception:
        pass  # Graceful degradation — LTP stays None

    items = []
    for p in summaries:
        avg = p.avg_price or 0.0
        ltp = ltp_cache.get(p.symbol)
        pnl = None
        pnl_pct = None
        if ltp and avg > 0 and p.quantity:
            # Unrealized P&L: (ltp - avg_entry) * qty for long, inverse for short
            if p.side.lower() == "buy":
                pnl = round((ltp - avg) * p.quantity, 2)
            else:
                pnl = round((avg - ltp) * p.quantity, 2)
            pnl_pct = round(pnl / (avg * abs(p.quantity)) * 100, 2) if avg else None

        items.append(PositionItem(
            symbol=p.symbol, side=p.side, quantity=p.quantity,
            avg_price=p.avg_price, avg_entry=p.avg_price,
            avg_price_paisa=int(avg * 100),
            ltp=ltp,
            pnl=pnl,
            pnl_percent=pnl_pct,
        ))
    return items


class ClosePositionRequest(BaseModel):
    pin: str = ""


@router.post("/positions/{symbol}/close", response_model=OrderResponse)
async def close_position(
    symbol: str,
    req: ClosePositionRequest | None = None,
    user: dict = Depends(require_roles("admin", "trader")),
    _: None = Depends(verify_trading_pin),
    __: None = Depends(order_limiter),
    svc: TradingService = Depends(get_trading_service),
):
    """Close an open position by routing counter-order through OMS."""
    result = await svc.close_position(symbol=symbol, user_id=user.get("sub", ""))
    if result["status"] == "rejected" and "No open position" in result.get("reason", ""):
        raise HTTPException(status_code=400, detail=result["reason"])
    if result["status"] == "accepted":
        await in_app_notifier.broadcast_channel("orders", {
            "type": "order_update", "order_id": result["order_id"],
            "status": "submitted", "symbol": symbol, "strategy_id": "manual_close",
        })
    return OrderResponse(
        order_id=result["order_id"], status=result["status"],
        message=result.get("reason", f"Close order placed for {symbol}"),
    )


@router.get("/live-pnl", response_model=LivePnLResponse)
async def get_live_pnl(
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    svc: TradingService = Depends(get_trading_service),
):
    """Get real-time P&L summary from OMS gateway."""
    data = await svc.get_live_pnl()
    return LivePnLResponse(
        total_realized_pnl=data.get("total_pnl", 0.0),
        total_unrealized_pnl=data.get("unrealized_pnl", 0.0),
        net_pnl=data.get("total_pnl", 0.0),
        open_order_count=data.get("open_orders", 0),
        filled_order_count=data.get("filled_orders", 0),
        timestamp_ms=now_ms(),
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
    _: dict = Depends(require_roles("admin")),
    svc: TradingService = Depends(get_trading_service),
):
    """Trigger a manual reconciliation between OMS and broker state."""
    data = await svc.run_reconciliation()
    return ReconciliationResponse(
        total_discrepancies=data["total_discrepancies"],
        has_critical=data["has_critical"],
        brokers_checked=data["brokers_checked"],
        duration_ms=data["duration_ms"],
        position_discrepancies=[
            ReconciliationDiscrepancy(**d) for d in data.get("position_discrepancies", [])
        ],
        order_discrepancies=[
            ReconciliationDiscrepancy(**d) for d in data.get("order_discrepancies", [])
        ],
    )


# ---------------------------------------------------------------------------
# Tier 2: Broker Webhooks (Postbacks)
# ---------------------------------------------------------------------------

@router.post("/webhooks/{broker}/orders", status_code=202, response_model=WebhookAckResponse)
async def broker_order_webhook(
    request: Request,
    broker: str,
    redis_writer=Depends(get_redis_writer),
):
    """Tier 2 Backup: Receive order updates from brokers via HTTP push."""
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    if not redis_writer:
        raise HTTPException(status_code=503, detail="Message broker unavailable")

    import orjson
    msg = orjson.dumps({
        "broker": broker.lower(),
        "event_type": "order_update_webhook",
        "raw_data": payload,
    })
    await redis_writer.publish(5, "orders:updates", msg.decode())
    return {"status": "accepted", "message": "Webhook payload received and queued"}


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
    _: dict = Depends(require_roles("admin", "trader")),
    svc: TradingService = Depends(get_trading_service),
):
    """Get latency waterfall breakdown for an order."""
    from ....core.error_handling import NotFoundError

    try:
        data = await svc.get_order_latency(order_id)
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Order not found")
    return LatencyWaterfallResponse(
        order_id=data["order_id"],
        waterfall=data.get("waterfall", {}),
        total_latency_ms=data.get("total_latency_ms", 0),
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
