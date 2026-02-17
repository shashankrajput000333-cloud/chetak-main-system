"""Tests for compliance report generator task."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.fixture
def mock_pool():
    """Create a mock asyncpg pool with compliance data."""
    conn = AsyncMock()

    conn.fetch.side_effect = [
        # otr_rows
        [
            {"algo_id": "ALGO_EMA_1", "order_count": 120, "trade_count": 45},
            {"algo_id": "ALGO_RSI_2", "order_count": 80, "trade_count": 30},
        ],
        # risk_events
        [
            {"action": "risk_daily_loss", "details": "Daily loss limit hit", "ts": "2026-02-17 14:30:00"},
        ],
        # kill_switch_events
        [],
    ]

    conn.fetchrow.side_effect = [
        # quality_row
        {"total_orders": 200, "rejected": 5, "cancelled": 15, "filled": 170, "errors": 2},
        # slippage_row
        {"avg_slippage": 0.45, "max_slippage": 3.20, "fill_count": 170},
    ]

    pool = AsyncMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    pool.close = AsyncMock()
    return pool


@patch("src.tasks.compliance_report._dispatch_all_channels")
@patch("src.tasks.compliance_report.create_worker_pool")
def test_generate_compliance_report(mock_create_pool, mock_dispatch, mock_pool):
    """Test compliance report generation and dispatch."""
    mock_create_pool.return_value = mock_pool

    from src.tasks.compliance_report import generate_compliance_report

    result = generate_compliance_report(period_days=7)

    assert result["status"] == "sent"
    report = result["report"]
    assert report["period_days"] == 7
    assert len(report["otr_summary"]) == 2
    assert report["otr_summary"][0]["algo_id"] == "ALGO_EMA_1"
    assert report["otr_summary"][0]["otr"] == 2.67
    assert report["order_quality"]["fill_rate_pct"] == 85.0
    mock_dispatch.assert_called_once()


@patch("src.tasks.compliance_report._dispatch_all_channels")
@patch("src.tasks.compliance_report.create_worker_pool")
def test_otr_breach_detection(mock_create_pool, mock_dispatch):
    """Test that OTR breaches (>50) are flagged correctly."""
    conn = AsyncMock()
    conn.fetch.side_effect = [
        # One algo with OTR > 50
        [{"algo_id": "ALGO_BAD", "order_count": 1000, "trade_count": 10}],
        [],  # risk_events
        [],  # kill_switch
    ]
    conn.fetchrow.side_effect = [
        {"total_orders": 1000, "rejected": 50, "cancelled": 100, "filled": 800, "errors": 10},
        {"avg_slippage": 0.0, "max_slippage": 0.0, "fill_count": 800},
    ]

    pool = AsyncMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    pool.close = AsyncMock()
    mock_create_pool.return_value = pool

    from src.tasks.compliance_report import generate_compliance_report

    result = generate_compliance_report(period_days=7)

    assert result["status"] == "sent"
    assert result["report"]["otr_breaches"] == 1
    assert result["report"]["otr_summary"][0]["breached"] is True
    # Verify Telegram message includes breach flag
    tg_msg = mock_dispatch.call_args[0][0]
    assert "BREACH" in tg_msg


@patch("src.tasks.compliance_report.create_worker_pool")
def test_compliance_report_db_failure(mock_create_pool):
    """Test compliance report handles DB failures gracefully."""
    mock_create_pool.side_effect = ConnectionError("DB unreachable")

    from src.tasks.compliance_report import generate_compliance_report

    result = generate_compliance_report(period_days=7)

    assert result["status"] == "failed"
