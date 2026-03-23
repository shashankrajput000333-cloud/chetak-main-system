"""Test /risk/metrics aggregate endpoint."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.services.impl.risk_service import RiskServiceImpl


@pytest.mark.asyncio
async def test_risk_metrics_returns_all_fields():
    reader = AsyncMock()

    async def mock_get(db: int, key: str) -> str | None:
        data: dict[tuple[int, str], str] = {
            (2, "engine:daily_pnl"): "-1500.0",
            (2, "engine:regime"): '{"regime":"normal","confidence":0.85,"hurst":0.55,"updated_at":"2026-03-24"}',
            (2, "sentinel:otr"): '{"ratio":12.5,"orders":25,"trades":2}',
        }
        return data.get((db, key))

    reader.get = AsyncMock(side_effect=mock_get)

    gateway = MagicMock()
    gateway.kill_switch = MagicMock(is_active=False)

    svc = RiskServiceImpl(oms_gateway=gateway, redis_reader=reader)
    result = await svc.get_risk_metrics()

    assert result["daily_pnl"] == -1500.0
    assert result["regime"] == "normal"
    assert result["regime_confidence"] == 0.85
    assert result["hurst"] == 0.55
    assert result["otr"]["ratio"] == 12.5
    assert result["otr"]["status"] == "ok"
    assert result["kill_switch_active"] is False


@pytest.mark.asyncio
async def test_risk_metrics_no_redis():
    svc = RiskServiceImpl(
        oms_gateway=MagicMock(kill_switch=MagicMock(is_active=True)),
        redis_reader=None,
    )
    result = await svc.get_risk_metrics()
    assert result["daily_pnl"] == 0.0
    assert result["regime"] == "unknown"
    assert result["kill_switch_active"] is True


@pytest.mark.asyncio
async def test_risk_metrics_no_gateway():
    reader = AsyncMock()
    reader.get = AsyncMock(return_value=None)
    svc = RiskServiceImpl(oms_gateway=None, redis_reader=reader)
    result = await svc.get_risk_metrics()
    assert result["kill_switch_active"] is False


@pytest.mark.asyncio
async def test_risk_metrics_malformed_daily_pnl():
    """Non-numeric daily_pnl in Redis should default to 0.0."""
    reader = AsyncMock()

    async def mock_get(db: int, key: str) -> str | None:
        if db == 2 and key == "engine:daily_pnl":
            return "not-a-number"
        return None

    reader.get = AsyncMock(side_effect=mock_get)

    svc = RiskServiceImpl(oms_gateway=None, redis_reader=reader)
    result = await svc.get_risk_metrics()
    assert result["daily_pnl"] == 0.0


@pytest.mark.asyncio
async def test_risk_metrics_gateway_without_kill_switch():
    """Gateway with no kill_switch attribute should report ks_active=False."""
    reader = AsyncMock()
    reader.get = AsyncMock(return_value=None)

    gateway = MagicMock(spec=[])  # empty spec = no attributes
    svc = RiskServiceImpl(oms_gateway=gateway, redis_reader=reader)
    result = await svc.get_risk_metrics()
    assert result["kill_switch_active"] is False
