"""Tests for /api/v1/risk endpoints.

Actual routes: GET /var, POST /stress-test, GET /concentration, GET /correlations
Uses shared ``auth_client`` from conftest.py (auth + rate-limit bypassed).
"""
from __future__ import annotations

import pytest


class TestVaREndpoint:
    @pytest.mark.asyncio
    async def test_get_var(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/risk/var", params={"lookback_days": 30}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "var_95" in data
        assert "var_99" in data
        assert "cvar_95" in data

    @pytest.mark.asyncio
    async def test_get_var_default_lookback(self, auth_client):
        resp = await auth_client.get("/api/v1/risk/var")
        assert resp.status_code == 200


class TestStressTestEndpoint:
    @pytest.mark.asyncio
    async def test_run_stress_test(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/risk/stress-test",
            json={
                "scenarios": [
                    {"name": "2020 Covid", "shock_pct": -35.0},
                    {"name": "2008 GFC", "shock_pct": -55.0},
                ]
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "results" in data

    @pytest.mark.asyncio
    async def test_stress_test_default_scenarios(self, auth_client):
        resp = await auth_client.post("/api/v1/risk/stress-test", json={})
        assert resp.status_code in (200, 422)


class TestConcentrationEndpoint:
    @pytest.mark.asyncio
    async def test_get_concentration(self, auth_client):
        resp = await auth_client.get("/api/v1/risk/concentration")
        assert resp.status_code == 200
        data = resp.json()
        assert "hhi" in data
        assert "entries" in data


class TestCorrelationsEndpoint:
    @pytest.mark.asyncio
    async def test_get_correlations(self, auth_client):
        resp = await auth_client.get("/api/v1/risk/correlations")
        assert resp.status_code == 200
        data = resp.json()
        assert "pairs" in data
