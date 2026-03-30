"""Autonomous lifecycle management API endpoints.

Reads state from Redis keys published by strategy-engine managers.
"""
from __future__ import annotations

import logging

import orjson
from fastapi import APIRouter, Depends

from chetak_config_common.clock import now_ms

from ....services.base import RedisReader, RedisWriter
from ...deps import get_redis_reader, get_redis_writer

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Endpoints ───────────────────────────────────────────────────────


@router.get("/lifecycle/decisions")
async def get_decisions(
    redis_reader: RedisReader | None = Depends(get_redis_reader),
):
    """Get all autonomous manager states."""
    states: list[dict] = []
    if redis_reader is None:
        return {"managers": states}
    try:
        keys = await redis_reader.scan_keys(3, "autonomous:state:*")
        for key in keys:
            raw = await redis_reader.get(3, key)
            if raw:
                states.append(orjson.loads(raw))
    except Exception:
        logger.warning("Failed to read autonomous states", exc_info=True)
    return {"managers": states}


@router.get("/lifecycle/risk-regime")
async def get_risk_regime(
    redis_reader: RedisReader | None = Depends(get_redis_reader),
):
    """Get current risk regime and multipliers."""
    _defaults = {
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
    if redis_reader is None:
        return _defaults
    try:
        # FIX: Try engine's LIVE regime first (DB 2, updated every tick during market).
        # Falls back to autonomous risk multipliers (DB 5, written by worker tasks).
        # Was only reading DB 5 which is stale outside nightly pipeline runs.
        live_regime = await redis_reader.get(2, "engine:regime")
        if live_regime:
            regime_data = orjson.loads(live_regime)
            return {
                "regime": regime_data.get("regime", regime_data.get("label", "normal")),
                "multipliers": _defaults["multipliers"],
                "vol": regime_data.get("volatility", regime_data.get("vol", 0.0)),
                "stale": False,
            }

        raw = await redis_reader.get(5, "autonomous:risk:multipliers")
    except Exception:
        logger.warning("Failed to read risk regime", exc_info=True)
        raw = None
    if not raw:
        return _defaults
    data = orjson.loads(raw)
    data["stale"] = False
    return data


@router.get("/lifecycle/health-summary")
async def get_health_summary(
    redis_reader: RedisReader | None = Depends(get_redis_reader),
):
    """Get per-strategy health states."""
    strategies: list[dict] = []
    if redis_reader is None:
        return {"strategies": strategies}
    try:
        keys = await redis_reader.scan_keys(3, "autonomous:state:strategy_health:*")
        for key in keys:
            raw = await redis_reader.get(3, key)
            if raw:
                strategies.append(orjson.loads(raw))
    except Exception:
        logger.warning("Failed to read health summary", exc_info=True)
    return {"strategies": strategies}


@router.get("/lifecycle/timeline")
async def get_timeline(
    limit: int = 50,
    redis_reader: RedisReader | None = Depends(get_redis_reader),
):
    """Get recent autonomous decisions across all managers.

    Reads from Redis state keys (each contains recent history).
    Full audit trail is in DB autonomous_transitions table.
    """
    all_records: list[dict] = []
    if redis_reader is None:
        return {"timeline": all_records}
    try:
        keys = await redis_reader.scan_keys(3, "autonomous:state:*")
        for key in keys:
            raw = await redis_reader.get(3, key)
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
async def get_universe(
    redis_reader: RedisReader | None = Depends(get_redis_reader),
):
    """Get symbol universe state."""
    _empty = {
        "active": [],
        "pending_add": [],
        "pending_remove": [],
        "count": 0,
    }
    if redis_reader is None:
        return _empty
    try:
        current = await redis_reader.smembers(3, "autonomous:universe:current")
        pending_raw = await redis_reader.get(3, "autonomous:universe:pending")
    except Exception:
        logger.warning("Failed to read universe", exc_info=True)
        return _empty

    pending = orjson.loads(pending_raw) if pending_raw else {}

    return {
        "active": sorted(current),
        "pending_add": pending.get("symbols_to_add", []),
        "pending_remove": pending.get("symbols_to_remove", []),
        "count": len(current),
    }


@router.post("/lifecycle/override")
async def create_override(
    manager: str,
    entity_id: str,
    action: str,
    redis_writer: RedisWriter | None = Depends(get_redis_writer),
):
    """Manual override -- force a transition on an autonomous manager.

    This writes an override command to Redis. The engine reads and applies it.
    """
    if redis_writer is None:
        return {"status": "redis_unavailable", "manager": manager, "entity_id": entity_id}
    try:
        override = orjson.dumps({
            "manager": manager,
            "entity_id": entity_id,
            "action": action,
            "overridden_by": "api",
            "timestamp_ms": now_ms(),
        }).decode()
        await redis_writer.set(
            3,
            f"autonomous:override:{manager}:{entity_id}",
            override,
            ttl=86400,  # 24h TTL
        )
    except Exception:
        logger.warning("Failed to write override", exc_info=True)
        return {"status": "error", "manager": manager, "entity_id": entity_id}
    return {"status": "override_queued", "manager": manager, "entity_id": entity_id}


@router.get("/lifecycle/overrides")
async def get_overrides(
    redis_reader: RedisReader | None = Depends(get_redis_reader),
):
    """Get active manual overrides."""
    overrides: list[dict] = []
    if redis_reader is None:
        return {"overrides": overrides}
    try:
        keys = await redis_reader.scan_keys(3, "autonomous:override:*")
        for key in keys:
            raw = await redis_reader.get(3, key)
            if raw:
                overrides.append(orjson.loads(raw))
    except Exception:
        logger.warning("Failed to read overrides", exc_info=True)
    return {"overrides": overrides}
