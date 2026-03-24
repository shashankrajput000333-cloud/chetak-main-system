"""Tests for EngineConfig realistic defaults (paper trading realism)."""
from __future__ import annotations


class TestRealisticDefaults:
    """Fix 2: Verify config defaults are realistic for Rs 20K paper account."""

    def test_max_position_size_is_five(self):
        from src.config import EngineConfig
        config = EngineConfig()
        assert config.max_position_size == 5

    def test_max_order_value_is_five_thousand(self):
        from src.config import EngineConfig
        config = EngineConfig()
        assert config.max_order_value == 5_000.0

    def test_max_exposure_is_ten_thousand(self):
        from src.config import EngineConfig
        config = EngineConfig()
        assert config.max_exposure == 10_000.0

    def test_paper_capital_is_twenty_thousand(self):
        from src.config import EngineConfig
        config = EngineConfig()
        assert config.paper_capital == 20_000.0
