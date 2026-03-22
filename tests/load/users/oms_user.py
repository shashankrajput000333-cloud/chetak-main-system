"""
OMS User - Simulates high-frequency order management operations.

Tests:
- Order placement throughput
- Order cancellation
- Position queries under load
- Concurrent order operations
"""
from __future__ import annotations

import random

from faker import Faker
from locust import HttpUser, between, tag, task

fake = Faker()


class OMSUser(HttpUser):
    """Simulates high-frequency trading operations."""

    wait_time = between(0.1, 0.5)  # Fast operations
    weight = 1  # Less common but high intensity

    # Trading configuration
    SYMBOLS = ["RELIANCE", "TCS", "INFY", "HDFC", "ICICIBANK", "SBIN", "AXISBANK", "HDFCBANK", "KOTAKBANK", "LT"]
    ORDER_TYPES = ["market", "limit"]
    SIDES = ["buy", "sell"]

    def on_start(self):
        """Login and initialize trading state."""
        self.token = None
        self.trading_pin = "1234"  # Default test PIN
        self.active_orders = []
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
        """Get authorization headers with trading PIN."""
        headers = {}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        headers["X-Trading-PIN"] = self.trading_pin
        return headers

    def _generate_order(self) -> dict:
        """Generate a random order."""
        symbol = random.choice(self.SYMBOLS)
        side = random.choice(self.SIDES)
        order_type = random.choice(self.ORDER_TYPES)
        quantity = random.choice([10, 25, 50, 100, 200])

        order = {
            "symbol": symbol,
            "side": side,
            "quantity": quantity,
            "order_type": order_type,
        }

        if order_type == "limit":
            # Generate a reasonable price in paisa
            base_price = random.randint(100000, 500000)  # Rs 1000 to Rs 5000
            order["price_paisa"] = base_price

        return order

    # ----------------------------------------------------------------
    # Order placement tasks (high frequency)
    # ----------------------------------------------------------------

    @task(10)
    @tag("oms", "orders")
    def place_order(self):
        """Place a new order."""
        order = self._generate_order()

        response = self.client.post(
            "/api/v1/trading/orders",
            json=order,
            headers=self._auth_headers(),
            name="/trading/orders [POST]",
        )

        if response.status_code == 201:
            data = response.json()
            if data.get("id"):
                self.active_orders.append(data["id"])
                # Keep list manageable
                if len(self.active_orders) > 100:
                    self.active_orders = self.active_orders[-50:]

    @task(3)
    @tag("oms", "orders")
    def cancel_order(self):
        """Cancel an active order."""
        if not self.active_orders:
            return

        order_id = random.choice(self.active_orders)

        response = self.client.delete(
            f"/api/v1/trading/orders/{order_id}",
            headers=self._auth_headers(),
            name="/trading/orders/[id] [DELETE]",
        )

        if response.status_code in (200, 204, 404):
            # Remove from tracking regardless of outcome
            if order_id in self.active_orders:
                self.active_orders.remove(order_id)

    @task(2)
    @tag("oms", "orders")
    def get_order(self):
        """Get a specific order status."""
        if not self.active_orders:
            return

        order_id = random.choice(self.active_orders)
        self.client.get(
            f"/api/v1/trading/orders/{order_id}",
            headers=self._auth_headers(),
            name="/trading/orders/[id] [GET]",
        )

    # ----------------------------------------------------------------
    # Position tasks
    # ----------------------------------------------------------------

    @task(5)
    @tag("oms", "positions")
    def list_positions(self):
        """List all positions."""
        self.client.get(
            "/api/v1/trading/positions",
            headers=self._auth_headers(),
            name="/trading/positions",
        )

    @task(1)
    @tag("oms", "positions")
    def close_position(self):
        """Close a position (simulated)."""
        symbol = random.choice(self.SYMBOLS)
        self.client.post(
            f"/api/v1/trading/positions/{symbol}/close",
            headers=self._auth_headers(),
            name="/trading/positions/[symbol]/close",
        )

    # ----------------------------------------------------------------
    # Order list (for monitoring)
    # ----------------------------------------------------------------

    @task(3)
    @tag("oms", "orders")
    def list_orders(self):
        """List all orders."""
        self.client.get(
            "/api/v1/trading/orders",
            headers=self._auth_headers(),
            name="/trading/orders [GET]",
        )

    # ----------------------------------------------------------------
    # Burst operations
    # ----------------------------------------------------------------

    @task(1)
    @tag("oms", "burst")
    def burst_orders(self):
        """Place multiple orders in quick succession."""
        for _ in range(5):
            order = self._generate_order()
            response = self.client.post(
                "/api/v1/trading/orders",
                json=order,
                headers=self._auth_headers(),
                name="/trading/orders [BURST]",
            )
            if response.status_code == 201:
                data = response.json()
                if data.get("id"):
                    self.active_orders.append(data["id"])
