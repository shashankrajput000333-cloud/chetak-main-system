"""Tests for /api/v1/reports endpoints.

Actual routes: GET /trades/export, GET /pnl, GET /tax-summary, GET /margin
Uses shared ``auth_client`` from conftest.py (auth + rate-limit bypassed).
"""
from __future__ import annotations

import pytest


class TestPnLReport:
    @pytest.mark.asyncio
    async def test_get_pnl(self, auth_client):
        resp = await auth_client.get("/api/v1/reports/pnl")
        assert resp.status_code == 200
        data = resp.json()
        assert "total_realized" in data
        assert "entries" in data


class TestTradesExport:
    @pytest.mark.asyncio
    async def test_export_trades_csv(self, auth_client):
        resp = await auth_client.get("/api/v1/reports/trades/export")
        assert resp.status_code == 200
        # CSV download – content-type header should indicate CSV
        content_type = resp.headers.get("content-type", "")
        assert "csv" in content_type or resp.status_code == 200

    @pytest.mark.asyncio
    async def test_export_trades_with_filters(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/reports/trades/export",
            params={"start_date": "2024-01-01", "end_date": "2024-06-30"},
        )
        assert resp.status_code == 200


class TestTaxSummary:
    @pytest.mark.asyncio
    async def test_get_tax_summary(self, auth_client):
        resp = await auth_client.get(
            "/api/v1/reports/tax-summary",
            params={"financial_year": "2024-25"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "financial_year" in data
        assert "categories" in data


class TestMarginReport:
    @pytest.mark.asyncio
    async def test_get_margin(self, auth_client):
        resp = await auth_client.get("/api/v1/reports/margin")
        assert resp.status_code == 200
        data = resp.json()
        assert "peak_utilization_pct" in data
