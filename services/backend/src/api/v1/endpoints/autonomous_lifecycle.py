"""Autonomous lifecycle management API endpoints.

Reads state from Redis keys published by strategy-engine managers.
"""
from __future__ import annotations

import logging

import orjson
from fastapi import APIRouter, Request

from chetak_config_common.clock import now_ms

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Helpers ─────────────────────────────────────────────────────────


async def _get_redis(request: Request, db: int):
    """Get Redis connection for specified DB via app-level RedisManager."""
    manager = getattr(request.app.state, "redis_manager", None)
    if manager is None:
        return None
    try:
        return await manager.get(db)
    except Exception:
        logger.warning("Redis DB %d unavailable", db, exc_info=True)
        return None


# ── Endpoints ───────────────────────────────────────────────────────


@router.get("/lifecycle/decisions")
async def get_decisions(request: Request):
    """Get all autonomous manager states."""
    redis = await _get_redis(request, 3)
    states: list[dict] = []
    if redis is None:
        return {"managers": states}
    try:
        async for key in redis.scan_iter("autonomous:state:*"):
            raw = await redis.get(key)
            if raw:
                states.append(orjson.loads(raw))
    except Exception:
        logger.warning("Failed to read autonomous states", exc_info=True)
    return {"managers": states}


@router.get("/lifecycle/risk-regime")
async def get_risk_regime(request: Request):
    """Get current risk regime and multipliers."""
    redis = await _get_redis(request, 5)
    if redis is None:
        return {
            "regime": "normal",
            "multipliers": {
                "position_size": 1.0,
                "daily_loss_limit": 1.0,
                "sector_cap": 0.30,
                "kelly_fraction": 1.0,
            },
            "vol": 0.0,
            "stale": True,
        }
    try:
        raw = await redis.get("autonomous:risk:multipliers")
    except Exception:
        logger.warning("Failed to read risk multipliers", exc_info=True)
        raw = None
    if not raw:
        return {
            "regime": "normal",
            "multipliers": {
                "position_size": 1.0,
                "daily_loss_limit": 1.0,
                "sector_cap": 0.30,
                "kelly_fraction": 1.0,
            },
            "vol": 0.0,
            "stale": True,
        }
    data = orjson.loads(raw)
    data["stale"] = False
    return data


@router.get("/lifecycle/health-summary")
async def get_health_summary(request: Request):
    """Get per-strategy health states."""
    redis = await _get_redis(request, 3)
    strategies: list[dict] = []
    if redis is None:
        return {"strategies": strategies}
    try:
        async for key in redis.scan_iter("autonomous:state:strategy_health:*"):
            raw = await redis.get(key)
            if raw:
                strategies.append(orjson.loads(raw))
    except Exception:
        logger.warning("Failed to read health summary", exc_info=True)
    return {"strategies": strategies}


@router.get("/lifecycle/timeline")
async def get_timeline(request: Request, limit: int = 50):
    """Get recent autonomous decisions across all managers.

    Reads from Redis state keys (each contains recent history).
    Full audit trail is in DB autonomous_transitions table.
    """
    redis = await _get_redis(request, 3)
    all_records: list[dict] = []
    if redis is None:
        return {"timeline": all_records}
    try:
        async for key in redis.scan_iter("autonomous:state:*"):
            raw = await redis.get(key)
            if raw:
                data = orjson.loads(raw)
                history = data.get("history", [])
                all_records.extend(history)
    except Exception:
        logger.warning("Failed to read timeline", exc_info=True)
    # Sort by timestamp descending
    all_records.sort(key=lambda r: r.get("timestamp_ms", 0), reverse=True)
    return {"timeline": all_records[:limit]}


@router.get("/lifecycle/universe")
async def get_universe(request: Request):
    """Get symbol universe state."""
    redis = await _get_redis(request, 3)
    if redis is None:
        return {
            "active": [],
            "pending_add": [],
            "pending_remove": [],
            "count": 0,
        }
    try:
        current_raw = await redis.smembers("autonomous:universe:current")
        pending_raw = await redis.get("autonomous:universe:pending")
    except Exception:
        logger.warning("Failed to read universe", exc_info=True)
        return {
            "active": [],
            "pending_add": [],
            "pending_remove": [],
            "count": 0,
        }

    current = sorted(current_raw) if current_raw else []
    pending = orjson.loads(pending_raw) if pending_raw else {}

    return {
        "active": current,
        "pending_add": pending.get("symbols_to_add", []),
        "pending_remove": pending.get("symbols_to_remove", []),
        "count": len(current),
    }


@router.post("/lifecycle/override")
async def create_override(
    request: Request,
    manager: str,
    entity_id: str,
    action: str,
):
    """Manual override -- force a transition on an autonomous manager.

    This writes an override command to Redis. The engine reads and applies it.
    """
    redis = await _get_redis(request, 3)
    if redis is None:
        return {"status": "redis_unavailable", "manager": manager, "entity_id": entity_id}
    try:
        override = orjson.dumps({
            "manager": manager,
            "entity_id": entity_id,
            "action": action,
            "overridden_by": "api",
            "timestamp_ms": now_ms(),
        })
        await redis.set(
            f"autonomous:override:{manager}:{entity_id}",
            override,
            ex=86400,  # 24h TTL
        )
    except Exception:
        logger.warning("Failed to write override", exc_info=True)
        return {"status": "error", "manager": manager, "entity_id": entity_id}
    return {"status": "override_queued", "manager": manager, "entity_id": entity_id}


@router.get("/lifecycle/overrides")
async def get_overrides(request: Request):
    """Get active manual overrides."""
    redis = await _get_redis(request, 3)
    overrides: list[dict] = []
    if redis is None:
        return {"overrides": overrides}
    try:
        async for key in redis.scan_iter("autonomous:override:*"):
            raw = await redis.get(key)
            if raw:
                overrides.append(orjson.loads(raw))
    except Exception:
        logger.warning("Failed to read overrides", exc_info=True)
    return {"overrides": overrides}
