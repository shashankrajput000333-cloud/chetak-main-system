"""Broker management endpoints -- status, scoring, and smart routing info."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....orchestrator.broker_selector import BrokerSelector, BrokerScore

router = APIRouter()
broker_list_limiter = rate_limiter.dependency("brokers_list", max_requests=120, window_seconds=60)
broker_get_limiter = rate_limiter.dependency("brokers_get", max_requests=120, window_seconds=60)

# Singleton selector -- will be populated by lifespan or orchestrator init
_broker_selector: BrokerSelector | None = None


def get_broker_selector() -> BrokerSelector:
    """Return the global broker selector, creating one if needed."""
    global _broker_selector  # noqa: PLW0603
    if _broker_selector is None:
        _broker_selector = BrokerSelector()
        # Register all supported brokers
        for b in ("fyers", "zerodha", "upstox", "shoonya"):
            _broker_selector.register(b)
    return _broker_selector


class BrokerStatusResponse(BaseModel):
    broker: str
    connected: bool
    composite_score: float = 0.0
    latency_p50: float = 0.0
    fill_rate: float = 0.0
    error_rate: float = 0.0
    is_available: bool = True


class BrokerDetailResponse(BaseModel):
    broker: str
    connected: bool
    composite_score: float = 0.0
    latency_score: float = 0.0
    fill_rate_score: float = 0.0
    slippage_score: float = 0.0
    error_rate_score: float = 0.0
    cost_score: float = 0.0
    margin_score: float = 0.0
    is_available: bool = True
    reason: str = ""


@router.get("/", response_model=list[BrokerStatusResponse])
async def list_brokers(
    _: dict = Depends(require_roles("admin")),
    __: None = Depends(broker_list_limiter),
):
    """List all registered brokers with their current scoring metrics."""
    selector = get_broker_selector()
    scores = selector.get_scores()
    return [
        BrokerStatusResponse(
            broker=s.broker,
            connected=s.is_available,
            composite_score=round(s.score, 2),
            latency_p50=s.latency_score,
            fill_rate=s.fill_rate_score,
            error_rate=s.error_rate_score,
            is_available=s.is_available,
        )
        for s in scores
    ]


@router.get("/{broker_name}", response_model=BrokerDetailResponse)
async def get_broker(
    broker_name: str,
    _: dict = Depends(require_roles("admin")),
    __: None = Depends(broker_get_limiter),
):
    """Get detailed score breakdown for a specific broker."""
    selector = get_broker_selector()
    scores = selector.get_scores()
    for s in scores:
        if s.broker == broker_name:
            return BrokerDetailResponse(
                broker=s.broker,
                connected=s.is_available,
                composite_score=round(s.score, 2),
                latency_score=s.latency_score,
                fill_rate_score=s.fill_rate_score,
                slippage_score=s.slippage_score,
                error_rate_score=s.error_rate_score,
                cost_score=s.cost_score,
                margin_score=s.margin_score,
                is_available=s.is_available,
                reason=s.reason,
            )
    raise HTTPException(status_code=404, detail=f"Broker '{broker_name}' not registered")
