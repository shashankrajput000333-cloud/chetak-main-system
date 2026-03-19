"""Tests for Alpha Pyramid API endpoints."""
from __future__ import annotations


class TestUniverseRankings:
    async def test_returns_empty_by_default(self, http_client):
        resp = await http_client.get("/api/v1/alpha-pyramid/universe")
        assert resp.status_code == 200
        data = resp.json()
        assert data["rankings"] == []
        assert data["selected_count"] == 0


class TestLayerAttribution:
    async def test_returns_empty_layers(self, http_client):
        resp = await http_client.get("/api/v1/alpha-pyramid/layers")
        assert resp.status_code == 200
        data = resp.json()
        assert data["layers"] == []
        assert data["total_sharpe"] == 0.0


class TestFeatureStatus:
    async def test_returns_zero_coverage(self, http_client):
        resp = await http_client.get("/api/v1/alpha-pyramid/features/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_vectors"] == 0

    async def test_feature_importance_empty(self, http_client):
        resp = await http_client.get("/api/v1/alpha-pyramid/features/importance")
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_feature_freshness_empty(self, http_client):
        resp = await http_client.get("/api/v1/alpha-pyramid/features/freshness")
        assert resp.status_code == 200
        assert resp.json()["stale_count"] == 0


class TestModelComparison:
    async def test_returns_empty(self, http_client):
        resp = await http_client.get("/api/v1/alpha-pyramid/models")
        assert resp.status_code == 200
        assert resp.json() == []


class TestReconciliation:
    async def test_returns_empty(self, http_client):
        resp = await http_client.get("/api/v1/alpha-pyramid/reconciliation")
        assert resp.status_code == 200
        data = resp.json()
        assert data["entries"] == []
        assert data["overall_accuracy"] == 0.0


class TestBacktestComparison:
    async def test_returns_zero_gap(self, http_client):
        resp = await http_client.get("/api/v1/alpha-pyramid/backtest-comparison")
        assert resp.status_code == 200
        data = resp.json()
        assert data["gap"] == 0.0


class TestAlphaDecay:
    async def test_returns_zero_half_life(self, http_client):
        resp = await http_client.get("/api/v1/alpha-pyramid/alpha-decay")
        assert resp.status_code == 200
        assert resp.json()["decay_half_life_min"] == 0


class TestSectorHeatmap:
    async def test_returns_empty(self, http_client):
        resp = await http_client.get("/api/v1/alpha-pyramid/sectors")
        assert resp.status_code == 200
        assert resp.json()["sectors"] == []


class TestSignalPipeline:
    async def test_returns_zero_activity(self, http_client):
        resp = await http_client.get("/api/v1/alpha-pyramid/pipeline")
        assert resp.status_code == 200
        data = resp.json()
        assert data["active_symbols"] == 0
        assert data["signals_today"] == 0
