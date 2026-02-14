"""Broker management endpoints -- credential management and status."""
from __future__ import annotations
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter

router = APIRouter()
broker_list_limiter = rate_limiter.dependency("brokers_list", max_requests=120, window_seconds=60)
broker_get_limiter = rate_limiter.dependency("brokers_get", max_requests=120, window_seconds=60)


class BrokerStatusResponse(BaseModel):
    broker: str
    connected: bool
    symbols: int = 0


@router.get("/", response_model=list[BrokerStatusResponse])
async def list_brokers(
    _: dict = Depends(require_roles("admin")),
    __: None = Depends(broker_list_limiter),
):
    return [
        BrokerStatusResponse(broker="fyers", connected=False),
        BrokerStatusResponse(broker="zerodha", connected=False),
        BrokerStatusResponse(broker="upstox", connected=False),
        BrokerStatusResponse(broker="shoonya", connected=False),
    ]


@router.get("/{broker_name}")
async def get_broker(
    broker_name: str,
    _: dict = Depends(require_roles("admin")),
    __: None = Depends(broker_get_limiter),
):
    return {"broker": broker_name, "connected": False}
