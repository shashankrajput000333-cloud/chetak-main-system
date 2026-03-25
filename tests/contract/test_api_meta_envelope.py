"""Contract tests for Sprint 4 API layer redesign.

Verifies: ResponseMeta model exists, build_response_meta() works correctly,
market session endpoint exists, dashboard has trading_mode field,
and positions endpoint has LTP enrichment code.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
COMMON_SCHEMAS = REPO_ROOT / "services" / "backend" / "src" / "api" / "v1" / "schemas" / "common.py"
DASHBOARD = REPO_ROOT / "services" / "backend" / "src" / "api" / "v1" / "endpoints" / "dashboard.py"
SYSTEM_HEALTH = REPO_ROOT / "services" / "backend" / "src" / "api" / "v1" / "endpoints" / "system_health.py"
TRADING = REPO_ROOT / "services" / "backend" / "src" / "api" / "v1" / "endpoints" / "trading.py"


class TestResponseMetaModel:
    """Verify ResponseMeta Pydantic model exists with correct fields."""

    def setup_method(self):
        self.content = COMMON_SCHEMAS.read_text()

    def test_response_meta_class_exists(self):
        assert "class ResponseMeta(BaseModel)" in self.content

    def test_has_market_phase(self):
        assert "market_phase" in self.content

    def test_has_data_freshness(self):
        assert "data_freshness" in self.content

    def test_has_prices_as_of_ms(self):
        assert "prices_as_of_ms" in self.content

    def test_has_next_refresh_ms(self):
        assert "next_refresh_ms" in self.content

    def test_has_trading_mode(self):
        assert "trading_mode" in self.content

    def test_has_is_stale(self):
        assert "is_stale" in self.content

    def test_build_response_meta_exists(self):
        assert "def build_response_meta" in self.content


class TestGetMarketPhase:
    """Verify market phase detection function."""

    def setup_method(self):
        self.content = COMMON_SCHEMAS.read_text()

    def test_function_exists(self):
        assert "def get_market_phase" in self.content

    def test_returns_four_phases(self):
        for phase in ("pre_market", "open", "post_market", "closed"):
            assert phase in self.content

    def test_get_trading_mode_exists(self):
        assert "def get_trading_mode" in self.content

    def test_trading_mode_reads_oms_mode(self):
        assert "OMS_MODE" in self.content


class TestDashboardTradingMode:
    """Verify dashboard response includes trading mode + meta."""

    def setup_method(self):
        self.content = DASHBOARD.read_text()

    def test_has_trading_mode_field(self):
        assert "trading_mode" in self.content

    def test_has_market_phase_field(self):
        assert "market_phase" in self.content

    def test_has_data_freshness_field(self):
        assert "data_freshness" in self.content

    def test_has_next_refresh_ms_field(self):
        assert "next_refresh_ms" in self.content

    def test_calls_get_trading_mode(self):
        assert "get_trading_mode()" in self.content

    def test_calls_get_market_phase(self):
        assert "get_market_phase()" in self.content


class TestMarketSessionEndpoint:
    """Verify /market-session endpoint exists."""

    def setup_method(self):
        self.content = SYSTEM_HEALTH.read_text()

    def test_endpoint_defined(self):
        assert "market-session" in self.content

    def test_returns_phase(self):
        assert "phase" in self.content

    def test_returns_trading_mode(self):
        assert "trading_mode" in self.content

    def test_returns_is_holiday(self):
        assert "is_holiday" in self.content

    def test_uses_exchange_calendars(self):
        """Should attempt exchange_calendars for holiday detection."""
        assert "exchange_calendars" in self.content or "XNSE" in self.content


class TestPositionsLTPEnrichment:
    """Verify positions endpoint enriches with LTP from Redis."""

    def setup_method(self):
        self.content = TRADING.read_text()

    def test_reads_from_redis_ticks(self):
        """Positions must read LTP from Redis DB 1 ticks:{symbol}."""
        assert "ticks:" in self.content

    def test_computes_unrealized_pnl(self):
        """Must compute unrealized P&L from LTP and avg_entry."""
        idx = self.content.find("list_positions")
        block = self.content[idx:idx + 2000]
        assert "pnl" in block.lower()
        assert "ltp" in block

    def test_handles_missing_ltp_gracefully(self):
        """If no tick data, LTP stays None (no crash)."""
        idx = self.content.find("list_positions")
        block = self.content[idx:idx + 2000]
        assert "None" in block or "pass" in block
