"""Tests for /api/v1/advanced-orders endpoints.

Uses shared ``auth_client`` from conftest.py (auth + rate-limit bypassed).
"""
from __future__ import annotations

import pytest


class TestBracketOrders:
    @pytest.mark.asyncio
    async def test_place_bracket_order(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/advanced-orders/bracket",
            json={
                "symbol": "NSE:RELIANCE-EQ",
                "side": "buy",
                "qty": 10,
                "entry_price": 2500.0,
                "target": 2600.0,
                "stop_loss": 2450.0,
            },
            headers={"X-Trading-PIN": "1234"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "order_id" in data
        assert "status" in data


class TestCoverOrders:
    @pytest.mark.asyncio
    async def test_place_cover_order(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/advanced-orders/cover",
            json={
                "symbol": "NSE:RELIANCE-EQ",
                "side": "buy",
                "qty": 10,
                "price": 2500.0,
                "stop_loss": 2450.0,
            },
            headers={"X-Trading-PIN": "1234"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "order_id" in data


class TestGTTOrders:
    @pytest.mark.asyncio
    async def test_place_gtt_order(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/advanced-orders/gtt",
            json={
                "symbol": "NSE:RELIANCE-EQ",
                "side": "buy",
                "qty": 10,
                "trigger_price": 2400.0,
                "limit_price": 2405.0,
            },
            headers={"X-Trading-PIN": "1234"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "order_id" in data


class TestIcebergOrders:
    @pytest.mark.asyncio
    async def test_place_iceberg_order(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/advanced-orders/iceberg",
            json={
                "symbol": "NSE:RELIANCE-EQ",
                "side": "buy",
                "qty": 1000,
                "price": 2500.0,
                "chunk_size": 100,
            },
            headers={"X-Trading-PIN": "1234"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "order_id" in data


class TestTWAPOrders:
    @pytest.mark.asyncio
    async def test_place_twap(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/advanced-orders/twap",
            json={
                "symbol": "NSE:RELIANCE-EQ",
                "side": "buy",
                "qty": 500,
                "price": 2500.0,
                "duration_sec": 300,
                "num_slices": 12,
            },
            headers={"X-Trading-PIN": "1234"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "order_id" in data


class TestAdvancedOrderValidation:
    @pytest.mark.asyncio
    async def test_bracket_missing_stop_loss(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/advanced-orders/bracket",
            json={
                "symbol": "NSE:RELIANCE-EQ",
                "side": "buy",
                "qty": 10,
                "entry_price": 2500.0,
                "target": 2600.0,
                # stop_loss intentionally missing
            },
            headers={"X-Trading-PIN": "1234"},
        )
        assert resp.status_code == 422
