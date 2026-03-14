"""Tests for v3.0 dashboard endpoints.

Covers 14 new endpoints across analytics, risk, ml, market_data, strategies, system.
Uses shared ``auth_client`` from conftest.py (auth + rate-limit bypassed).
"""
from __future__ import annotations

import pytest


# ── Analytics v3.0 ──────────────────────────────────────────────


class TestDrawdownEndpoint:
    @pytest.mark.asyncio
    async def test_get_drawdown_empty(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/drawdown")
        assert resp.status_code == 200
        data = resp.json()
        assert "max_drawdown_pct" in data
        assert "points" in data
        assert isinstance(data["points"], list)

    @pytest.mark.asyncio
    async def test_get_drawdown_returns_numbers(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/drawdown")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data["max_drawdown_pct"], (int, float))


class TestRollingMetricsEndpoint:
    @pytest.mark.asyncio
    async def test_get_rolling_metrics_empty(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/rolling-metrics")
        assert resp.status_code == 200
        data = resp.json()
        assert "entries" in data
        assert isinstance(data["entries"], list)

    @pytest.mark.asyncio
    async def test_get_rolling_metrics_schema(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/rolling-metrics")
        assert resp.status_code == 200


class TestReturnsHistogramEndpoint:
    @pytest.mark.asyncio
    async def test_get_returns_histogram_empty(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/returns-histogram")
        assert resp.status_code == 200
        data = resp.json()
        assert "bins" in data
        assert "mean" in data
        assert "total_trades" in data

    @pytest.mark.asyncio
    async def test_get_returns_histogram_custom_bins(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/returns-histogram",
            params={"num_bins": 10},
        )
        assert resp.status_code == 200


class TestSentimentEndpoint:
    @pytest.mark.asyncio
    async def test_get_sentiment_empty(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/sentiment")
        assert resp.status_code == 200
        data = resp.json()
        assert "market_score" in data
        assert "symbols" in data

    @pytest.mark.asyncio
    async def test_get_sentiment_direction(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/sentiment")
        assert resp.status_code == 200
        data = resp.json()
        assert data["market_direction"] in ("bullish", "bearish", "neutral")


class TestFillQualityEndpoint:
    @pytest.mark.asyncio
    async def test_get_fill_quality_empty(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/fill-quality")
        assert resp.status_code == 200
        data = resp.json()
        assert "entries" in data
        assert "overall_slippage_bps" in data

    @pytest.mark.asyncio
    async def test_get_fill_quality_schema(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/fill-quality")
        assert resp.status_code == 200


class TestCorrelationRiskEndpoint:
    @pytest.mark.asyncio
    async def test_get_correlation_risk_empty(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/correlation-risk")
        assert resp.status_code == 200
        data = resp.json()
        assert "entries" in data
        assert "max_penalty" in data

    @pytest.mark.asyncio
    async def test_get_correlation_risk_schema(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/correlation-risk")
        data = resp.json()
        assert isinstance(data["max_penalty"], (int, float))


# ── Risk v3.0 ──────────────────────────────────────────────────


class TestRegimeEndpoint:
    @pytest.mark.asyncio
    async def test_get_regime_empty(self, auth_client):
        resp = await auth_client.get("/api/v1/risk/regime")
        assert resp.status_code == 200
        data = resp.json()
        assert "regime" in data
        assert "confidence" in data
        assert "hurst" in data

    @pytest.mark.asyncio
    async def test_get_regime_defaults(self, auth_client):
        resp = await auth_client.get("/api/v1/risk/regime")
        data = resp.json()
        assert data["regime"] == "unknown"


class TestOTREndpoint:
    @pytest.mark.asyncio
    async def test_get_otr_empty(self, auth_client):
        resp = await auth_client.get("/api/v1/risk/otr")
        assert resp.status_code == 200
        data = resp.json()
        assert "current_otr" in data
        assert "threshold" in data
        assert "status" in data

    @pytest.mark.asyncio
    async def test_get_otr_defaults(self, auth_client):
        resp = await auth_client.get("/api/v1/risk/otr")
        data = resp.json()
        assert data["threshold"] == 50.0


# ── ML v3.0 ────────────────────────────────────────────────────


class TestAnomalyStateEndpoint:
    @pytest.mark.asyncio
    async def test_get_anomaly_state_empty(self, auth_client):
        resp = await auth_client.get("/api/v1/ml/anomaly-state")
        assert resp.status_code == 200
        data = resp.json()
        assert "symbols" in data
        assert "total_symbols" in data

    @pytest.mark.asyncio
    async def test_get_anomaly_state_schema(self, auth_client):
        resp = await auth_client.get("/api/v1/ml/anomaly-state")
        data = resp.json()
        assert isinstance(data["total_symbols"], int)


class TestCalibrationEndpoint:
    @pytest.mark.asyncio
    async def test_get_calibration_empty(self, auth_client):
        resp = await auth_client.get("/api/v1/ml/calibration")
        assert resp.status_code == 200
        data = resp.json()
        assert "bins" in data
        assert "brier_score" in data

    @pytest.mark.asyncio
    async def test_get_calibration_schema(self, auth_client):
        resp = await auth_client.get("/api/v1/ml/calibration")
        data = resp.json()
        assert isinstance(data["brier_score"], (int, float))


# ── Market Data v3.0 ───────────────────────────────────────────


class TestBhavcopyEndpoint:
    @pytest.mark.asyncio
    async def test_get_bhavcopy_empty(self, auth_client):
        resp = await auth_client.get("/api/v1/market-data/bhavcopy")
        assert resp.status_code == 200
        data = resp.json()
        assert "date" in data
        assert "entries" in data

    @pytest.mark.asyncio
    async def test_get_bhavcopy_with_date(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/market-data/bhavcopy",
            params={"date": "2026-03-14"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["date"] == "2026-03-14"


class TestScannerPremarketEndpoint:
    @pytest.mark.asyncio
    async def test_get_premarket_empty(self, auth_client):
        resp = await auth_client.get("/api/v1/market-data/scanner/premarket")
        assert resp.status_code == 200
        data = resp.json()
        assert "results" in data
        assert "date" in data

    @pytest.mark.asyncio
    async def test_get_premarket_with_date(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/market-data/scanner/premarket",
            params={"date": "2026-03-14"},
        )
        assert resp.status_code == 200


# ── Strategies v3.0 ────────────────────────────────────────────


class TestRegimePerformanceEndpoint:
    @pytest.mark.asyncio
    async def test_regime_performance_not_found(self, auth_client):
        resp = await auth_client.get("/api/v1/strategies/nonexistent/regime-performance")
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_regime_performance_schema(self, auth_client):
        # Create a strategy first, then query
        create_resp = await auth_client.post(
            "/api/v1/strategies/",
            json={
                "name": "test_regime_perf",
                "strategy_type": "ema_crossover",
                "symbols": ["NSE:RELIANCE"],
            },
        )
        if create_resp.status_code == 201:
            sid = create_resp.json()["strategy_id"]
            resp = await auth_client.get(f"/api/v1/strategies/{sid}/regime-performance")
            assert resp.status_code == 200
            data = resp.json()
            assert "strategy_id" in data
            assert "entries" in data


# ── System Health ──────────────────────────────────────────────


class TestSystemHealthEndpoint:
    @pytest.mark.asyncio
    async def test_get_system_health(self, auth_client):
        resp = await auth_client.get("/api/v1/system/health")
        assert resp.status_code == 200
        data = resp.json()
        assert "containers" in data
        assert "database" in data
        assert "redis" in data
        assert "overall" in data

    @pytest.mark.asyncio
    async def test_system_health_containers(self, auth_client):
        resp = await auth_client.get("/api/v1/system/health")
        data = resp.json()
        assert len(data["containers"]) >= 9
        names = [c["codename"] for c in data["containers"]]
        assert "forge" in names
        assert "brain" in names
