from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from typing import Any

import orjson

from src.protocols import Event, StateStore

logger = logging.getLogger(__name__)


class RedisWatcher:
    """Polls Redis keys for regime, ML pipeline, drift, positions, and sector changes."""

    def __init__(
        self,
        redis_url: str,
        state: StateStore,
        poll_interval: float = 5.0,
    ) -> None:
        self._url = redis_url
        self._state = state
        self._poll_interval = poll_interval
        self._task: asyncio.Task[None] | None = None
        self._r2: Any = None  # persistent connection — DB 2 (sessions/engine/ML)
        self._r5: Any = None  # persistent connection — DB 5 (OMS)

    async def start(self, queue: asyncio.Queue[Event]) -> None:
        import redis.asyncio as aioredis

        self._r2 = aioredis.from_url(self._url, db=2, decode_responses=True)
        self._r5 = aioredis.from_url(self._url, db=5, decode_responses=True)
        self._task = asyncio.create_task(
            self._poll_loop(queue), name="redis-watcher"
        )
        logger.info("Redis watcher started (interval=%.0fs)", self._poll_interval)

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        for conn in (self._r2, self._r5):
            if conn is not None:
                try:
                    await conn.aclose()
                except Exception:
                    pass
        self._r2 = self._r5 = None
        logger.info("Redis watcher stopped")

    async def _poll_loop(self, queue: asyncio.Queue[Event]) -> None:
        while True:
            try:
                # DB 2: regime, sectors, ML pipeline/drift/inferences
                await self._check_regimes(self._r2, queue)
                await self._check_sectors(self._r2, queue)
                await self._check_ml_pipeline(self._r2, queue)
                await self._check_ml_drift(self._r2, queue)
                await self._check_inferences(self._r2, queue)
                # DB 5: position snapshots
                await self._check_positions(self._r5, queue)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("Redis watcher poll failed", exc_info=True)

            await asyncio.sleep(self._poll_interval)

    # -- Regime state -------------------------------------------------------

    async def _check_regimes(
        self, r: Any, queue: asyncio.Queue[Event]
    ) -> None:
        cursor: str | int = "0"
        while True:
            cursor, keys = await r.scan(cursor=cursor, match="regime:state:*", count=100)
            for key in keys:
                raw = await r.get(key)
                if raw is None:
                    continue
                try:
                    data = orjson.loads(raw)
                except Exception:
                    continue
                symbol = key.replace("regime:state:", "")
                new_regime = data.get("regime", "unknown")
                state_key = f"regime:{symbol}"
                old_regime = await self._state.get(state_key)
                if old_regime is not None and old_regime != new_regime:
                    event: Event = {
                        "type": "regime_change",
                        "tier": "",
                        "timestamp": time.time(),
                        "data": {
                            "symbol": symbol,
                            "old": old_regime,
                            "new": new_regime,
                            "confidence": data.get("confidence", 0),
                            "hurst": data.get("hurst", 0.5),
                        },
                    }
                    await queue.put(event)
                await self._state.set(state_key, new_regime)
            if str(cursor) == "0":
                break

    # -- ML pipeline status -------------------------------------------------

    async def _check_ml_pipeline(
        self, r: Any, queue: asyncio.Queue[Event]
    ) -> None:
        raw = await r.get("ml:pipeline:status")
        if raw is None:
            return
        try:
            data = orjson.loads(raw)
        except Exception:
            return

        # Detect champion model change (nested: model_server.champion.name)
        model_server = data.get("model_server", {})
        champion_info = model_server.get("champion", {}) if isinstance(model_server, dict) else {}
        champion_name = champion_info.get("name", "") if isinstance(champion_info, dict) else ""
        champion_ver = champion_info.get("version", "") if isinstance(champion_info, dict) else ""
        champion = f"{champion_name}:{champion_ver}" if champion_name else ""
        prev_champion = await self._state.get("ml:champion")
        if prev_champion is not None and prev_champion != champion and champion:
            event: Event = {
                "type": "ml_model_swap",
                "tier": "",
                "timestamp": time.time(),
                "data": {"old": prev_champion, "new": champion},
            }
            await queue.put(event)
        if champion:
            await self._state.set("ml:champion", champion)

        # Detect penalty threshold crossing
        penalty = data.get("penalty", 1.0)
        prev_penalty_str = await self._state.get("ml:penalty")
        if prev_penalty_str is not None:
            prev_penalty = float(prev_penalty_str)
            if prev_penalty >= 0.5 and penalty < 0.5:
                await queue.put({
                    "type": "ml_penalty_crossing",
                    "tier": "",
                    "timestamp": time.time(),
                    "data": {"old": prev_penalty, "new": penalty},
                })
            elif prev_penalty < 0.5 and penalty >= 0.5:
                await queue.put({
                    "type": "ml_penalty_recovery",
                    "tier": "",
                    "timestamp": time.time(),
                    "data": {"old": prev_penalty, "new": penalty},
                })
        await self._state.set("ml:penalty", str(penalty))

        # Detect any change via hash
        content_hash = hashlib.md5(
            orjson.dumps(data, option=orjson.OPT_SORT_KEYS)
        ).hexdigest()
        prev_hash = await self._state.get("ml:pipeline:hash")
        if prev_hash is not None and prev_hash != content_hash:
            await queue.put({
                "type": "ml_pipeline",
                "tier": "",
                "timestamp": time.time(),
                "data": data,
            })
        await self._state.set("ml:pipeline:hash", content_hash)

    # -- ML drift -----------------------------------------------------------

    async def _check_ml_drift(
        self, r: Any, queue: asyncio.Queue[Event]
    ) -> None:
        raw = await r.get("ml:drift:__global__")
        if raw is None:
            return
        try:
            data = orjson.loads(raw)
        except Exception:
            return

        severities = data.get("feature_severities", {})
        sev_hash = hashlib.md5(
            orjson.dumps(severities, option=orjson.OPT_SORT_KEYS)
        ).hexdigest()
        prev_hash = await self._state.get("ml:drift:hash")
        if prev_hash is not None and prev_hash != sev_hash:
            await queue.put({
                "type": "ml_drift",
                "tier": "",
                "timestamp": time.time(),
                "data": data,
            })
        await self._state.set("ml:drift:hash", sev_hash)

    # -- ML inferences ------------------------------------------------------

    async def _check_inferences(
        self, r: Any, queue: asyncio.Queue[Event]
    ) -> None:
        cursor: str | int = "0"
        while True:
            cursor, keys = await r.scan(cursor=cursor, match="ml:inferences:*", count=100)
            for key in keys:
                raw = await r.lindex(key, 0)
                if raw is None:
                    continue
                try:
                    data = orjson.loads(raw)
                except Exception:
                    continue
                strategy = key.replace("ml:inferences:", "")
                ts_str = str(data.get("timestamp", ""))
                state_key = f"ml:inf:{strategy}"
                prev_ts = await self._state.get(state_key)
                if prev_ts is not None and prev_ts != ts_str:
                    await queue.put({
                        "type": "ml_decision",
                        "tier": "",
                        "timestamp": time.time(),
                        "data": {**data, "strategy_id": strategy},
                    })
                    regime_penalty = data.get("regime_penalty", 1.0)
                    if isinstance(regime_penalty, (int, float)) and regime_penalty < 0.75:
                        await queue.put({
                            "type": "regime_affinity",
                            "tier": "",
                            "timestamp": time.time(),
                            "data": {
                                "strategy_id": strategy,
                                "regime_penalty": regime_penalty,
                            },
                        })
                await self._state.set(state_key, ts_str)
            if str(cursor) == "0":
                break

    # -- Position snapshot (DB 5) -------------------------------------------

    async def _check_positions(
        self, r: Any, queue: asyncio.Queue[Event]
    ) -> None:
        raw = await r.get("engine:positions:snapshot")
        if raw is None:
            return
        try:
            data = orjson.loads(raw)
        except Exception:
            return
        content_hash = hashlib.md5(
            orjson.dumps(data, option=orjson.OPT_SORT_KEYS)
        ).hexdigest()
        prev_hash = await self._state.get("positions:hash")
        if prev_hash is not None and prev_hash != content_hash:
            await queue.put({
                "type": "position_snapshot",
                "tier": "",
                "timestamp": time.time(),
                "data": data,
            })
        await self._state.set("positions:hash", content_hash)

    # -- Sector phases ------------------------------------------------------

    async def _check_sectors(
        self, r: Any, queue: asyncio.Queue[Event]
    ) -> None:
        cursor: str | int = "0"
        while True:
            cursor, keys = await r.scan(cursor=cursor, match="regime:sector:*", count=100)
            for key in keys:
                raw = await r.get(key)
                if raw is None:
                    continue
                try:
                    data = orjson.loads(raw)
                except Exception:
                    continue
                sector = key.replace("regime:sector:", "")
                phase = data.get("phase", "unknown")
                state_key = f"sector:{sector}"
                prev_phase = await self._state.get(state_key)
                if prev_phase is not None and prev_phase != phase:
                    await queue.put({
                        "type": "sector_phase",
                        "tier": "",
                        "timestamp": time.time(),
                        "data": {"sector": sector, "old": prev_phase, "new": phase},
                    })
                await self._state.set(state_key, phase)
            if str(cursor) == "0":
                break
