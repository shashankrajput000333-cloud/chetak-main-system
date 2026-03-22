"""Session registry for paper trading engines."""

from __future__ import annotations

import logging
import time
from typing import Any

from chetak_config_common.clock import now_ms

from .engine import PaperTradingEngine, PaperTradingResult

logger = logging.getLogger(__name__)


class SessionRegistry:
    """In-memory registry of active paper trading sessions.

    Thread-safe for asyncio (single event loop, no locks needed).
    """

    def __init__(self) -> None:
        self._sessions: dict[str, PaperTradingEngine] = {}
        self._metadata: dict[str, dict[str, Any]] = {}

    async def create_session(
        self,
        strategy_name: str,
        symbols: list[str],
        strategy_params: dict[str, Any] | None = None,
        initial_capital: float = 1_000_000.0,
        redis_url: str = "redis://pulse:6379",
    ) -> PaperTradingEngine:
        """Create and start a new paper trading session."""
        session_id = f"paper_{now_ms()}"
        engine = PaperTradingEngine(
            session_id=session_id,
            initial_capital=initial_capital,
            redis_url=redis_url,
        )
        await engine.start(
            strategy_name=strategy_name,
            strategy_params=strategy_params or {},
            symbols=symbols,
        )
        self._sessions[session_id] = engine
        self._metadata[session_id] = {
            "strategy_name": strategy_name,
            "symbols": symbols,
            "created_at": time.time(),
        }
        logger.info("Paper trading session created: %s", session_id)
        return engine

    def get_session(self, session_id: str) -> PaperTradingEngine | None:
        """Get a session by ID."""
        return self._sessions.get(session_id)

    async def stop_session(self, session_id: str) -> PaperTradingResult | None:
        """Stop and remove a session. Returns result or None if not found."""
        engine = self._sessions.pop(session_id, None)
        self._metadata.pop(session_id, None)
        if engine is None:
            return None
        result = await engine.stop()
        logger.info("Paper trading session stopped: %s", session_id)
        return result

    def list_sessions(self) -> list[dict[str, Any]]:
        """List all active sessions with metadata."""
        result = []
        for sid, engine in self._sessions.items():
            meta = self._metadata.get(sid, {})
            status = engine.get_status()
            status.update(meta)
            result.append(status)
        return result

    async def stop_all(self) -> None:
        """Stop all sessions (for shutdown)."""
        for sid in list(self._sessions.keys()):
            await self.stop_session(sid)


# Module-level singleton
session_registry = SessionRegistry()
