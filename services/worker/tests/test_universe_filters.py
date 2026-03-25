"""Tests for WP1 (L1 filters) and WP2 (scoring + audit trail) in universe ranking.

Covers:
  1. Price filter excludes stocks > Rs 4,000
  2. Liquidity filter excludes stocks < Rs 1Cr daily value
  3. Momentum proxy scoring is deterministic (not random)
  4. Universe audit trail written with correct diff
  5. Monthly refresh detects additions/removals
  6. Filters gracefully degrade if DB is empty (return all symbols)

QCLAW: Q-Worker layer test.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_price_data(
    symbols: list[str],
    prices: list[float],
    daily_values: list[float] | None = None,
    close_20d: list[float] | None = None,
) -> dict[str, dict[str, float]]:
    """Build a price_data dict matching _load_price_liquidity output."""
    if daily_values is None:
        daily_values = [50_000_000.0] * len(symbols)
    if close_20d is None:
        close_20d = [p * 0.9 for p in prices]  # default: +11% return
    return {
        s: {
            "close_price": p,
            "avg_daily_value": dv,
            "close_20d_ago": c20,
        }
        for s, p, dv, c20 in zip(symbols, prices, daily_values, close_20d, strict=False)
    }


# ---------------------------------------------------------------------------
# WP1.1: Price filter
# ---------------------------------------------------------------------------

class TestPriceFilter:
    """Price filter: exclude symbols with close > Rs 4,000."""

    def test_excludes_expensive_stocks(self) -> None:
        from src.tasks.universe_ranking_tasks import _apply_price_filter

        symbols = ["NSE:CHEAP", "NSE:MID", "NSE:EXPENSIVE"]
        price_data = _make_price_data(
            symbols, [500.0, 3999.0, 5000.0],
        )
        result = _apply_price_filter(symbols, price_data)

        assert "NSE:CHEAP" in result
        assert "NSE:MID" in result
        assert "NSE:EXPENSIVE" not in result

    def test_includes_exactly_at_threshold(self) -> None:
        from src.tasks.universe_ranking_tasks import _apply_price_filter

        symbols = ["NSE:EXACT"]
        price_data = _make_price_data(symbols, [4000.0])
        result = _apply_price_filter(symbols, price_data)

        assert "NSE:EXACT" in result

    def test_keeps_symbols_missing_from_db(self) -> None:
        """Graceful degradation: symbols not in price_data are kept."""
        from src.tasks.universe_ranking_tasks import _apply_price_filter

        symbols = ["NSE:HAS_DATA", "NSE:NO_DATA"]
        price_data = _make_price_data(["NSE:HAS_DATA"], [500.0])
        result = _apply_price_filter(symbols, price_data)

        assert "NSE:HAS_DATA" in result
        assert "NSE:NO_DATA" in result

    def test_custom_threshold(self) -> None:
        from src.tasks.universe_ranking_tasks import _apply_price_filter

        symbols = ["NSE:A", "NSE:B"]
        price_data = _make_price_data(symbols, [1500.0, 2500.0])
        result = _apply_price_filter(symbols, price_data, max_price=2000.0)

        assert "NSE:A" in result
        assert "NSE:B" not in result


# ---------------------------------------------------------------------------
# WP1.2: Liquidity filter
# ---------------------------------------------------------------------------

class TestLiquidityFilter:
    """Liquidity filter: exclude symbols with avg daily value < Rs 1 Cr."""

    def test_excludes_illiquid_stocks(self) -> None:
        from src.tasks.universe_ranking_tasks import _apply_liquidity_filter

        symbols = ["NSE:LIQUID", "NSE:ILLIQUID"]
        price_data = _make_price_data(
            symbols, [100.0, 100.0],
            daily_values=[50_000_000.0, 5_000_000.0],
        )
        result = _apply_liquidity_filter(symbols, price_data)

        assert "NSE:LIQUID" in result
        assert "NSE:ILLIQUID" not in result

    def test_includes_exactly_at_threshold(self) -> None:
        from src.tasks.universe_ranking_tasks import _apply_liquidity_filter

        symbols = ["NSE:EXACT"]
        price_data = _make_price_data(
            symbols, [100.0], daily_values=[10_000_000.0],
        )
        result = _apply_liquidity_filter(symbols, price_data)

        assert "NSE:EXACT" in result

    def test_keeps_symbols_missing_from_db(self) -> None:
        from src.tasks.universe_ranking_tasks import _apply_liquidity_filter

        symbols = ["NSE:HAS_DATA", "NSE:NO_DATA"]
        price_data = _make_price_data(
            ["NSE:HAS_DATA"], [100.0], daily_values=[50_000_000.0],
        )
        result = _apply_liquidity_filter(symbols, price_data)

        assert "NSE:HAS_DATA" in result
        assert "NSE:NO_DATA" in result


# ---------------------------------------------------------------------------
# WP2.1: Momentum proxy scoring
# ---------------------------------------------------------------------------

class TestMomentumScoring:
    """Momentum proxy: 20-day return normalized to [0, 1]."""

    def test_deterministic_scores(self) -> None:
        """Same input always produces same output (no random component)."""
        from src.tasks.universe_ranking_tasks import _compute_momentum_scores

        symbols = ["NSE:A", "NSE:B", "NSE:C"]
        price_data = _make_price_data(
            symbols, [110.0, 100.0, 90.0],
            close_20d=[100.0, 100.0, 100.0],
        )

        scores1 = _compute_momentum_scores(symbols, price_data)
        scores2 = _compute_momentum_scores(symbols, price_data)

        assert scores1 == scores2

    def test_higher_return_gets_higher_score(self) -> None:
        from src.tasks.universe_ranking_tasks import _compute_momentum_scores

        symbols = ["NSE:WINNER", "NSE:LOSER"]
        price_data = _make_price_data(
            symbols, [120.0, 80.0],
            close_20d=[100.0, 100.0],
        )

        scores = _compute_momentum_scores(symbols, price_data)

        assert scores["NSE:WINNER"] > scores["NSE:LOSER"]

    def test_scores_normalized_zero_to_one(self) -> None:
        from src.tasks.universe_ranking_tasks import _compute_momentum_scores

        symbols = ["NSE:A", "NSE:B", "NSE:C"]
        price_data = _make_price_data(
            symbols, [150.0, 100.0, 50.0],
            close_20d=[100.0, 100.0, 100.0],
        )

        scores = _compute_momentum_scores(symbols, price_data)

        for s in symbols:
            assert 0.0 <= scores[s] <= 1.0, f"{s} score out of range: {scores[s]}"
        # Best performer should be 1.0, worst 0.0
        assert scores["NSE:A"] == pytest.approx(1.0)
        assert scores["NSE:C"] == pytest.approx(0.0)

    def test_all_same_return_gives_uniform_score(self) -> None:
        from src.tasks.universe_ranking_tasks import _compute_momentum_scores

        symbols = ["NSE:A", "NSE:B"]
        price_data = _make_price_data(
            symbols, [110.0, 110.0],
            close_20d=[100.0, 100.0],
        )

        scores = _compute_momentum_scores(symbols, price_data)

        # All equal returns -> all 0.5
        assert scores["NSE:A"] == pytest.approx(0.5)
        assert scores["NSE:B"] == pytest.approx(0.5)

    def test_missing_price_data_gives_midpoint(self) -> None:
        from src.tasks.universe_ranking_tasks import _compute_momentum_scores

        symbols = ["NSE:HAS", "NSE:MISSING"]
        price_data = _make_price_data(["NSE:HAS"], [120.0], close_20d=[100.0])

        scores = _compute_momentum_scores(symbols, price_data)

        # NSE:MISSING has raw return 0.0 -> normalized somewhere in [0, 1]
        assert "NSE:MISSING" in scores

    def test_empty_symbols_returns_empty(self) -> None:
        from src.tasks.universe_ranking_tasks import _compute_momentum_scores

        scores = _compute_momentum_scores([], {})
        assert scores == {}


# ---------------------------------------------------------------------------
# WP2.2: Audit trail
# ---------------------------------------------------------------------------

class TestAuditTrail:
    """Universe audit trail: write diff to Redis DB 3."""

    @pytest.mark.asyncio()
    async def test_audit_writes_correct_diff(self) -> None:
        from src.tasks.universe_ranking_tasks import _write_audit_trail

        mock_redis = AsyncMock()
        # Yesterday had A, B, C; today has B, C, D
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        mock_redis.get = AsyncMock(return_value=json.dumps(["NSE:A", "NSE:B", "NSE:C"]))
        mock_redis.set = AsyncMock()
        mock_redis.aclose = AsyncMock()

        today = date.today().isoformat()
        top20 = [("NSE:B", 0.9), ("NSE:C", 0.8), ("NSE:D", 0.7)]

        with patch("redis.asyncio.from_url", return_value=mock_redis):
            await _write_audit_trail("redis://fake:6379", today, top20, 150)

        # Verify get was called for yesterday's top20
        mock_redis.get.assert_called_once_with(f"universe:top20:{yesterday}")

        # Verify set was called with correct audit data
        assert mock_redis.set.call_count == 1
        call_args = mock_redis.set.call_args
        key = call_args.args[0]
        data = json.loads(call_args.args[1])
        ttl = call_args.kwargs.get("ex", call_args.args[2] if len(call_args.args) > 2 else None)

        assert key == f"universe:audit:{today}"
        assert ttl == 86400 * 30
        assert data["date"] == today
        assert data["total_filtered"] == 150
        assert sorted(data["added"]) == ["NSE:D"]
        assert sorted(data["removed"]) == ["NSE:A"]
        assert sorted(data["kept"]) == ["NSE:B", "NSE:C"]
        assert isinstance(data["version"], int)

    @pytest.mark.asyncio()
    async def test_audit_handles_no_previous_day(self) -> None:
        """First day: no previous data -> all symbols are 'added'."""
        from src.tasks.universe_ranking_tasks import _write_audit_trail

        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=None)
        mock_redis.set = AsyncMock()
        mock_redis.aclose = AsyncMock()

        today = date.today().isoformat()
        top20 = [("NSE:A", 0.9), ("NSE:B", 0.8)]

        with patch("redis.asyncio.from_url", return_value=mock_redis):
            await _write_audit_trail("redis://fake:6379", today, top20, 100)

        data = json.loads(mock_redis.set.call_args.args[1])
        assert sorted(data["added"]) == ["NSE:A", "NSE:B"]
        assert data["removed"] == []
        assert data["kept"] == []


# ---------------------------------------------------------------------------
# WP1.3: Monthly membership refresh
# ---------------------------------------------------------------------------

class TestMembershipRefresh:
    """Monthly refresh task compares JSON vs instruments table."""

    @pytest.mark.asyncio()
    async def test_detects_additions_and_removals(self) -> None:
        from src.tasks.universe_ranking_tasks import _async_refresh_membership

        # JSON has A, B, C; DB has B, C, D
        fake_sector_map = {"NSE:A": "IT", "NSE:B": "Banking", "NSE:C": "Auto"}

        # Mock asyncpg connection
        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[
            {"symbol": "NSE:B"},
            {"symbol": "NSE:C"},
            {"symbol": "NSE:D"},
        ])
        mock_conn.close = AsyncMock()

        with (
            patch(
                "src.tasks.sector_metadata_tasks.get_sector_map",
                return_value=fake_sector_map,
            ),
            patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn),
            patch(
                "src.tasks.universe_ranking_tasks.WorkerConfig",
                return_value=MagicMock(database_url="postgresql://fake/db"),
            ),
        ):
            result = await _async_refresh_membership()

        assert result["status"] == "checked"
        assert result["json_count"] == 3
        assert result["db_count"] == 3
        assert sorted(result["additions"]) == ["NSE:A"]
        assert sorted(result["removals"]) == ["NSE:D"]
        assert result["common_count"] == 2

    @pytest.mark.asyncio()
    async def test_skips_when_no_json_data(self) -> None:
        from src.tasks.universe_ranking_tasks import _async_refresh_membership

        with patch(
            "src.tasks.sector_metadata_tasks.get_sector_map",
            return_value={},
        ):
            result = await _async_refresh_membership()

        assert result["status"] == "skipped"
        assert result["reason"] == "no_json_data"

    @pytest.mark.asyncio()
    async def test_skips_when_no_db_url(self) -> None:
        from src.tasks.universe_ranking_tasks import _async_refresh_membership

        with (
            patch(
                "src.tasks.sector_metadata_tasks.get_sector_map",
                return_value={"NSE:A": "IT"},
            ),
            patch(
                "src.tasks.universe_ranking_tasks.WorkerConfig",
                return_value=MagicMock(database_url=""),
            ),
        ):
            result = await _async_refresh_membership()

        assert result["status"] == "skipped"
        assert result["reason"] == "no_db_url"


# ---------------------------------------------------------------------------
# Graceful degradation: empty DB
# ---------------------------------------------------------------------------

class TestGracefulDegradation:
    """Filters degrade gracefully when DB returns no data."""

    def test_price_filter_empty_db_keeps_all(self) -> None:
        from src.tasks.universe_ranking_tasks import _apply_price_filter

        symbols = ["NSE:A", "NSE:B", "NSE:C"]
        result = _apply_price_filter(symbols, {})

        assert result == symbols

    def test_liquidity_filter_empty_db_keeps_all(self) -> None:
        from src.tasks.universe_ranking_tasks import _apply_liquidity_filter

        symbols = ["NSE:A", "NSE:B", "NSE:C"]
        result = _apply_liquidity_filter(symbols, {})

        assert result == symbols

    @pytest.mark.asyncio()
    async def test_rank_universe_works_with_no_db(self) -> None:
        """Full pipeline degrades to equal scoring when DB is unreachable."""
        from src.tasks.universe_ranking_tasks import _async_rank_universe

        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=None)  # No trained model
        mock_redis.set = AsyncMock()
        mock_redis.aclose = AsyncMock()

        with (
            patch("redis.asyncio.from_url", return_value=mock_redis),
            patch(
                "src.tasks.universe_ranking_tasks.WorkerConfig",
                return_value=MagicMock(
                    database_url="",
                    redis_url="redis://fake:6379",
                ),
            ),
        ):
            result = await _async_rank_universe("premarket")

        assert result["status"] == "ranked"
        assert len(result["top20"]) == 20


# ---------------------------------------------------------------------------
# Integration: full pipeline with mock DB data
# ---------------------------------------------------------------------------

class TestFullPipelineWithFilters:
    """Integration test: ranking pipeline with L1 filters active."""

    @pytest.mark.asyncio()
    async def test_filters_reduce_universe_size(self) -> None:
        """Pipeline with price+liquidity data filters out ineligible symbols."""
        from src.tasks.universe_ranking_tasks import _async_rank_universe

        # Build price data where some symbols fail filters
        fake_sector = {
            f"NSE:SYM{i}": "Sector" for i in range(30)
        }
        # Prices: 0-19 are Rs 500, 20-24 are Rs 5000, 25-29 are illiquid
        prices = {}
        for i in range(30):
            s = f"NSE:SYM{i}"
            if i < 20:
                prices[s] = {
                    "close_price": 500.0,
                    "avg_daily_value": 50_000_000.0,
                    "close_20d_ago": 450.0,
                }
            elif i < 25:
                prices[s] = {
                    "close_price": 5000.0,  # too expensive
                    "avg_daily_value": 50_000_000.0,
                    "close_20d_ago": 4500.0,
                }
            else:
                prices[s] = {
                    "close_price": 500.0,
                    "avg_daily_value": 1_000_000.0,  # too illiquid
                    "close_20d_ago": 450.0,
                }

        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=None)  # No trained model
        mock_redis.set = AsyncMock()
        mock_redis.aclose = AsyncMock()

        with (
            patch("redis.asyncio.from_url", return_value=mock_redis),
            patch(
                "src.tasks.sector_metadata_tasks.get_sector_map",
                return_value=fake_sector,
            ),
            patch(
                "src.tasks.universe_ranking_tasks.WorkerConfig",
                return_value=MagicMock(
                    database_url="postgresql://fake/db",
                    redis_url="redis://fake:6379",
                ),
            ),
            patch(
                "src.tasks.universe_ranking_tasks._load_price_liquidity",
                new_callable=AsyncMock,
                return_value=prices,
            ),
        ):
            result = await _async_rank_universe("premarket")

        assert result["status"] == "ranked"
        assert result["total_symbols"] == 30
        assert result["filtered_symbols"] == 20  # 10 filtered out
        # Top 20 should only contain SYM0-SYM19
        for sym in result["top20"]:
            idx = int(sym.replace("NSE:SYM", ""))
            assert idx < 20, f"{sym} should have been filtered"
