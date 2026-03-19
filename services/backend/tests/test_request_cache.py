"""Tests for request-level caching."""
from __future__ import annotations

import pytest

from src.core.request_cache import CacheControl


class TestCacheControl:
    def test_default_values(self):
        cc = CacheControl()
        assert cc.ttl == 10
        assert cc.key_prefix == ""
        assert cc.vary_on_user is False

    def test_custom_values(self):
        cc = CacheControl(ttl=60, key_prefix="dashboard", vary_on_user=True)
        assert cc.ttl == 60
        assert cc.key_prefix == "dashboard"
        assert cc.vary_on_user is True
