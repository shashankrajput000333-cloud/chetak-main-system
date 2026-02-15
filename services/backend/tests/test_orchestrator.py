"""Tests for Strategy Orchestrator."""
from __future__ import annotations

import pytest

from src.orchestrator.broker_selector import BrokerSelector
from src.orchestrator.conflict_resolver import ConflictResolver
from src.orchestrator.strategy_manager import SessionState, StrategyManager
from src.orchestrator.subscription_coordinator import SubscriptionCoordinator


class TestStrategyManager:
    @pytest.mark.asyncio
    async def test_deploy_strategy(self):
        mgr = StrategyManager()
        session = await mgr.deploy("strat-1", symbols=["NSE:RELIANCE-EQ"])
        assert session.state == SessionState.ACTIVE
        assert session.strategy_id == "strat-1"

    @pytest.mark.asyncio
    async def test_deploy_duplicate_raises(self):
        mgr = StrategyManager()
        await mgr.deploy("strat-1", symbols=["NSE:RELIANCE-EQ"])
        with pytest.raises(ValueError):
            await mgr.deploy("strat-1", symbols=["NSE:RELIANCE-EQ"])

    @pytest.mark.asyncio
    async def test_undeploy_strategy(self):
        mgr = StrategyManager()
        await mgr.deploy("strat-1", symbols=["NSE:RELIANCE-EQ"])
        session = await mgr.undeploy("strat-1")
        assert session.state == SessionState.STOPPED

    @pytest.mark.asyncio
    async def test_pause_resume(self):
        mgr = StrategyManager()
        await mgr.deploy("strat-1", symbols=["NSE:RELIANCE-EQ"])
        session = await mgr.pause("strat-1")
        assert session.state == SessionState.PAUSED
        session = await mgr.resume("strat-1")
        assert session.state == SessionState.ACTIVE


class TestSubscriptionCoordinator:
    @pytest.mark.asyncio
    async def test_subscribe_new_symbols(self):
        coord = SubscriptionCoordinator()
        new = await coord.subscribe("strat-1", ["NSE:RELIANCE-EQ", "NSE:INFY-EQ"])
        assert set(new) == {"NSE:RELIANCE-EQ", "NSE:INFY-EQ"}

    @pytest.mark.asyncio
    async def test_no_duplicate_subscriptions(self):
        coord = SubscriptionCoordinator()
        await coord.subscribe("strat-1", ["NSE:RELIANCE-EQ"])
        new = await coord.subscribe("strat-2", ["NSE:RELIANCE-EQ"])
        assert new == []

    @pytest.mark.asyncio
    async def test_unsubscribe_removes_when_no_refs(self):
        coord = SubscriptionCoordinator()
        await coord.subscribe("strat-1", ["NSE:RELIANCE-EQ"])
        removed = await coord.unsubscribe("strat-1")
        assert "NSE:RELIANCE-EQ" in removed

    @pytest.mark.asyncio
    async def test_unsubscribe_keeps_shared_symbols(self):
        coord = SubscriptionCoordinator()
        await coord.subscribe("strat-1", ["NSE:RELIANCE-EQ"])
        await coord.subscribe("strat-2", ["NSE:RELIANCE-EQ"])
        removed = await coord.unsubscribe("strat-1")
        assert removed == []


class TestBrokerSelector:
    def test_select_highest_scored(self):
        selector = BrokerSelector()
        selector.update_score("fyers", latency_ms=50, error_rate=0.01)
        selector.update_score("zerodha", latency_ms=100, error_rate=0.05)
        assert selector.select() == "fyers"

    def test_preference_overrides_score(self):
        selector = BrokerSelector()
        selector.update_score("fyers", latency_ms=50, error_rate=0.01)
        # Register "zerodha" so it exists in _metrics before setting preference
        selector.update_score("zerodha", latency_ms=100, error_rate=0.05)
        selector.set_preference("strat-1", "zerodha")
        assert selector.select(strategy_id="strat-1") == "zerodha"


class TestConflictResolver:
    def test_higher_priority_wins(self):
        resolver = ConflictResolver()
        resolver.set_priority("strat-1", 10)
        resolver.set_priority("strat-2", 5)
        winner = resolver.resolve("NSE:RELIANCE-EQ", "strat-1", "strat-2")
        assert winner == "strat-1"

    def test_equal_priority_first_wins(self):
        resolver = ConflictResolver()
        winner = resolver.resolve("NSE:RELIANCE-EQ", "strat-1", "strat-2")
        assert winner == "strat-1"
