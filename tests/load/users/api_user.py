"""
API User - Simulates typical HTTP API usage patterns.

Tests:
- Authentication endpoints
- Strategy CRUD operations
- Broker status checks
- Orchestrator status polling
"""
from __future__ import annotations

import random

from faker import Faker
from locust import HttpUser, between, tag, task

fake = Faker()


class ApiUser(HttpUser):
    """Simulates a typical API user accessing various endpoints."""

    wait_time = between(1, 3)
    weight = 3  # Most common user type

    def on_start(self):
        """Login and get auth token on user start."""
        self.token = None
        self.strategies = []
        self._login()

    def _login(self):
        """Authenticate and store token."""
        response = self.client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "admin123"},
            name="/auth/login",
        )
        if response.status_code == 200:
            data = response.json()
            self.token = data.get("access_token")

    def _auth_headers(self) -> dict:
        """Get authorization headers."""
        if self.token:
            return {"Authorization": f"Bearer {self.token}"}
        return {}

    # ----------------------------------------------------------------
    # Authentication tasks
    # ----------------------------------------------------------------

    @task(1)
    @tag("auth")
    def get_me(self):
        """Get current user info."""
        self.client.get(
            "/api/v1/auth/me",
            headers=self._auth_headers(),
            name="/auth/me",
        )

    # ----------------------------------------------------------------
    # Strategy tasks
    # ----------------------------------------------------------------

    @task(5)
    @tag("strategies")
    def list_strategies(self):
        """List all strategies."""
        response = self.client.get(
            "/api/v1/strategies",
            headers=self._auth_headers(),
            name="/strategies",
        )
        if response.status_code == 200:
            self.strategies = response.json()

    @task(2)
    @tag("strategies")
    def get_strategy(self):
        """Get a specific strategy."""
        if not self.strategies:
            return

        strategy = random.choice(self.strategies)
        self.client.get(
            f"/api/v1/strategies/{strategy['id']}",
            headers=self._auth_headers(),
            name="/strategies/[id]",
        )

    # ----------------------------------------------------------------
    # Broker tasks
    # ----------------------------------------------------------------

    @task(3)
    @tag("brokers")
    def list_brokers(self):
        """List all broker connections."""
        self.client.get(
            "/api/v1/brokers",
            headers=self._auth_headers(),
            name="/brokers",
        )

    @task(1)
    @tag("brokers")
    def get_broker_status(self):
        """Get status of a specific broker."""
        brokers = ["fyers", "zerodha", "upstox", "shoonya"]
        broker = random.choice(brokers)
        self.client.get(
            f"/api/v1/brokers/{broker}",
            headers=self._auth_headers(),
            name="/brokers/[name]",
        )

    # ----------------------------------------------------------------
    # Orchestrator tasks
    # ----------------------------------------------------------------

    @task(4)
    @tag("orchestrator")
    def get_orchestrator_status(self):
        """Get orchestrator status (common polling endpoint)."""
        self.client.get(
            "/api/v1/orchestrator/status",
            headers=self._auth_headers(),
            name="/orchestrator/status",
        )

    # ----------------------------------------------------------------
    # Trading tasks (read-only)
    # ----------------------------------------------------------------

    @task(3)
    @tag("trading")
    def list_orders(self):
        """List recent orders."""
        self.client.get(
            "/api/v1/trading/orders",
            headers=self._auth_headers(),
            name="/trading/orders",
        )

    @task(3)
    @tag("trading")
    def list_positions(self):
        """List open positions."""
        self.client.get(
            "/api/v1/trading/positions",
            headers=self._auth_headers(),
            name="/trading/positions",
        )

    # ----------------------------------------------------------------
    # Health check
    # ----------------------------------------------------------------

    @task(1)
    @tag("health")
    def health_check(self):
        """Check API health."""
        self.client.get("/health", name="/health")
