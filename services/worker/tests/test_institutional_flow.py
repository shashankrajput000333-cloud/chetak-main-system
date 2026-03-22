"""Tests for institutional flow data collection.

QCLAW: Q-Worker layer test.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest


@pytest.mark.asyncio()
async def test_collect_returns_no_data_when_nse_unavailable() -> None:
    """When NSE API is unreachable, task reports no_data."""
    from src.tasks.institutional_flow_tasks import _async_collect_fii_dii

    # Mock httpx to simulate NSE being unreachable (no network in test env)
    with patch("httpx.AsyncClient") as mock_client:
        mock_client.return_value.__aenter__ = AsyncMock(side_effect=Exception("network"))
        mock_client.return_value.__aexit__ = AsyncMock(return_value=False)
        result = await _async_collect_fii_dii()
    assert result["status"] == "no_data"


@pytest.mark.asyncio()
async def test_persist_flow_writes_both_categories() -> None:
    """Should write FII and DII rows to DB."""
    from datetime import date

    from src.tasks.institutional_flow_tasks import _persist_flow

    mock_conn = AsyncMock()
    mock_conn.execute = AsyncMock()
    mock_conn.close = AsyncMock()

    with patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn):
        await _persist_flow(
            "postgresql://fake/db",
            date(2026, 3, 19),
            {"fii_buy": 5000, "fii_sell": 3000, "fii_net": 2000,
             "dii_buy": 4000, "dii_sell": 4500, "dii_net": -500},
        )

    # Should have 2 execute calls (FII + DII)
    assert mock_conn.execute.call_count == 2


@pytest.mark.asyncio()
async def test_get_latest_flow_reads_db() -> None:
    """Should read latest flow from DB."""
    from src.tasks.institutional_flow_tasks import get_latest_flow

    mock_conn = AsyncMock()
    mock_conn.fetch = AsyncMock(return_value=[
        {"category": "FII", "net_value": 2000.0},
        {"category": "DII", "net_value": -500.0},
    ])
    mock_conn.close = AsyncMock()

    with patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn):
        result = await get_latest_flow("postgresql://fake/db")

    assert result["fii_net_value"] == 2000.0
    assert result["dii_net_value"] == -500.0
