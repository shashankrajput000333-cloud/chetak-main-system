"""Tests for ChetakBaseSettings."""

import pytest

from chetak_config_common.base import ChetakBaseSettings


def test_default_values() -> None:
    """Default settings match architecture."""
    settings = ChetakBaseSettings()
    assert settings.redis_url == "redis://redis:6379"
    assert settings.redis_tick_db == 1
    assert settings.kafka_bootstrap_servers == "kafka:9092"
    assert settings.kafka_ticks_topic == "market-data.ticks"
    assert settings.postgres_url == "postgresql://chetak:change-me-local@timescaledb:5432/trading_db"
