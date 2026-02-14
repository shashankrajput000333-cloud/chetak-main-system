"""StrategyManager -- deploy/undeploy lifecycle for strategies.

Manages strategy sessions:
  pending -> deploying -> active -> paused -> stopping -> stopped

Each deployment creates a session_id and coordinates with:
  * Subscription Coordinator (symbol subscriptions via MDF)
  * Broker Selector (which broker to route orders to)
  * Conflict Resolver (handle symbol conflicts between strategies)
"""
from __future__ import annotations
import logging
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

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
    def __init__(self):
        self._sessions: dict[str, StrategySession] = {}
        self._strategy_sessions: dict[str, str] = {}  # strategy_id -> session_id
    
    async def deploy(self, strategy_id: str, symbols: list[str], broker: str = "", params: dict[str, Any] | None = None) -> StrategySession:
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
        
        # TODO: Coordinate with SubscriptionCoordinator and BrokerSelector
        session.state = SessionState.ACTIVE
        logger.info("Strategy %s deployed (session=%s)", strategy_id, session_id)
        return session
    
    async def undeploy(self, strategy_id: str, reason: str = "") -> StrategySession | None:
        session_id = self._strategy_sessions.get(strategy_id)
        if not session_id:
            return None
        session = self._sessions[session_id]
        session.state = SessionState.STOPPING
        # TODO: Wait for quiescence, unsubscribe symbols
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
