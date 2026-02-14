"""Orchestrator module for Backend (Pod 5).

Coordinates strategy deployment, symbol subscriptions, broker selection,
and conflict resolution.
"""
from .strategy_manager import StrategyManager, StrategySession, SessionState
from .subscription_coordinator import SubscriptionCoordinator
from .broker_selector import BrokerSelector
from .conflict_resolver import ConflictResolver
