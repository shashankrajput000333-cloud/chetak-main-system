"""
Chetak Trading Platform - Locust Load Testing Entry Point.

Usage:
    # Run with web UI
    locust -f locustfile.py --host=http://localhost:8000

    # Headless mode (CI)
    locust -f locustfile.py --host=http://localhost:8000 --headless -u 100 -r 10 -t 5m

    # Run specific user types
    locust -f locustfile.py --host=http://localhost:8000 ApiUser

Environment variables:
    LOCUST_HOST: Base URL for the API (default: http://localhost:8000)
    LOCUST_USERS: Number of users (default: 10)
    LOCUST_SPAWN_RATE: Users to spawn per second (default: 2)
"""
from __future__ import annotations

import os
from locust import events

# Import user classes
from users.api_user import ApiUser
from users.ws_user import WebSocketUser
from users.oms_user import OMSUser


# Test configuration
TEST_HOST = os.environ.get("LOCUST_HOST", "http://localhost:8000")


@events.init_command_line_parser.add_listener
def add_custom_arguments(parser):
    """Add custom command line arguments."""
    parser.add_argument(
        "--scenario",
        type=str,
        default="mixed",
        choices=["api", "ws", "oms", "mixed"],
        help="Which test scenario to run",
    )
    parser.add_argument(
        "--think-time",
        type=float,
        default=1.0,
        help="Think time between requests (seconds)",
    )


@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    """Called when a test starts."""
    print(f"\n{'='*60}")
    print(f"Chetak Load Test Starting")
    print(f"Host: {environment.host}")
    print(f"Users: {environment.parsed_options.num_users if hasattr(environment.parsed_options, 'num_users') else 'N/A'}")
    print(f"{'='*60}\n")


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    """Called when a test stops."""
    print(f"\n{'='*60}")
    print("Chetak Load Test Complete")
    print(f"{'='*60}\n")


# Export user classes for Locust to discover
__all__ = ["ApiUser", "WebSocketUser", "OMSUser"]
