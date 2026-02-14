"""Orchestrator endpoints -- deploy/undeploy/pause strategies."""
from __future__ import annotations
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from typing import Any
from ....core.auth import require_roles, verify_trading_pin
from ....core.rate_limit import rate_limiter
from ....notifications.in_app_notifier import in_app_notifier

router = APIRouter()
deploy_limiter = rate_limiter.dependency("orchestrator_deploy", max_requests=10, window_seconds=60)
undeploy_limiter = rate_limiter.dependency("orchestrator_undeploy", max_requests=10, window_seconds=60)
pause_limiter = rate_limiter.dependency("orchestrator_pause", max_requests=30, window_seconds=60)
resume_limiter = rate_limiter.dependency("orchestrator_resume", max_requests=30, window_seconds=60)


class DeployRequest(BaseModel):
    strategy_id: str
    params: dict[str, Any] = {}


class DeployResponse(BaseModel):
    session_id: str
    status: str
    message: str = ""


@router.post("/deploy", response_model=DeployResponse)
async def deploy_strategy(
    request: Request,
    req: DeployRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(verify_trading_pin),
    ___: None = Depends(deploy_limiter),
):
    # TODO: Delegate to Orchestrator strategy_manager
    session_id = str(uuid4())
    await in_app_notifier.broadcast_channel(
        "strategy_status",
        {
            "type": "strategy_status",
            "schema_version": "1.1",
            "request_id": request.headers.get("X-Request-ID", str(uuid4())),
            "ts_ms": int(time.time() * 1000),
            "strategy_id": req.strategy_id,
            "session_id": session_id,
            "state": "deploying",
        },
    )
    return DeployResponse(session_id=session_id, status="deploying", message="Strategy deployment queued")


@router.post("/undeploy")
async def undeploy_strategy(
    request: Request,
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(verify_trading_pin),
    ___: None = Depends(undeploy_limiter),
):
    await in_app_notifier.broadcast_channel(
        "strategy_status",
        {
            "type": "strategy_status",
            "schema_version": "1.1",
            "request_id": request.headers.get("X-Request-ID", str(uuid4())),
            "ts_ms": int(time.time() * 1000),
            "strategy_id": strategy_id,
            "state": "stopping",
        },
    )
    return {"status": "stopping", "strategy_id": strategy_id}


@router.post("/pause")
async def pause_strategy(
    request: Request,
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(pause_limiter),
):
    await in_app_notifier.broadcast_channel(
        "strategy_status",
        {
            "type": "strategy_status",
            "schema_version": "1.1",
            "request_id": request.headers.get("X-Request-ID", str(uuid4())),
            "ts_ms": int(time.time() * 1000),
            "strategy_id": strategy_id,
            "state": "paused",
        },
    )
    return {"status": "paused", "strategy_id": strategy_id}


@router.post("/resume")
async def resume_strategy(
    request: Request,
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(resume_limiter),
):
    await in_app_notifier.broadcast_channel(
        "strategy_status",
        {
            "type": "strategy_status",
            "schema_version": "1.1",
            "request_id": request.headers.get("X-Request-ID", str(uuid4())),
            "ts_ms": int(time.time() * 1000),
            "strategy_id": strategy_id,
            "state": "active",
        },
    )
    return {"status": "active", "strategy_id": strategy_id}


@router.get("/status")
async def orchestrator_status(_: dict = Depends(require_roles("admin", "trader", "viewer"))):
    return {"active_sessions": 0, "total_strategies": 0}
