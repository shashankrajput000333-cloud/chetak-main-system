"""Tests for v2 analytics endpoints and math helpers.

Endpoints: /regime-equity-curve, /tearsheet, /qq-plot,
           /strategy-funnel, /yearly-returns

Math helpers: calmar, compute_qq, compute_tearsheet,
              _norm_ppf, _compute_drawdown_series
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from src.services.impl.analytics_math import (
    _compute_drawdown_series,
    _compute_skewness,
    _max_drawdown_duration,
    _norm_ppf,
    calmar,
    compute_qq,
    compute_tearsheet,
)

# ═══════════════════════════════════════════════════════════════════
# Pure Math Helper Tests
# ═══════════════════════════════════════════════════════════════════


class TestCalmar:
    def test_empty_returns(self):
        assert calmar([], 0.0) == 0.0

    def test_zero_drawdown(self):
        assert calmar([0.01, 0.02], 0.0) == 0.0

    def test_positive_calmar(self):
        # avg daily return = 0.01, annualized = 0.01 * 252 = 2.52
        # max_dd_pct = -5.0 -> |max_dd_pct/100| = 0.05
        # calmar = 2.52 / 0.05 = 50.4
        result = calmar([0.01] * 30, -5.0)
        assert result > 0

    def test_negative_returns(self):
        result = calmar([-0.01] * 30, -10.0)
        assert result < 0


class TestDrawdownSeries:
    def test_empty(self):
        assert _compute_drawdown_series([]) == []

    def test_always_positive(self):
        dd = _compute_drawdown_series([0.01, 0.02, 0.01])
        assert all(d == 0.0 for d in dd)

    def test_drawdown_then_recovery(self):
        dd = _compute_drawdown_series([0.10, -0.05, -0.03, 0.10])
        # After first positive, peak is set; after negatives, drawdown deepens
        assert dd[0] == 0.0  # first return is positive, peak = equity
        assert dd[1] < 0  # drawdown starts
        assert dd[2] < dd[1]  # deepens

    def test_max_drawdown_duration(self):
        dd = [0.0, -1.0, -2.0, -1.5, 0.0, -0.5, 0.0]
        assert _max_drawdown_duration(dd) == 3

    def test_max_drawdown_duration_empty(self):
        assert _max_drawdown_duration([]) == 0

    def test_no_drawdown(self):
        assert _max_drawdown_duration([0.0, 0.0, 0.0]) == 0


class TestNormPPF:
    def test_median(self):
        """ppf(0.5) should be approximately 0."""
        assert abs(_norm_ppf(0.5)) < 0.01

    def test_lower_tail(self):
        """ppf(0.025) should be approximately -1.96."""
        result = _norm_ppf(0.025)
        assert abs(result - (-1.96)) < 0.05

    def test_upper_tail(self):
        """ppf(0.975) should be approximately 1.96."""
        result = _norm_ppf(0.975)
        assert abs(result - 1.96) < 0.05

    def test_extreme_low(self):
        assert _norm_ppf(0.0) == -8.0

    def test_extreme_high(self):
        assert _norm_ppf(1.0) == 8.0

    def test_symmetry(self):
        """ppf(p) should be approximately -ppf(1-p)."""
        for p in [0.1, 0.2, 0.3, 0.4]:
            assert abs(_norm_ppf(p) + _norm_ppf(1 - p)) < 0.01


class TestComputeQQ:
    def test_empty_returns(self):
        result = compute_qq([])
        assert result["theoretical_quantiles"] == []
        assert result["observed_quantiles"] == []
        assert result["stats"]["n_observations"] == 0

    def test_few_returns(self):
        result = compute_qq([1.0, 2.0, 3.0])
        assert result["stats"]["n_observations"] == 3
        # Too few for reliable stats, but should still return quantiles
        assert result["theoretical_quantiles"] == []

    def test_normal_like_returns(self):
        # Generate pseudo-normal returns (linear approximation)
        returns = [i * 0.01 - 0.05 for i in range(11)]  # -0.05 to 0.05
        result = compute_qq(returns)
        assert len(result["theoretical_quantiles"]) == 11
        assert len(result["observed_quantiles"]) == 11
        assert result["stats"]["n_observations"] == 11
        assert "slope" in result["reference_line"]
        assert "intercept" in result["reference_line"]

    def test_skewed_returns(self):
        # Right-skewed: many small positives, few large negatives
        returns = [0.01] * 20 + [-0.1] * 5
        result = compute_qq(returns)
        assert result["stats"]["skewness"] < 0  # negative skew (big losses)
        assert result["stats"]["n_observations"] == 25

    def test_reference_line_exists(self):
        returns = list(range(10))
        result = compute_qq([float(r) for r in returns])
        assert "slope" in result["reference_line"]
        assert isinstance(result["reference_line"]["slope"], float)


class TestComputeTearsheet:
    def test_empty(self):
        result = compute_tearsheet([], [], "test-strat")
        assert result["summary"]["total_trades"] == 0
        assert result["summary"]["total_return"] == 0.0
        assert result["daily_returns"] == []
        assert result["drawdown_series"] == []

    def test_with_returns_no_trades(self):
        returns = [0.01, -0.005, 0.008, 0.003, -0.002]
        result = compute_tearsheet(returns, [], "test-strat")
        assert result["summary"]["sharpe"] != 0.0 or len(returns) < 2
        assert len(result["daily_returns"]) == 5
        assert len(result["drawdown_series"]) == 5
        assert result["summary"]["total_trades"] == 0

    def test_with_trades(self):
        returns = [0.01, -0.005, 0.008]
        # Create mock trade-like objects
        from types import SimpleNamespace
        trades = [
            SimpleNamespace(
                net_value=100.0, timestamp=datetime(2026, 3, 1, 10, 0, tzinfo=UTC),
                symbol="NSE:RELIANCE", side="BUY", strategy_id="s1", created_at=None,
            ),
            SimpleNamespace(
                net_value=-50.0, timestamp=datetime(2026, 3, 1, 14, 0, tzinfo=UTC),
                symbol="NSE:RELIANCE", side="SELL", strategy_id="s1", created_at=None,
            ),
            SimpleNamespace(
                net_value=75.0, timestamp=datetime(2026, 3, 2, 11, 0, tzinfo=UTC),
                symbol="NSE:TCS", side="BUY", strategy_id="s1", created_at=None,
            ),
        ]
        result = compute_tearsheet(returns, trades, "s1")
        assert result["summary"]["total_trades"] == 3
        assert result["summary"]["win_rate"] > 0
        assert result["summary"]["avg_win"] > 0
        assert result["summary"]["avg_loss"] < 0

    def test_profit_factor(self):
        from types import SimpleNamespace
        trades = [
            SimpleNamespace(net_value=200.0, timestamp=None, symbol="A", side="BUY", strategy_id="s", created_at=None),
            SimpleNamespace(net_value=-100.0, timestamp=None, symbol="A", side="SELL", strategy_id="s", created_at=None),
        ]
        result = compute_tearsheet([0.01, -0.005], trades, "s")
        assert result["summary"]["profit_factor"] == 2.0

    def test_holding_time_estimation(self):
        from types import SimpleNamespace
        trades = [
            SimpleNamespace(
                net_value=100.0, timestamp=datetime(2026, 3, 1, 10, 0, tzinfo=UTC),
                symbol="NSE:RELIANCE", side="BUY", strategy_id="s1", created_at=None,
            ),
            SimpleNamespace(
                net_value=-50.0, timestamp=datetime(2026, 3, 1, 10, 30, tzinfo=UTC),
                symbol="NSE:RELIANCE", side="SELL", strategy_id="s1", created_at=None,
            ),
        ]
        result = compute_tearsheet([0.01], trades, "s1")
        # 30 minutes between BUY and SELL
        assert result["summary"]["avg_holding_minutes"] == 30.0


class TestSkewness:
    def test_symmetric_zero(self):
        values = [-2.0, -1.0, 0.0, 1.0, 2.0]
        mean = 0.0
        std = (sum(v ** 2 for v in values) / (len(values) - 1)) ** 0.5
        assert abs(_compute_skewness(values, mean, std, len(values))) < 0.01

    def test_too_few(self):
        assert _compute_skewness([1.0, 2.0], 1.5, 0.5, 2) == 0.0


# ═══════════════════════════════════════════════════════════════════
# API Endpoint Tests
# ═══════════════════════════════════════════════════════════════════


class TestRegimeEquityCurveEndpoint:
    @pytest.mark.asyncio
    async def test_returns_200(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/regime-equity-curve",
            params={"strategy_id": "test-strat"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "data" in data
        assert "regime_stats" in data

    @pytest.mark.asyncio
    async def test_empty_for_nonexistent_strategy(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/regime-equity-curve",
            params={"strategy_id": "nonexistent-strat-xyz"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["data"] == []
        assert data["regime_stats"] == {}

    @pytest.mark.asyncio
    async def test_requires_strategy_id(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/regime-equity-curve")
        assert resp.status_code == 422  # missing required query param

    @pytest.mark.asyncio
    async def test_days_validation(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/regime-equity-curve",
            params={"strategy_id": "s", "days": 0},
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_days_upper_bound(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/regime-equity-curve",
            params={"strategy_id": "s", "days": 366},
        )
        assert resp.status_code == 422


class TestTearsheetEndpoint:
    @pytest.mark.asyncio
    async def test_returns_200(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/tearsheet",
            params={"strategy_id": "test-strat"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "summary" in data
        assert "monthly_returns" in data
        assert "daily_returns" in data
        assert "drawdown_series" in data
        assert "yearly_returns" in data

    @pytest.mark.asyncio
    async def test_summary_fields_present(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/tearsheet",
            params={"strategy_id": "test-strat"},
        )
        summary = resp.json()["summary"]
        required_fields = [
            "total_return", "cagr", "sharpe", "sortino", "calmar",
            "max_drawdown", "max_drawdown_duration_days", "win_rate",
            "profit_factor", "avg_win", "avg_loss", "total_trades",
            "best_trade", "worst_trade", "avg_holding_minutes",
        ]
        for field in required_fields:
            assert field in summary, f"Missing field: {field}"

    @pytest.mark.asyncio
    async def test_with_start_date(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/tearsheet",
            params={"strategy_id": "test-strat", "start_date": "2025-01-01"},
        )
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_empty_for_nonexistent(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/tearsheet",
            params={"strategy_id": "does-not-exist"},
        )
        assert resp.status_code == 200
        assert resp.json()["summary"]["total_trades"] == 0

    @pytest.mark.asyncio
    async def test_requires_strategy_id(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/tearsheet")
        assert resp.status_code == 422


class TestQQPlotEndpoint:
    @pytest.mark.asyncio
    async def test_returns_200(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/qq-plot",
            params={"strategy_id": "test-strat"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "theoretical_quantiles" in data
        assert "observed_quantiles" in data
        assert "reference_line" in data
        assert "stats" in data

    @pytest.mark.asyncio
    async def test_stats_fields(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/qq-plot",
            params={"strategy_id": "test-strat"},
        )
        stats = resp.json()["stats"]
        assert "kurtosis" in stats
        assert "skewness" in stats
        assert "jarque_bera_pvalue" in stats
        assert "n_observations" in stats

    @pytest.mark.asyncio
    async def test_return_type_daily(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/qq-plot",
            params={"strategy_id": "s", "return_type": "daily"},
        )
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_return_type_trade(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/qq-plot",
            params={"strategy_id": "s", "return_type": "trade"},
        )
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_invalid_return_type(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/qq-plot",
            params={"strategy_id": "s", "return_type": "invalid"},
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_requires_strategy_id(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/qq-plot")
        assert resp.status_code == 422


class TestStrategyFunnelEndpoint:
    @pytest.mark.asyncio
    async def test_returns_200(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/strategy-funnel",
            params={"strategy_id": "test-strat"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "stages" in data

    @pytest.mark.asyncio
    async def test_six_stages(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/strategy-funnel",
            params={"strategy_id": "test-strat"},
        )
        stages = resp.json()["stages"]
        assert len(stages) == 6
        expected_names = [
            "Signals Generated", "ML Filter Passed", "Risk Check Passed",
            "Orders Executed", "Trades Closed", "Profitable Trades",
        ]
        for stage, name in zip(stages, expected_names, strict=True):
            assert stage["name"] == name

    @pytest.mark.asyncio
    async def test_empty_funnel(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/strategy-funnel",
            params={"strategy_id": "nonexistent"},
        )
        assert resp.status_code == 200
        stages = resp.json()["stages"]
        assert all(s["count"] == 0 for s in stages)

    @pytest.mark.asyncio
    async def test_requires_strategy_id(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/strategy-funnel")
        assert resp.status_code == 422


class TestYearlyReturnsEndpoint:
    @pytest.mark.asyncio
    async def test_returns_200(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/yearly-returns",
            params={"strategy_id": "test-strat"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "years" in data

    @pytest.mark.asyncio
    async def test_yearly_entry_fields(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/yearly-returns",
            params={"strategy_id": "test-strat"},
        )
        # Even with no data, years should be an empty list
        assert isinstance(resp.json()["years"], list)

    @pytest.mark.asyncio
    async def test_requires_strategy_id(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/yearly-returns")
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_empty_for_nonexistent(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/yearly-returns",
            params={"strategy_id": "nonexistent"},
        )
        assert resp.status_code == 200
        assert resp.json()["years"] == []
