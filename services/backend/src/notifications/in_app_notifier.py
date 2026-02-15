"""In-app WebSocket notifier for frontend updates.

Performance optimisations (Wave 4):
  - JSON serialised once, sent to all targets (avoids per-socket re-encode)
  - asyncio.gather for concurrent sends instead of sequential loop
  - Lock held only for structure mutations, not during I/O
"""
from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from fastapi import WebSocket


class InAppNotifier:
    # Connection limits
    MAX_TOTAL_CONNECTIONS = 500
    MAX_CONNECTIONS_PER_USER = 5

    def __init__(self) -> None:
        self._connections: dict[WebSocket, str] = {}
        self._channel_subscribers: dict[str, set[WebSocket]] = defaultdict(set)
        self._symbol_subscribers: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, username: str) -> None:
        async with self._lock:
            # Enforce total connection limit
            if len(self._connections) >= self.MAX_TOTAL_CONNECTIONS:
                raise ConnectionRefusedError(
                    f"Max total connections ({self.MAX_TOTAL_CONNECTIONS}) reached"
                )
            # Enforce per-user connection limit
            user_count = sum(1 for u in self._connections.values() if u == username)
            if user_count >= self.MAX_CONNECTIONS_PER_USER:
                raise ConnectionRefusedError(
                    f"Max connections per user ({self.MAX_CONNECTIONS_PER_USER}) reached"
                )
            self._connections[websocket] = username

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.pop(websocket, None)
            for subscribers in self._channel_subscribers.values():
                subscribers.discard(websocket)
            for subscribers in self._symbol_subscribers.values():
                subscribers.discard(websocket)

    async def subscribe_channel(self, websocket: WebSocket, channel: str) -> None:
        async with self._lock:
            self._channel_subscribers[channel].add(websocket)

    async def unsubscribe_channel(self, websocket: WebSocket, channel: str) -> None:
        async with self._lock:
            self._channel_subscribers[channel].discard(websocket)

    async def subscribe_symbols(self, websocket: WebSocket, symbols: Iterable[str]) -> None:
        async with self._lock:
            for symbol in symbols:
                self._symbol_subscribers[symbol].add(websocket)

    async def unsubscribe_symbols(self, websocket: WebSocket, symbols: Iterable[str]) -> None:
        async with self._lock:
            for symbol in symbols:
                self._symbol_subscribers[symbol].discard(websocket)

    async def broadcast_channel(self, channel: str, message: dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._channel_subscribers.get(channel, set()))
        await self._send_many(targets, message)

    async def broadcast_symbol(self, symbol: str, message: dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._symbol_subscribers.get(symbol, set()))
        await self._send_many(targets, message)

    async def broadcast_all(self, message: dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._connections.keys())
        await self._send_many(targets, message)

    async def broadcast_user(self, username: str, message: dict[str, Any]) -> None:
        async with self._lock:
            targets = [ws for ws, user in self._connections.items() if user == username]
        await self._send_many(targets, message)

    async def disconnect_user(self, username: str, code: int = 4001, reason: str = "session_revoked") -> int:
        async with self._lock:
            targets = [ws for ws, user in self._connections.items() if user == username]
        for ws in targets:
            try:
                await ws.close(code=code, reason=reason)
            except Exception:
                pass
            await self.disconnect(ws)
        return len(targets)

    async def _send_many(self, targets: list[WebSocket], message: dict[str, Any]) -> None:
        if not targets:
            return

        # Serialise once, send raw bytes to every socket (avoids N re-encodes)
        payload = json.dumps(message)

        async def _send(ws: WebSocket) -> WebSocket | None:
            try:
                await ws.send_text(payload)
                return None
            except Exception:
                return ws

        # Concurrent fan-out instead of sequential loop
        results = await asyncio.gather(*(_send(ws) for ws in targets))
        stale = [ws for ws in results if ws is not None]

        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections.pop(ws, None)
                    for subscribers in self._channel_subscribers.values():
                        subscribers.discard(ws)
                    for subscribers in self._symbol_subscribers.values():
                        subscribers.discard(ws)


    async def disconnect_all(self, code: int = 1001, reason: str = "server_shutdown") -> int:
        """Disconnect all active WebSocket connections. Returns count."""
        async with self._lock:
            connections = list(self._connections.keys())

        count = 0
        for ws in connections:
            try:
                await ws.close(code=code, reason=reason)
                count += 1
            except Exception:
                pass
            await self.disconnect(ws)
        return count


in_app_notifier = InAppNotifier()
