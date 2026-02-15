"""
WebSocket User - Simulates WebSocket connections for real-time data.

Tests:
- WebSocket connection establishment
- Subscription to market data
- Heartbeat handling
- Reconnection behavior
"""
from __future__ import annotations

import json
import time
import random
from locust import User, task, between, events
import websocket
import gevent


class WebSocketClient:
    """WebSocket client wrapper for Locust."""

    def __init__(self, host: str, user: "WebSocketUser"):
        self.host = host.replace("http://", "ws://").replace("https://", "wss://")
        self.user = user
        self.ws = None
        self.connected = False
        self._message_count = 0
        self._greenlet = None

    def connect(self, path: str = "/ws") -> bool:
        """Establish WebSocket connection."""
        url = f"{self.host}{path}"
        start_time = time.time()

        try:
            self.ws = websocket.create_connection(
                url,
                timeout=10,
                header={"Authorization": f"Bearer {self.user.token}"},
            )
            self.connected = True

            # Report success to Locust
            total_time = int((time.time() - start_time) * 1000)
            events.request.fire(
                request_type="WebSocket",
                name="ws_connect",
                response_time=total_time,
                response_length=0,
                exception=None,
                context={},
            )

            # Start message receiver greenlet
            self._greenlet = gevent.spawn(self._receive_messages)

            return True

        except Exception as e:
            total_time = int((time.time() - start_time) * 1000)
            events.request.fire(
                request_type="WebSocket",
                name="ws_connect",
                response_time=total_time,
                response_length=0,
                exception=e,
                context={},
            )
            return False

    def send(self, message: dict, name: str = "ws_send"):
        """Send a message over WebSocket."""
        if not self.connected or not self.ws:
            return

        start_time = time.time()
        try:
            self.ws.send(json.dumps(message))
            total_time = int((time.time() - start_time) * 1000)
            events.request.fire(
                request_type="WebSocket",
                name=name,
                response_time=total_time,
                response_length=len(json.dumps(message)),
                exception=None,
                context={},
            )
        except Exception as e:
            total_time = int((time.time() - start_time) * 1000)
            events.request.fire(
                request_type="WebSocket",
                name=name,
                response_time=total_time,
                response_length=0,
                exception=e,
                context={},
            )

    def _receive_messages(self):
        """Background task to receive WebSocket messages."""
        while self.connected and self.ws:
            try:
                message = self.ws.recv()
                if message:
                    self._message_count += 1
                    events.request.fire(
                        request_type="WebSocket",
                        name="ws_receive",
                        response_time=0,
                        response_length=len(message),
                        exception=None,
                        context={},
                    )
            except websocket.WebSocketConnectionClosedException:
                self.connected = False
                break
            except Exception:
                break

    def close(self):
        """Close WebSocket connection."""
        self.connected = False
        if self._greenlet:
            self._greenlet.kill()
        if self.ws:
            try:
                self.ws.close()
            except Exception:
                pass


class WebSocketUser(User):
    """Simulates a user with persistent WebSocket connection."""

    wait_time = between(0.5, 2)
    weight = 2

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.token = None
        self.ws_client = None
        self.subscribed_symbols = []

    def on_start(self):
        """Login and establish WebSocket connection."""
        self._login()
        self._connect_websocket()

    def on_stop(self):
        """Close WebSocket on user stop."""
        if self.ws_client:
            self.ws_client.close()

    def _login(self):
        """Get auth token via HTTP."""
        from locust.clients import HttpSession
        http = HttpSession(
            base_url=self.host,
            request_event=events.request,
            user=self,
        )
        response = http.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "admin123"},
            name="/auth/login",
        )
        if response.status_code == 200:
            self.token = response.json().get("access_token")

    def _connect_websocket(self):
        """Connect to WebSocket endpoint."""
        self.ws_client = WebSocketClient(self.host, self)
        self.ws_client.connect("/ws")

    @task(5)
    def subscribe_symbol(self):
        """Subscribe to a market data symbol."""
        if not self.ws_client or not self.ws_client.connected:
            self._connect_websocket()
            return

        symbols = ["RELIANCE", "TCS", "INFY", "HDFC", "ICICIBANK", "SBIN", "AXISBANK"]
        symbol = random.choice(symbols)

        if symbol not in self.subscribed_symbols:
            self.subscribed_symbols.append(symbol)
            self.ws_client.send(
                {"type": "subscribe", "symbol": symbol},
                name="ws_subscribe",
            )

    @task(1)
    def unsubscribe_symbol(self):
        """Unsubscribe from a symbol."""
        if not self.ws_client or not self.subscribed_symbols:
            return

        symbol = random.choice(self.subscribed_symbols)
        self.subscribed_symbols.remove(symbol)
        self.ws_client.send(
            {"type": "unsubscribe", "symbol": symbol},
            name="ws_unsubscribe",
        )

    @task(2)
    def send_heartbeat(self):
        """Send heartbeat/ping."""
        if not self.ws_client or not self.ws_client.connected:
            return

        self.ws_client.send({"type": "ping"}, name="ws_ping")
