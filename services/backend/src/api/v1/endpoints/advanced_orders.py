"""Advanced order endpoints -- bracket, cover, GTT, iceberg, TWAP."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ....core.auth import require_roles, verify_trading_pin
from ....core.rate_limit import rate_limiter
from ....notifications.in_app_notifier import in_app_notifier
from ...deps import get_advanced_order_engine

router = APIRouter()
order_limiter = rate_limiter.dependency("advanced_orders", max_requests=20, window_seconds=60)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class BracketOrderRequest(BaseModel):
    model_config = {"strict": True}

    symbol: str
    side: str
    qty: int
    entry_price: float
    stop_loss: float
    target: float


class CoverOrderRequest(BaseModel):
    model_config = {"strict": True}

    symbol: str
    side: str
    qty: int
    price: float
    stop_loss: float


class GTTOrderRequest(BaseModel):
    model_config = {"strict": True}

    symbol: str
    side: str
    qty: int
    trigger_price: float
    limit_price: float = 0.0


class IcebergOrderRequest(BaseModel):
    model_config = {"strict": True}

    symbol: str
    side: str
    qty: int
    price: float
    chunk_size: int = 0


class TWAPOrderRequest(BaseModel):
    model_config = {"strict": True}

    symbol: str
    side: str
    qty: int
    price: float
    duration_sec: int = 300
    num_slices: int = 10


class AdvancedOrderResponse(BaseModel):
    order_id: str
    order_type: str
    status: str
    legs: list[dict] = []
    message: str = ""


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/bracket", response_model=AdvancedOrderResponse)
async def place_bracket_order(
    req: BracketOrderRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(verify_trading_pin),
    ___: None = Depends(order_limiter),
    engine=Depends(get_advanced_order_engine),
):
    """Place a bracket order (entry + target + stop-loss)."""
    result = await engine.place_bracket_order(
        symbol=req.symbol, side=req.side, qty=req.qty,
        entry_price=req.entry_price, stop_loss=req.stop_loss, target=req.target,
    )
    raw_legs = result.get("legs", [])
    legs_list = raw_legs if isinstance(raw_legs, list) else []
    await in_app_notifier.broadcast_channel("orders", {
        "type": "order_update", "order_id": result["order_id"],
        "order_type": "bracket",
        "status": result.get("state", result.get("status", "submitted")),
        "symbol": req.symbol, "side": req.side,
    })
    return AdvancedOrderResponse(
        order_id=result["order_id"], order_type="bracket",
        status=result.get("state", result.get("status", "submitted")),
        legs=legs_list,
    )


@router.post("/cover", response_model=AdvancedOrderResponse)
async def place_cover_order(
    req: CoverOrderRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(verify_trading_pin),
    ___: None = Depends(order_limiter),
    engine=Depends(get_advanced_order_engine),
):
    """Place a cover order (entry + mandatory stop-loss)."""
    result = await engine.place_cover_order(
        symbol=req.symbol, side=req.side, qty=req.qty,
        price=req.price, stop_loss=req.stop_loss,
    )
    raw_legs = result.get("legs", [])
    legs_list = raw_legs if isinstance(raw_legs, list) else []
    await in_app_notifier.broadcast_channel("orders", {
        "type": "order_update", "order_id": result["order_id"],
        "order_type": "cover",
        "status": result.get("state", result.get("status", "submitted")),
        "symbol": req.symbol, "side": req.side,
    })
    return AdvancedOrderResponse(
        order_id=result["order_id"], order_type="cover",
        status=result.get("state", result.get("status", "submitted")),
        legs=legs_list,
    )


@router.post("/gtt", response_model=AdvancedOrderResponse)
async def place_gtt_order(
    req: GTTOrderRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(verify_trading_pin),
    ___: None = Depends(order_limiter),
    engine=Depends(get_advanced_order_engine),
):
    """Place a GTT (Good Till Trigger) order."""
    result = await engine.place_gtt_order(
        symbol=req.symbol, side=req.side, qty=req.qty,
        trigger_price=req.trigger_price, limit_price=req.limit_price,
    )
    await in_app_notifier.broadcast_channel("orders", {
        "type": "order_update", "order_id": result["order_id"],
        "order_type": "gtt",
        "status": result.get("status", "pending_trigger"),
        "symbol": req.symbol, "side": req.side,
    })
    return AdvancedOrderResponse(
        order_id=result["order_id"], order_type="gtt",
        status=result.get("status", "pending_trigger"),
    )


@router.post("/iceberg", response_model=AdvancedOrderResponse)
async def place_iceberg_order(
    req: IcebergOrderRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(verify_trading_pin),
    ___: None = Depends(order_limiter),
    engine=Depends(get_advanced_order_engine),
):
    """Place an iceberg order (large order split into chunks)."""
    result = await engine.place_iceberg_order(
        symbol=req.symbol, side=req.side, qty=req.qty,
        price=req.price, chunk_size=req.chunk_size,
    )
    raw_legs = result.get("legs", [])
    legs_list = raw_legs if isinstance(raw_legs, list) else []
    await in_app_notifier.broadcast_channel("orders", {
        "type": "order_update", "order_id": result["order_id"],
        "order_type": "iceberg",
        "status": result.get("state", result.get("status", "submitted")),
        "symbol": req.symbol, "side": req.side,
    })
    return AdvancedOrderResponse(
        order_id=result["order_id"], order_type="iceberg",
        status=result.get("state", result.get("status", "submitted")),
        legs=legs_list,
    )


@router.post("/twap", response_model=AdvancedOrderResponse)
async def place_twap_order(
    req: TWAPOrderRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(verify_trading_pin),
    ___: None = Depends(order_limiter),
    engine=Depends(get_advanced_order_engine),
):
    """Place a TWAP (Time-Weighted Average Price) order."""
    result = await engine.place_twap_order(
        symbol=req.symbol, side=req.side, qty=req.qty,
        price=req.price, duration_sec=req.duration_sec, num_slices=req.num_slices,
    )
    raw_legs = result.get("legs", [])
    legs_list = raw_legs if isinstance(raw_legs, list) else []
    await in_app_notifier.broadcast_channel("orders", {
        "type": "order_update", "order_id": result["order_id"],
        "order_type": "twap",
        "status": result.get("state", result.get("status", "submitted")),
        "symbol": req.symbol, "side": req.side,
    })
    return AdvancedOrderResponse(
        order_id=result["order_id"], order_type="twap",
        status=result.get("state", result.get("status", "submitted")),
        legs=legs_list,
    )


@router.get("/{order_id}", response_model=AdvancedOrderResponse)
async def get_advanced_order(
    order_id: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    engine=Depends(get_advanced_order_engine),
):
    """Get status of an advanced order."""
    order = engine.get_order(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Advanced order not found")
    return AdvancedOrderResponse(
        order_id=order_id,
        order_type=getattr(order, "order_type", "unknown"),
        status=getattr(order, "status", "unknown"),
        legs=getattr(order, "legs", []),
    )
