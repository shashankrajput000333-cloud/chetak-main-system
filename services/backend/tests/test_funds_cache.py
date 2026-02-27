"""Tests for FundsCache — broker funds caching with TTL."""
from __future__ import annotations

from src.oms.funds_cache import FundsCache


class TestFundsCache:
    def test_default_capital_without_broker(self):
        cache = FundsCache(default_capital=2_000_000.0)
        assert cache.available_capital == 2_000_000.0

    def test_updates_from_broker_funds(self):
        cache = FundsCache(default_capital=2_000_000.0)
        cache.update(available_cash=1_500_000.0, used_margin=500_000.0, total_balance=2_000_000.0)
        assert cache.available_capital == 1_500_000.0

    def test_stale_cache_returns_last_known(self):
        cache = FundsCache(default_capital=2_000_000.0, ttl_seconds=0.0)
        cache.update(available_cash=1_200_000.0, used_margin=800_000.0, total_balance=2_000_000.0)
        assert cache.is_stale
        assert cache.available_capital == 1_200_000.0  # stale but not default

    def test_fresh_cache_not_stale(self):
        cache = FundsCache(default_capital=2_000_000.0, ttl_seconds=60.0)
        cache.update(available_cash=1_000_000.0, used_margin=1_000_000.0, total_balance=2_000_000.0)
        assert not cache.is_stale
