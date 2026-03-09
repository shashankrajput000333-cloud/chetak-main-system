"""Tests for /api/v1/autonomous endpoints.

Routes: /training-status, /battle-plan, /report-card, /learning-log, /models, /real-money/toggle
Uses shared ``auth_client`` from conftest.py (auth + rate-limit bypassed).
"""
from __future__ import annotations

import pytest


class TestTrainingStatus:
    @pytest.mark.asyncio
    async def test_get_training_status(self, auth_client):
        resp = await auth_client.get("/api/v1/autonomous/training-status")
        assert resp.status_code == 200
        data = resp.json()
        assert "downloads" in data
        assert "features" in data
        assert "training" in data
        assert "walk_forward" in data


class TestBattlePlan:
    @pytest.mark.asyncio
    async def test_get_battle_plan(self, auth_client):
        resp = await auth_client.get("/api/v1/autonomous/battle-plan")
        assert resp.status_code == 200
        data = resp.json()
        assert "regime" in data
        assert "allocations" in data
        assert "meta_labeler" in data
        assert "position_sizing" in data


class TestReportCard:
    @pytest.mark.asyncio
    async def test_get_report_card(self, auth_client):
        resp = await auth_client.get("/api/v1/autonomous/report-card")
        assert resp.status_code == 200
        data = resp.json()
        assert "daily_pnl" in data
        assert "accuracy_timeline" in data
        assert "strategy_performance" in data
        assert "regime_heatmap" in data


class TestLearningLog:
    @pytest.mark.asyncio
    async def test_get_learning_log(self, auth_client):
        resp = await auth_client.get("/api/v1/autonomous/learning-log")
        assert resp.status_code == 200
        data = resp.json()
        assert "entries" in data
        assert "insights" in data
        assert "model_history" in data
        assert "corrections" in data


class TestModels:
    @pytest.mark.asyncio
    async def test_get_models(self, auth_client):
        resp = await auth_client.get("/api/v1/autonomous/models")
        assert resp.status_code == 200
        data = resp.json()
        assert "models" in data
        assert isinstance(data["models"], list)


class TestRealMoneyToggle:
    @pytest.mark.asyncio
    async def test_post_real_money_toggle(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/autonomous/real-money/toggle",
            json={"enabled": False},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["enabled"] is False
        assert data["status"] == "updated"

    @pytest.mark.asyncio
    async def test_post_real_money_toggle_enable(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/autonomous/real-money/toggle",
            json={"enabled": True},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["enabled"] is True
