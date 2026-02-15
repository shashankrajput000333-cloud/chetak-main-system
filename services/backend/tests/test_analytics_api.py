"""Tests for /api/v1/analytics endpoints.

Actual routes: /attribution, /monthly, /by-strategy
Uses shared ``auth_client`` from conftest.py (auth + rate-limit bypassed).
"""
from __future__ import annotations

import pytest


class TestAttributionEndpoints:
    @pytest.mark.asyncio
    async def test_get_attribution(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/attribution")
        assert resp.status_code == 200
        data = resp.json()
        assert "by_strategy" in data
        assert "by_symbol" in data

    @pytest.mark.asyncio
    async def test_get_attribution_with_dates(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/analytics/attribution",
            params={"start_date": "2024-01-01", "end_date": "2024-06-30"},
        )
        assert resp.status_code == 200


class TestMonthlyEndpoints:
    @pytest.mark.asyncio
    async def test_get_monthly(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/monthly")
        assert resp.status_code == 200
        data = resp.json()
        assert "entries" in data


class TestByStrategyEndpoints:
    @pytest.mark.asyncio
    async def test_get_by_strategy(self, auth_client):
        resp = await auth_client.get("/api/v1/analytics/by-strategy")
        assert resp.status_code == 200
        data = resp.json()
        assert "strategies" in data
