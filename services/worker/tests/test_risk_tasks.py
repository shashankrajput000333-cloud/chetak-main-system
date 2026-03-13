"""Tests for VaR monitor periodic task."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestCheckVaRBreach:
    """Tests for _check_var_breach pure function."""

    def test_var_breach_publishes_alert(self):
        from src.tasks.risk_tasks import _check_var_breach

        var_result = {
            "var_95_1d": -0.08,  # 8% loss
            "portfolio_value": 10000.0,
        }
        threshold = 0.05  # 5% threshold
        breach = _check_var_breach(var_result, threshold)
        assert breach is True

    def test_var_within_threshold_no_alert(self):
        from src.tasks.risk_tasks import _check_var_breach

        var_result = {
            "var_95_1d": -0.03,  # 3% loss
            "portfolio_value": 10000.0,
        }
        threshold = 0.05
        breach = _check_var_breach(var_result, threshold)
        assert breach is False

    def test_var_exactly_at_threshold_no_breach(self):
        from src.tasks.risk_tasks import _check_var_breach

        var_result = {"var_95_1d": -0.05, "portfolio_value": 10000.0}
        breach = _check_var_breach(var_result, 0.05)
        assert breach is False  # Boundary: not strictly greater

    def test_var_zero_no_breach(self):
        from src.tasks.risk_tasks import _check_var_breach

        var_result = {"var_95_1d": 0.0, "portfolio_value": 0.0}
        breach = _check_var_breach(var_result)
        assert breach is False

    def test_var_missing_key_no_breach(self):
        from src.tasks.risk_tasks import _check_var_breach

        var_result = {"portfolio_value": 10000.0}
        breach = _check_var_breach(var_result)
        assert breach is False


class TestComputePortfolioVaR:
    """Tests for the Celery task wrapper."""

    def test_task_returns_var_summary(self):
        from src.tasks.risk_tasks import compute_portfolio_var

        with patch(
            "src.tasks.risk_tasks._run_var_pipeline",
            new_callable=AsyncMock,
        ) as mock:
            mock.return_value = {
                "var_95_1d": -0.04,
                "var_99_1d": -0.07,
                "portfolio_value": 10000.0,
                "breach": False,
            }
            result = compute_portfolio_var()
            assert "var_95_1d" in result
            assert result["breach"] is False

    def test_task_returns_breach_true_when_exceeded(self):
        from src.tasks.risk_tasks import compute_portfolio_var

        with patch(
            "src.tasks.risk_tasks._run_var_pipeline",
            new_callable=AsyncMock,
        ) as mock:
            mock.return_value = {
                "var_95_1d": -0.09,
                "var_99_1d": -0.15,
                "portfolio_value": 50000.0,
                "breach": True,
            }
            result = compute_portfolio_var()
            assert result["breach"] is True
            assert result["var_95_1d"] == -0.09


class TestRunVaRPipeline:
    """Tests for the async pipeline orchestration."""

    @pytest.mark.asyncio
    async def test_pipeline_no_positions_returns_zeros(self):
        from src.tasks.risk_tasks import _run_var_pipeline

        with patch("src.tasks.risk_tasks._compute_var", new_callable=AsyncMock) as mock_compute:
            mock_compute.return_value = {
                "var_95_1d": 0.0,
                "var_99_1d": 0.0,
                "portfolio_value": 0.0,
            }
            result = await _run_var_pipeline()
            assert result["breach"] is False
            assert result["var_95_1d"] == 0.0

    @pytest.mark.asyncio
    async def test_pipeline_breach_publishes_alert(self):
        from src.tasks.risk_tasks import _run_var_pipeline

        with (
            patch("src.tasks.risk_tasks._compute_var", new_callable=AsyncMock) as mock_compute,
            patch("src.tasks.risk_tasks._publish_breach_alert", new_callable=AsyncMock) as mock_alert,
        ):
            mock_compute.return_value = {
                "var_95_1d": -0.10,
                "var_99_1d": -0.18,
                "portfolio_value": 10000.0,
            }
            result = await _run_var_pipeline()
            assert result["breach"] is True
            mock_alert.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_pipeline_no_breach_skips_alert(self):
        from src.tasks.risk_tasks import _run_var_pipeline

        with (
            patch("src.tasks.risk_tasks._compute_var", new_callable=AsyncMock) as mock_compute,
            patch("src.tasks.risk_tasks._publish_breach_alert", new_callable=AsyncMock) as mock_alert,
        ):
            mock_compute.return_value = {
                "var_95_1d": -0.02,
                "var_99_1d": -0.04,
                "portfolio_value": 10000.0,
            }
            result = await _run_var_pipeline()
            assert result["breach"] is False
            mock_alert.assert_not_awaited()
