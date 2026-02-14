"""In-app WebSocket notifier for frontend updates."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from fastapi import WebSocket


class InAppNotifier:
    def __init__(self) -> None:
        self._connections: dict[WebSocket, str] = {}
        self._channel_subscribers: dict[str, set[WebSocket]] = defaultdict(set)
        self._symbol_subscribers: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, username: str) -> None:
        async with self._lock:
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
        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections.pop(ws, None)
                    for subscribers in self._channel_subscribers.values():
                        subscribers.discard(ws)
                    for subscribers in self._symbol_subscribers.values():
                        subscribers.discard(ws)


in_app_notifier = InAppNotifier()
