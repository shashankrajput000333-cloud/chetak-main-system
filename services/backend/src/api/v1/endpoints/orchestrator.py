"""Orchestrator endpoints -- deploy/undeploy/pause strategies."""
from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from chetak_config_common.clock import now_ms

from ....core.audit import AuditAction, audit_logger
from ....core.auth import require_roles, verify_trading_pin
from ....core.rate_limit import rate_limiter
from ....notifications.in_app_notifier import in_app_notifier
from ....orchestrator.strategy_manager import StrategyManager
from ...deps import get_redis_reader
from ..schemas.orchestrator import OrchestratorStatusResponse, StrategyActionResponse

router = APIRouter()
logger = logging.getLogger(__name__)
deploy_limiter = rate_limiter.dependency("orchestrator_deploy", max_requests=10, window_seconds=60)
undeploy_limiter = rate_limiter.dependency("orchestrator_undeploy", max_requests=10, window_seconds=60)
pause_limiter = rate_limiter.dependency("orchestrator_pause", max_requests=30, window_seconds=60)
resume_limiter = rate_limiter.dependency("orchestrator_resume", max_requests=30, window_seconds=60)

# Singleton strategy manager -- application-level lifecycle
_strategy_manager: StrategyManager | None = None


def get_strategy_manager() -> StrategyManager:
    """Return the global StrategyManager, creating one lazily if needed."""
    global _strategy_manager  # noqa: PLW0603
    if _strategy_manager is None:
        _strategy_manager = StrategyManager()
    return _strategy_manager


class DeployRequest(BaseModel):
    strategy_id: str
    symbols: list[str] = []
    broker: str = ""
    params: dict[str, Any] = {}


class DeployResponse(BaseModel):
    session_id: str
    status: str
    message: str = ""


class SessionStatusResponse(BaseModel):
    session_id: str
    strategy_id: str
    state: str
    symbols: list[str] = []
    broker: str = ""


@router.post("/deploy", response_model=DeployResponse)
async def deploy_strategy(
    request: Request,
    req: DeployRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(verify_trading_pin),
    ___: None = Depends(deploy_limiter),
):
    """Deploy a strategy via the StrategyManager."""
    mgr = get_strategy_manager()
    user_info = _
    try:
        session = await mgr.deploy(
            strategy_id=req.strategy_id,
            symbols=req.symbols,
            broker=req.broker,
            params=req.params,
        )
    except ValueError as exc:
        await audit_logger.log_async(
            AuditAction.STRATEGY_DEPLOYED,
            user_id=user_info.get("user_id"),
            username=user_info.get("username", ""),
            ip_address=request.client.host if request.client else "",
            resource_type="strategy",
            resource_id=req.strategy_id,
            result="failure",
            details=str(exc),
            request_id=request.headers.get("X-Request-ID", ""),
        )
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    await audit_logger.log_async(
        AuditAction.STRATEGY_DEPLOYED,
        user_id=user_info.get("user_id"),
        username=user_info.get("username", ""),
        ip_address=request.client.host if request.client else "",
        resource_type="strategy",
        resource_id=req.strategy_id,
        new_value={"session_id": session.session_id, "symbols": req.symbols, "broker": session.broker},
        request_id=request.headers.get("X-Request-ID", ""),
    )

    await in_app_notifier.broadcast_channel(
        "strategy_status",
        {
            "type": "strategy_status",
            "schema_version": "1.1",
            "request_id": request.headers.get("X-Request-ID", str(uuid4())),
            "ts_ms": now_ms(),
            "strategy_id": req.strategy_id,
            "session_id": session.session_id,
            "state": session.state.value,
        },
    )
    return DeployResponse(
        session_id=session.session_id,
        status=session.state.value,
        message="Strategy deployed",
    )


@router.post("/undeploy", response_model=StrategyActionResponse)
async def undeploy_strategy(
    request: Request,
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(verify_trading_pin),
    ___: None = Depends(undeploy_limiter),
):
    """Undeploy a running strategy."""
    mgr = get_strategy_manager()
    user_info = _
    session = await mgr.undeploy(strategy_id, reason="user_request")
    if session is None:
        raise HTTPException(status_code=404, detail="Strategy not currently deployed")

    await audit_logger.log_async(
        AuditAction.STRATEGY_UNDEPLOYED,
        user_id=user_info.get("user_id"),
        username=user_info.get("username", ""),
        ip_address=request.client.host if request.client else "",
        resource_type="strategy",
        resource_id=strategy_id,
        request_id=request.headers.get("X-Request-ID", ""),
    )

    await in_app_notifier.broadcast_channel(
        "strategy_status",
        {
            "type": "strategy_status",
            "schema_version": "1.1",
            "request_id": request.headers.get("X-Request-ID", str(uuid4())),
            "ts_ms": now_ms(),
            "strategy_id": strategy_id,
            "state": session.state.value,
        },
    )
    return {"status": session.state.value, "strategy_id": strategy_id}


@router.post("/pause", response_model=StrategyActionResponse)
async def pause_strategy(
    request: Request,
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(pause_limiter),
):
    """Pause a running strategy."""
    mgr = get_strategy_manager()
    session = await mgr.pause(strategy_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Strategy not currently deployed")

    await in_app_notifier.broadcast_channel(
        "strategy_status",
        {
            "type": "strategy_status",
            "schema_version": "1.1",
            "request_id": request.headers.get("X-Request-ID", str(uuid4())),
            "ts_ms": now_ms(),
            "strategy_id": strategy_id,
            "state": session.state.value,
        },
    )
    return {"status": session.state.value, "strategy_id": strategy_id}


@router.post("/resume", response_model=StrategyActionResponse)
async def resume_strategy(
    request: Request,
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(resume_limiter),
):
    """Resume a paused strategy."""
    mgr = get_strategy_manager()
    session = await mgr.resume(strategy_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Strategy not currently deployed")

    await in_app_notifier.broadcast_channel(
        "strategy_status",
        {
            "type": "strategy_status",
            "schema_version": "1.1",
            "request_id": request.headers.get("X-Request-ID", str(uuid4())),
            "ts_ms": now_ms(),
            "strategy_id": strategy_id,
            "state": session.state.value,
        },
    )
    return {"status": session.state.value, "strategy_id": strategy_id}


@router.get("/status", response_model=OrchestratorStatusResponse)
async def orchestrator_status(
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    redis_reader=Depends(get_redis_reader),
):
    """Get overall orchestrator status with live engine connectivity."""
    mgr = get_strategy_manager()
    active = mgr.active_sessions

    # FIX: Check oms:heartbeat in Redis DB 5 to determine engine_connected.
    # Was always False because no code read the heartbeat key.
    engine_connected = False
    if redis_reader:
        try:
            hb = await redis_reader.get(5, "oms:heartbeat")
            engine_connected = hb is not None
        except Exception:
            pass

    return {
        "engine_connected": engine_connected,
        "active_sessions": len(active),
        "total_sessions": mgr.total_sessions,
        "total_strategies": mgr.total_sessions,
        "sessions": [
            SessionStatusResponse(
                session_id=s.session_id,
                strategy_id=s.strategy_id,
                state=s.state.value,
                symbols=s.symbols,
                broker=s.broker,
            ).model_dump()
            for s in active
        ],
        "subscriptions": [],
        "conflicts": [],
    }
