"""Tests for DailyLossGuard adaptive risk multiplier integration.

Verifies that DailyLossGuard reads autonomous:risk:multipliers from
Redis DB 5 and scales the daily loss limit accordingly.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import orjson
import pytest

from src.oms.guards.daily_loss_guard import DailyLossGuard


def _make_redis_manager(
    daily_pnl: str | None = "-30000",
    multiplier_data: dict | None = None,
) -> MagicMock:
    """Create mock RedisManager with DB 2 (P&L) and DB 5 (multipliers)."""
    redis2 = AsyncMock()
    redis2.get = AsyncMock(return_value=daily_pnl)

    redis5 = AsyncMock()
    if multiplier_data is not None:
        redis5.get = AsyncMock(return_value=orjson.dumps(multiplier_data))
    else:
        redis5.get = AsyncMock(return_value=None)

    async def get_db(db: int, **kwargs):
        if db == 2:
            return redis2
        if db == 5:
            return redis5
        return AsyncMock()

    manager = MagicMock()
    manager.get = AsyncMock(side_effect=get_db)
    return manager


class TestDailyLossGuardAdaptive:
    @pytest.mark.asyncio
    async def test_multiplier_scales_limit(self) -> None:
        """Multiplier 0.5 → effective limit is halved → rejects sooner."""
        guard = DailyLossGuard(daily_loss_limit=50_000.0)
        rm = _make_redis_manager(
            daily_pnl="-30000",  # -30K loss
            multiplier_data={"daily_loss_limit": 0.5},  # effective: 25K
        )
        request = MagicMock(algo_id="TEST", symbol="NSE:RELIANCE")

        result = await guard.check(request, rm)
        # -30K < -25K effective limit → should reject
        assert result is not None

    @pytest.mark.asyncio
    async def test_multiplier_1_uses_full_limit(self) -> None:
        """Multiplier 1.0 → effective limit unchanged → allows."""
        guard = DailyLossGuard(daily_loss_limit=50_000.0)
        rm = _make_redis_manager(
            daily_pnl="-30000",  # -30K loss
            multiplier_data={"daily_loss_limit": 1.0},  # effective: 50K
        )
        request = MagicMock(algo_id="TEST", symbol="NSE:RELIANCE")

        result = await guard.check(request, rm)
        # -30K > -50K → should allow
        assert result is None

    @pytest.mark.asyncio
    async def test_missing_key_uses_default_limit(self) -> None:
        """No autonomous:risk:multipliers key → multiplier 1.0 (fail-open)."""
        guard = DailyLossGuard(daily_loss_limit=50_000.0)
        rm = _make_redis_manager(
            daily_pnl="-30000",
            multiplier_data=None,  # No key
        )
        request = MagicMock(algo_id="TEST", symbol="NSE:RELIANCE")

        result = await guard.check(request, rm)
        # -30K > -50K default → should allow
        assert result is None

    @pytest.mark.asyncio
    async def test_redis_error_uses_default_limit(self) -> None:
        """Redis error reading multiplier → fail-open with default limit."""
        guard = DailyLossGuard(daily_loss_limit=50_000.0)

        redis2 = AsyncMock()
        redis2.get = AsyncMock(return_value="-30000")

        redis5 = AsyncMock()
        redis5.get = AsyncMock(side_effect=ConnectionError("Redis down"))

        async def get_db(db: int, **kwargs):
            if db == 2:
                return redis2
            if db == 5:
                return redis5
            return AsyncMock()

        rm = MagicMock()
        rm.get = AsyncMock(side_effect=get_db)
        request = MagicMock(algo_id="TEST", symbol="NSE:RELIANCE")

        result = await guard.check(request, rm)
        # -30K > -50K default → should allow despite Redis error
        assert result is None

    @pytest.mark.asyncio
    async def test_multiplier_clamped_above_zero(self) -> None:
        """Multiplier 0 or negative → clamped to 0.01."""
        guard = DailyLossGuard(daily_loss_limit=50_000.0)
        rm = _make_redis_manager(
            daily_pnl="-100",  # tiny loss
            multiplier_data={"daily_loss_limit": 0.0},  # would be 0 → clamped to 0.01
        )
        request = MagicMock(algo_id="TEST", symbol="NSE:RELIANCE")

        # Effective limit = 50_000 * 0.01 = 500. Loss -100 < 500 → allow
        result = await guard.check(request, rm)
        assert result is None

    @pytest.mark.asyncio
    async def test_multiplier_clamped_at_one(self) -> None:
        """Multiplier > 1.0 → clamped to 1.0 (never exceed base limit)."""
        guard = DailyLossGuard(daily_loss_limit=50_000.0)
        rm = _make_redis_manager(
            daily_pnl="-60000",  # -60K loss
            multiplier_data={"daily_loss_limit": 2.0},  # clamped to 1.0
        )
        request = MagicMock(algo_id="TEST", symbol="NSE:RELIANCE")

        # Effective limit = 50K (clamped). -60K < -50K → reject
        result = await guard.check(request, rm)
        assert result is not None
