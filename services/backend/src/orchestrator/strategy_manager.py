"""StrategyManager -- deploy/undeploy lifecycle for strategies.

Manages strategy sessions:
  pending -> deploying -> active -> paused -> stopping -> stopped

Each deployment creates a session_id and coordinates with:
  * Subscription Coordinator (symbol subscriptions via MDF)
  * Broker Selector (which broker to route orders to)
  * Conflict Resolver (handle symbol conflicts between strategies)
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from .broker_selector import BrokerSelector
from .subscription_coordinator import SubscriptionCoordinator

logger = logging.getLogger(__name__)


class SessionState(str, Enum):
    PENDING = "pending"
    DEPLOYING = "deploying"
    ACTIVE = "active"
    PAUSED = "paused"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"


@dataclass(slots=True)
class StrategySession:
    session_id: str
    strategy_id: str
    state: SessionState = SessionState.PENDING
    symbols: list[str] = field(default_factory=list)
    broker: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    error: str = ""


class StrategyManager:
    def __init__(
        self,
        subscription_coordinator: SubscriptionCoordinator | None = None,
        broker_selector: BrokerSelector | None = None,
    ) -> None:
        self._sessions: dict[str, StrategySession] = {}
        self._strategy_sessions: dict[str, str] = {}  # strategy_id -> session_id
        self._sub_coord = subscription_coordinator or SubscriptionCoordinator()
        self._broker_sel = broker_selector or BrokerSelector()
        # Per-strategy locks to prevent concurrent deploy/undeploy race conditions
        self._strategy_locks: dict[str, asyncio.Lock] = {}

    def _get_lock(self, strategy_id: str) -> asyncio.Lock:
        """Get or create a per-strategy asyncio.Lock."""
        if strategy_id not in self._strategy_locks:
            self._strategy_locks[strategy_id] = asyncio.Lock()
        return self._strategy_locks[strategy_id]

    async def deploy(
        self,
        strategy_id: str,
        symbols: list[str],
        broker: str = "",
        params: dict[str, Any] | None = None,
    ) -> StrategySession:
        async with self._get_lock(strategy_id):
            if strategy_id in self._strategy_sessions:
                raise ValueError(f"Strategy {strategy_id} already deployed")

            session_id = str(uuid.uuid4())
            session = StrategySession(
                session_id=session_id,
                strategy_id=strategy_id,
                symbols=symbols,
                broker=broker,
                params=params or {},
                state=SessionState.DEPLOYING,
            )
            self._sessions[session_id] = session
            self._strategy_sessions[strategy_id] = session_id

            try:
                # Subscribe to market data for required symbols
                await self._sub_coord.subscribe(strategy_id, symbols)

                # Select broker if not explicitly specified
                if not broker:
                    selected = self._broker_sel.select(strategy_id=strategy_id)
                    session.broker = selected or ""
                else:
                    session.broker = broker

                session.state = SessionState.ACTIVE
                logger.info(
                    "Strategy %s deployed (session=%s, broker=%s, symbols=%s)",
                    strategy_id, session_id, session.broker, symbols,
                )
            except Exception as exc:
                session.state = SessionState.ERROR
                session.error = str(exc)
                logger.exception("Failed to deploy strategy %s", strategy_id)
                # Clean up partial subscription
                await self._sub_coord.unsubscribe(strategy_id)
                del self._strategy_sessions[strategy_id]

            return session

    async def undeploy(self, strategy_id: str, reason: str = "") -> StrategySession | None:
        async with self._get_lock(strategy_id):
            session_id = self._strategy_sessions.get(strategy_id)
            if not session_id:
                return None
            session = self._sessions[session_id]
            session.state = SessionState.STOPPING

            # Unsubscribe symbols no longer needed
            await self._sub_coord.unsubscribe(strategy_id)

            session.state = SessionState.STOPPED
            del self._strategy_sessions[strategy_id]
            logger.info("Strategy %s undeployed (reason=%s)", strategy_id, reason)
            return session

    async def pause(self, strategy_id: str) -> StrategySession | None:
        session_id = self._strategy_sessions.get(strategy_id)
        if not session_id:
            return None
        session = self._sessions[session_id]
        session.state = SessionState.PAUSED
        return session

    async def resume(self, strategy_id: str) -> StrategySession | None:
        session_id = self._strategy_sessions.get(strategy_id)
        if not session_id:
            return None
        session = self._sessions[session_id]
        session.state = SessionState.ACTIVE
        return session

    def get_session(self, strategy_id: str) -> StrategySession | None:
        session_id = self._strategy_sessions.get(strategy_id)
        return self._sessions.get(session_id) if session_id else None

    @property
    def active_sessions(self) -> list[StrategySession]:
        return [s for s in self._sessions.values() if s.state == SessionState.ACTIVE]

    @property
    def total_sessions(self) -> int:
        return len(self._sessions)
