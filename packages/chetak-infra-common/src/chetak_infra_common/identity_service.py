"""Centralized Identity & Session Service.

Provides single-source-of-truth broker credential management with
token leasing, proactive refresh, and rate-limit protection.

Usage::

    identity = IdentityService(redis_manager)
    await identity.start()
    token = await identity.lease_token("zerodha", ttl=3600)
    await identity.stop()
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

__all__ = ["IdentityService", "BrokerSession"]


@dataclass
class BrokerSession:
    """Active broker session state."""

    broker: str
    access_token: str
    refresh_token: str = ""
    expires_at: float = 0.0  # epoch seconds
    leased_by: str = ""      # pod/service that leased this token
    lease_until: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_expired(self) -> bool:
        return time.time() > self.expires_at if self.expires_at > 0 else False

    @property
    def should_refresh(self) -> bool:
        """True if token expires within 60 minutes (proactive refresh)."""
        if self.expires_at <= 0:
            return False
        return time.time() > (self.expires_at - 3600)

    def to_dict(self) -> dict[str, Any]:
        return {
            "broker": self.broker,
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.expires_at,
            "leased_by": self.leased_by,
            "lease_until": self.lease_until,
            "metadata": json.dumps(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BrokerSession:
        meta = data.get("metadata", "{}")
        if isinstance(meta, str):
            meta = json.loads(meta) if meta else {}
        return cls(
            broker=data.get("broker", ""),
            access_token=data.get("access_token", ""),
            refresh_token=data.get("refresh_token", ""),
            expires_at=float(data.get("expires_at", 0)),
            leased_by=data.get("leased_by", ""),
            lease_until=float(data.get("lease_until", 0)),
            metadata=meta,
        )


# Type alias for credential refresher callbacks
RefreshCallback = Callable[[str], Coroutine[Any, Any, dict[str, str]]]


class IdentityService:
    """Centralized broker token management.

    Features:
        - Token leasing: pods lease tokens for a specific duration
        - Proactive refresh: 60 min before expiry via background worker
        - Rate-limit protection: serialized login calls per broker
        - Redis-backed persistence: survives pod restarts

    Args:
        redis_manager: Shared RedisManager instance
        db_index: Redis database index for identity data (default 2)
    """

    KEY_PREFIX = "identity:session:"
    LOCK_PREFIX = "identity:lock:"
    CHANNEL = "identity:token_refreshed"

    def __init__(self, redis_manager, db_index: int = 2) -> None:
        self._redis_manager = redis_manager
        self._db_index = db_index
        self._refreshers: dict[str, RefreshCallback] = {}
        self._refresh_task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self._broker_locks: dict[str, asyncio.Lock] = {}

    def register_refresher(self, broker: str, callback: RefreshCallback) -> None:
        """Register a refresh callback for a broker.

        The callback receives the broker name and must return a dict with
        at least ``access_token`` and optionally ``refresh_token`` and
        ``expires_at``.
        """
        self._refreshers[broker] = callback
        self._broker_locks.setdefault(broker, asyncio.Lock())
        logger.info("Registered credential refresher for %s", broker)

    async def start(self) -> None:
        """Start the background refresh worker."""
        self._stop_event.clear()
        self._refresh_task = asyncio.create_task(
            self._refresh_loop(), name="identity-refresh-worker"
        )
        logger.info("IdentityService started")

    async def stop(self) -> None:
        """Stop the background refresh worker."""
        self._stop_event.set()
        if self._refresh_task:
            self._refresh_task.cancel()
            try:
                await self._refresh_task
            except asyncio.CancelledError:
                pass
        logger.info("IdentityService stopped")

    async def lease_token(
        self, broker: str, leased_by: str = "", ttl: int = 3600
    ) -> str:
        """Lease a broker token for a specific duration.

        Returns the access token string.  If the token is expired or
        missing, triggers an immediate refresh.
        """
        r = await self._redis_manager.get(self._db_index)
        key = f"{self.KEY_PREFIX}{broker}"
        raw = await r.hgetall(key)

        if raw:
            session = BrokerSession.from_dict(
                {k.decode() if isinstance(k, bytes) else k:
                 v.decode() if isinstance(v, bytes) else v
                 for k, v in raw.items()}
            )
            if not session.is_expired and session.access_token:
                # Update lease info
                session.leased_by = leased_by
                session.lease_until = time.time() + ttl
                await r.hset(key, mapping={
                    "leased_by": leased_by,
                    "lease_until": str(session.lease_until),
                })
                return session.access_token

        # Token missing or expired — force refresh
        logger.warning("Token for %s is missing or expired, forcing refresh", broker)
        session = await self._refresh_broker(broker)
        if session:
            session.leased_by = leased_by
            session.lease_until = time.time() + ttl
            await self._persist_session(session)
            return session.access_token
        return ""

    async def store_session(self, session: BrokerSession) -> None:
        """Store a broker session (e.g. after initial login)."""
        await self._persist_session(session)
        # Notify listeners (e.g. forge) of the new/updated token
        r = await self._redis_manager.get(self._db_index)
        await r.publish(self.CHANNEL, json.dumps({
            "broker": session.broker, "refreshed_at": time.time(),
        }))
        logger.info("Stored session for %s (expires_at=%s)", session.broker, session.expires_at)

    async def get_session(self, broker: str) -> BrokerSession | None:
        """Retrieve current session for a broker."""
        r = await self._redis_manager.get(self._db_index)
        raw = await r.hgetall(f"{self.KEY_PREFIX}{broker}")
        if not raw:
            return None
        return BrokerSession.from_dict(
            {k.decode() if isinstance(k, bytes) else k:
             v.decode() if isinstance(v, bytes) else v
             for k, v in raw.items()}
        )

    async def get_active_sessions(self) -> dict[str, BrokerSession]:
        """Return all active (non-expired) sessions."""
        r = await self._redis_manager.get(self._db_index)
        sessions: dict[str, BrokerSession] = {}
        # Scan for identity:session:* keys
        async for key in r.scan_iter(f"{self.KEY_PREFIX}*"):
            raw = await r.hgetall(key)
            if raw:
                session = BrokerSession.from_dict(
                    {k.decode() if isinstance(k, bytes) else k:
                     v.decode() if isinstance(v, bytes) else v
                     for k, v in raw.items()}
                )
                if not session.is_expired:
                    sessions[session.broker] = session
        return sessions

    async def revoke_session(self, broker: str) -> None:
        """Revoke/delete a broker session."""
        r = await self._redis_manager.get(self._db_index)
        await r.delete(f"{self.KEY_PREFIX}{broker}")
        logger.info("Revoked session for %s", broker)

    # ── Internal ──────────────────────────────────────────────────

    async def _persist_session(self, session: BrokerSession) -> None:
        r = await self._redis_manager.get(self._db_index)
        key = f"{self.KEY_PREFIX}{session.broker}"
        mapping = {k: str(v) for k, v in session.to_dict().items()}
        await r.hset(key, mapping=mapping)
        # Set key TTL to 2x expiry window for safety
        if session.expires_at > 0:
            ttl = max(int(session.expires_at - time.time()) * 2, 7200)
            await r.expire(key, ttl)

    async def _refresh_broker(self, broker: str) -> BrokerSession | None:
        """Refresh credentials for a single broker with lock protection."""
        refresher = self._refreshers.get(broker)
        if not refresher:
            logger.warning("No refresher registered for %s", broker)
            return None

        lock = self._broker_locks.setdefault(broker, asyncio.Lock())
        async with lock:
            try:
                creds = await refresher(broker)
                session = BrokerSession(
                    broker=broker,
                    access_token=creds.get("access_token", ""),
                    refresh_token=creds.get("refresh_token", ""),
                    expires_at=float(creds.get("expires_at", time.time() + 86400)),
                )
                await self._persist_session(session)
                # Notify all pods of the refresh
                r = await self._redis_manager.get(self._db_index)
                await r.publish(self.CHANNEL, json.dumps({
                    "broker": broker, "refreshed_at": time.time()
                }))
                logger.info("Refreshed credentials for %s", broker)
                return session
            except Exception:
                logger.exception("Failed to refresh credentials for %s", broker)
                return None

    async def _refresh_loop(self) -> None:
        """Background worker that proactively refreshes expiring tokens."""
        while not self._stop_event.is_set():
            try:
                sessions = await self.get_active_sessions()
                for broker, session in sessions.items():
                    if session.should_refresh:
                        logger.info(
                            "Proactive refresh for %s (expires in %.0fs)",
                            broker,
                            session.expires_at - time.time(),
                        )
                        await self._refresh_broker(broker)
            except Exception:
                logger.exception("Error in identity refresh loop")

            # Check every 5 minutes
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(), timeout=300.0
                )
                break  # Stop event set
            except TimeoutError:
                continue
