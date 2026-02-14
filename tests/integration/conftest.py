"""Shared fixtures for cross-service integration tests.

These tests require Docker Compose services running:
  docker compose -f infrastructure/docker/docker-compose.yml up -d timescaledb redis kafka

Usage:
  cd main-system && pytest tests/integration/ -v -m integration
"""

from __future__ import annotations

import asyncio
import os
from typing import AsyncGenerator

import pytest


@pytest.fixture(scope="session")
def event_loop():
    """Create a session-scoped event loop for async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def db_url() -> str:
    """TimescaleDB connection URL (Pod 1)."""
    return os.getenv(
        "TEST_DATABASE_URL",
        "postgresql+asyncpg://chetak:chetak_dev@localhost:5432/trading_db",
    )


@pytest.fixture(scope="session")
def redis_url() -> str:
    """Redis connection URL (Pod 2)."""
    return os.getenv("TEST_REDIS_URL", "redis://localhost:6379/15")


@pytest.fixture(scope="session")
def kafka_bootstrap() -> str:
    """Kafka bootstrap server (Pod 3)."""
    return os.getenv("TEST_KAFKA_BOOTSTRAP", "localhost:9092")


# Mark all tests in this directory as integration tests
def pytest_collection_modifyitems(items):
    for item in items:
        if "integration" in str(item.fspath):
            item.add_marker(pytest.mark.integration)
