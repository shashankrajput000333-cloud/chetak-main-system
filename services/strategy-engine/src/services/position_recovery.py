"""Position recovery service — restores positions from Redis snapshots on restart.

Extracted from StrategyExecutionEngine._recover_positions().
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from chetak_config_common.logging import get_logger

if TYPE_CHECKING:
    from chetak_infra_common import RedisManager

    from ..positions.position_manager import PositionManager

logger = get_logger(__name__)


class PositionRecoveryService:
    """Recovers position state from Redis snapshots on engine restart.

    All dict parameters are references to the same objects owned by the engine.
    """

    def __init__(
        self,
        *,
        position_managers: dict[str, PositionManager],
        redis_manager: RedisManager,
    ) -> None:
        self._position_managers = position_managers
        self._redis_manager = redis_manager

    async def recover(self) -> None:
        """Recover position state from Redis snapshots.

        Snapshot v1 (metadata only) logs a warning.
        Snapshot v2 (full position detail) restores positions into PositionManagers.
        """
        try:
            redis = await self._redis_manager.get(5, decode_responses=False)
            raw = await redis.get("engine:positions:snapshot")
            if raw is None:
                logger.info("No position snapshot found -- starting fresh")
                return

            import datetime as _dt

            import orjson

            snapshot = orjson.loads(raw)
            version = snapshot.get("version", 1)

            # ── Freshness check: reject snapshots from a previous trading day ──
            snap_ts = snapshot.get("timestamp")
            if snap_ts and isinstance(snap_ts, (int, float)):
                snap_date = _dt.datetime.fromtimestamp(
                    snap_ts / 1000 if snap_ts > 1e12 else snap_ts,
                    tz=_dt.timezone(_dt.timedelta(hours=5, minutes=30)),
                ).date()
                today = _dt.datetime.now(
                    tz=_dt.timezone(_dt.timedelta(hours=5, minutes=30)),
                ).date()
                if snap_date < today:
                    logger.warning(
                        "STALE position snapshot from %s (today=%s) — skipping restore. "
                        "Manual reconciliation with broker recommended.",
                        snap_date.isoformat(), today.isoformat(),
                    )
                    return

            if version < 2:
                strategies = snapshot.get("strategies", [])
                has_positions = any(
                    s.get("positions", 0) > 0 for s in strategies
                    if s.get("strategy_id", "") in self._position_managers
                )
                if has_positions:
                    logger.warning(
                        "v1 snapshot detected — cannot restore positions (metadata only). "
                        "Manual reconciliation with broker recommended."
                    )
                else:
                    logger.info("Position recovery: no open positions from previous session")
                return

            total_restored = 0
            for strategy_data in snapshot.get("strategies", []):
                sid = strategy_data.get("strategy_id", "")
                pm = self._position_managers.get(sid)
                if pm is None:
                    continue
                positions = strategy_data.get("positions", [])
                if not positions:
                    continue
                count = pm.restore_positions(positions)
                total_restored += count
                # Restore daily realized PnL so daily loss limits survive restarts
                daily_rpnl = strategy_data.get("daily_realized_pnl")
                if daily_rpnl is not None:
                    from decimal import Decimal
                    pm._daily_realized_pnl = Decimal(str(daily_rpnl))
                elif count > 0:
                    logger.warning(
                        "Position recovery: daily_realized_pnl MISSING from snapshot for strategy=%s "
                        "(defaulting to 0 — daily loss limits may be inaccurate until next PnL event)",
                        sid,
                    )
                logger.info("Positions restored: strategy=%s count=%d", sid, count)

            if total_restored > 0:
                logger.warning(
                    "POSITION RECOVERY: %d positions restored from snapshot. "
                    "Reconciliation with broker recommended.",
                    total_restored,
                )
            else:
                logger.info("Position recovery: no open positions from previous session")
        except Exception:
            logger.exception("Position recovery failed -- starting with empty positions")
