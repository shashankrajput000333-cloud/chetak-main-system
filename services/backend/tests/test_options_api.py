"""Tests for /api/v1/options endpoints.

Actual routes: POST /greeks, POST /payoff, POST /strategy-builder
Uses shared ``auth_client`` from conftest.py (auth + rate-limit bypassed).

Note: Engine expects option_type as 'CE' (call) or 'PE' (put).
"""
from __future__ import annotations

import pytest


class TestGreeksEndpoint:
    @pytest.mark.asyncio
    async def test_compute_greeks(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/options/greeks",
            json={
                "spot": 50000.0,
                "strike": 50500.0,
                "time_to_expiry": 0.08,
                "volatility": 0.18,
                "option_type": "CE",
                "risk_free_rate": 0.065,
                "dividend_yield": 0.012,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "delta" in data
        assert "gamma" in data
        assert "theta" in data
        assert "vega" in data
        assert "price" in data

    @pytest.mark.asyncio
    async def test_compute_put_greeks(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/options/greeks",
            json={
                "spot": 50000.0,
                "strike": 49500.0,
                "time_to_expiry": 0.08,
                "volatility": 0.18,
                "option_type": "PE",
                "risk_free_rate": 0.065,
                "dividend_yield": 0.012,
            },
        )
        assert resp.status_code == 200


class TestPayoffEndpoint:
    @pytest.mark.asyncio
    async def test_payoff_analysis(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/options/payoff",
            json={
                "legs": [
                    {
                        "strike": 50000,
                        "premium": 500,
                        "qty": 1,
                        "option_type": "CE",
                        "is_buy": True,
                    }
                ],
                "spot": 50000.0,
                "range_pct": 10.0,
                "num_points": 50,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "points" in data
        assert "max_profit" in data
        assert "max_loss" in data
        assert "breakeven_points" in data


class TestStrategyBuilderEndpoint:
    @pytest.mark.asyncio
    async def test_build_strategy(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/options/strategy-builder",
            json={
                "name": "Iron Condor",
                "description": "Neutral range strategy",
                "lot_size": 50,
                "legs": [
                    {"strike": 49000, "option_type": "PE", "is_buy": True},
                    {"strike": 49500, "option_type": "PE", "is_buy": False},
                    {"strike": 50500, "option_type": "CE", "is_buy": False},
                    {"strike": 51000, "option_type": "CE", "is_buy": True},
                ],
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "name" in data
        assert "legs" in data
