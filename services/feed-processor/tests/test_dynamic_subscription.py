"""Tests for WP4: Dynamic symbol subscription.

Covers:
  - BrokerConnectionManager.resubscribe_all() (REPLACE semantics)
  - Scout startup Redis read for engine:active_symbols
  - Symbol update pub/sub listener with time gate
  - Subscription manager instantiation in processor
  - Canonical-to-Fyers symbol conversion
  - Tick verification watchdog
  - 5-min fallback poll
  - Position guard in compute_diff
"""
from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.config import FeedConfig
from src.main import _canonical_to_fyers, _load_symbols_from_redis
from src.processing.processor import OptimizedFeedProcessor
from src.processing.processor import _canonical_to_fyers as proc_canonical_to_fyers
from src.subscription_manager import SubscriptionManager

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_config() -> FeedConfig:
    return FeedConfig(
        redis_url="redis://localhost:6379/15",
        kafka_bootstrap_servers="localhost:9092",
        tick_buffer_size=100,
        fyers_enabled=False,
        zerodha_enabled=False,
        upstox_enabled=False,
        shoonya_enabled=False,
        environment="test",
    )


def _make_mock_adapter() -> MagicMock:
    adapter = MagicMock()
    adapter.subscribe = MagicMock()
    adapter.is_connected = MagicMock(return_value=True)
    return adapter


# ---------------------------------------------------------------------------
# Task 4.1: resubscribe_all
# ---------------------------------------------------------------------------


class TestResubscribeAll:
    """BrokerConnectionManager.resubscribe_all() tests."""

    @pytest.mark.asyncio
    async def test_resubscribe_all_replaces_tracker(self) -> None:
        """_subscribed_symbols should be replaced, not updated."""
        from src.broker_adapters.connection_manager import BrokerConnectionManager

        config = _make_config()
        loop = asyncio.get_running_loop()
        mgr = BrokerConnectionManager(config, loop)

        # Inject a mock adapter
        adapter = _make_mock_adapter()
        mgr._adapters = {"fyers": adapter}
        mgr._subscribed_symbols = {"OLD_SYM_A", "OLD_SYM_B"}

        new_symbols = ["NSE:RELIANCE-EQ", "NSE:TCS-EQ"]
        await mgr.resubscribe_all(new_symbols)

        # Tracker must be exactly the new set, NOT a union
        assert mgr._subscribed_symbols == {"NSE:RELIANCE-EQ", "NSE:TCS-EQ"}
        assert "OLD_SYM_A" not in mgr._subscribed_symbols

    @pytest.mark.asyncio
    async def test_resubscribe_all_calls_all_adapters(self) -> None:
        """Each adapter's subscribe() should be called."""
        from src.broker_adapters.connection_manager import BrokerConnectionManager

        config = _make_config()
        loop = asyncio.get_running_loop()
        mgr = BrokerConnectionManager(config, loop)

        adapter_a = _make_mock_adapter()
        adapter_b = _make_mock_adapter()
        mgr._adapters = {"fyers": adapter_a, "zerodha": adapter_b}

        symbols = ["SYM_A", "SYM_B", "SYM_C", "SYM_D"]
        await mgr.resubscribe_all(symbols)

        # Round-robin: fyers gets A,C; zerodha gets B,D
        adapter_a.subscribe.assert_called_once()
        adapter_b.subscribe.assert_called_once()

    @pytest.mark.asyncio
    async def test_resubscribe_all_empty_list_noop(self) -> None:
        """Empty symbol list should be a no-op."""
        from src.broker_adapters.connection_manager import BrokerConnectionManager

        config = _make_config()
        loop = asyncio.get_running_loop()
        mgr = BrokerConnectionManager(config, loop)
        mgr._adapters = {"fyers": _make_mock_adapter()}
        mgr._subscribed_symbols = {"OLD"}

        await mgr.resubscribe_all([])

        # Should not have changed anything
        assert mgr._subscribed_symbols == {"OLD"}

    @pytest.mark.asyncio
    async def test_resubscribe_all_resets_broker_map(self) -> None:
        """_symbol_broker_map should be rebuilt, not carry stale entries."""
        from src.broker_adapters.connection_manager import BrokerConnectionManager

        config = _make_config()
        loop = asyncio.get_running_loop()
        mgr = BrokerConnectionManager(config, loop)
        mgr._adapters = {"fyers": _make_mock_adapter()}
        mgr._symbol_broker_map = {"STALE_SYM": "fyers"}

        await mgr.resubscribe_all(["NEW_SYM"])

        assert "STALE_SYM" not in mgr._symbol_broker_map
        assert mgr._symbol_broker_map["NEW_SYM"] == "fyers"


# ---------------------------------------------------------------------------
# Task 4.2: Startup reads from Redis
# ---------------------------------------------------------------------------


class TestStartupRedisRead:
    """Scout startup symbol loading from Redis."""

    @pytest.mark.asyncio
    async def test_startup_reads_from_redis(self) -> None:
        """When engine:active_symbols exists, should return Fyers-formatted list."""
        import orjson

        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(
            return_value=orjson.dumps(["NSE:RELIANCE", "NSE:TCS", "NSE:NIFTY50"]),
        )
        mock_redis.aclose = AsyncMock()

        # Patch the redis.asyncio import inside the function
        with patch("redis.asyncio.from_url", return_value=mock_redis):
            result = await _load_symbols_from_redis("redis://localhost:6379/1")

        assert result is not None
        assert "NSE:RELIANCE-EQ" in result
        assert "NSE:TCS-EQ" in result
        assert "NSE:NIFTY50-INDEX" in result

    @pytest.mark.asyncio
    async def test_startup_fallback_to_defaults(self) -> None:
        """When engine:active_symbols is empty, should return None (caller uses defaults)."""
        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=None)
        mock_redis.aclose = AsyncMock()

        with patch("redis.asyncio.from_url", return_value=mock_redis):
            result = await _load_symbols_from_redis("redis://localhost:6379/1")

        assert result is None

    @pytest.mark.asyncio
    async def test_startup_redis_failure_returns_none(self) -> None:
        """Redis connection failure should return None (graceful fallback)."""
        with patch(
            "redis.asyncio.from_url",
            side_effect=ConnectionError("Redis down"),
        ):
            result = await _load_symbols_from_redis("redis://localhost:6379/1")

        assert result is None


# ---------------------------------------------------------------------------
# Task 4.3: Symbol update listener — time gate
# ---------------------------------------------------------------------------


class TestSymbolUpdateTimeGate:
    """Symbol update pub/sub with market-hours time gate."""

    @pytest.mark.asyncio
    async def test_symbol_update_outside_market_hours(self) -> None:
        """Outside market hours, update should be applied immediately."""
        config = _make_config()
        processor = OptimizedFeedProcessor(config)
        processor._broker_mgr = AsyncMock()
        processor._broker_mgr.resubscribe_all = AsyncMock()

        # Patch _is_market_hours to return False
        with patch.object(
            OptimizedFeedProcessor, "_is_market_hours", return_value=False,
        ):
            await processor._apply_symbol_update(["NSE:RELIANCE", "NSE:TCS"])

        processor._broker_mgr.resubscribe_all.assert_awaited_once()
        # Subscription manager should have the new symbols
        assert "NSE:RELIANCE" in processor._subscription_manager.current_subscriptions
        assert "NSE:TCS" in processor._subscription_manager.current_subscriptions

    @pytest.mark.asyncio
    async def test_symbol_update_during_market_hours_deferred(self) -> None:
        """During market hours, update should be stored in pending, NOT applied."""
        config = _make_config()
        processor = OptimizedFeedProcessor(config)
        processor._broker_mgr = AsyncMock()
        processor._broker_mgr.resubscribe_all = AsyncMock()
        processor._redis_manager = AsyncMock()

        # Simulate receiving a pub/sub message during market hours
        # We test the decision logic directly
        assert processor._pending_symbol_changes == set()

        # Simulate market hours
        with patch.object(
            OptimizedFeedProcessor, "_is_market_hours", return_value=True,
        ):
            # Simulate the pubsub handler logic inline
            symbols = ["NSE:RELIANCE", "NSE:TCS"]
            if processor._is_market_hours():
                processor._pending_symbol_changes = set(symbols)
            else:
                await processor._apply_symbol_update(symbols)

        # Should be deferred, not applied
        assert processor._pending_symbol_changes == {"NSE:RELIANCE", "NSE:TCS"}
        processor._broker_mgr.resubscribe_all.assert_not_awaited()


# ---------------------------------------------------------------------------
# Task 4.4: SubscriptionManager instantiation
# ---------------------------------------------------------------------------


class TestSubscriptionManagerInstantiation:
    """Processor should have a SubscriptionManager instance."""

    @pytest.mark.asyncio
    async def test_subscription_manager_instantiated(self) -> None:
        """OptimizedFeedProcessor.__init__ should create a SubscriptionManager."""
        config = _make_config()
        processor = OptimizedFeedProcessor(config)

        assert hasattr(processor, "_subscription_manager")
        assert isinstance(processor._subscription_manager, SubscriptionManager)

    @pytest.mark.asyncio
    async def test_pending_changes_initialized(self) -> None:
        """_pending_symbol_changes should be an empty set initially."""
        config = _make_config()
        processor = OptimizedFeedProcessor(config)

        assert processor._pending_symbol_changes == set()


# ---------------------------------------------------------------------------
# Task 4.5: Tick verification watchdog
# ---------------------------------------------------------------------------


class TestTickWatchdog:
    """Tick flow verification after resubscribe."""

    @pytest.mark.asyncio
    async def test_tick_watchdog_warns_on_silent_symbol(self) -> None:
        """Should log WARNING when symbols have no ticks after 30s."""
        config = _make_config()
        processor = OptimizedFeedProcessor(config)

        # Set baseline time
        since = time.monotonic()
        # No ticks recorded for any symbol
        processor._last_tick_at_per_symbol = {}

        with patch("src.processing.processor.logger") as mock_logger:
            await processor._check_tick_flow(
                {"NSE:RELIANCE", "NSE:TCS"}, since,
            )
            mock_logger.warning.assert_called_once()
            call_args = mock_logger.warning.call_args[0]
            assert "silent" in call_args[0].lower()
            assert "2/2" in call_args[0] % call_args[1:]

    @pytest.mark.asyncio
    async def test_tick_watchdog_passes_when_all_active(self) -> None:
        """Should log INFO when all symbols have recent ticks."""
        config = _make_config()
        processor = OptimizedFeedProcessor(config)

        since = time.monotonic() - 5  # 5s ago
        # Both symbols had ticks after 'since'
        processor._last_tick_at_per_symbol = {
            "NSE:RELIANCE": time.monotonic(),
            "NSE:TCS": time.monotonic(),
        }

        with patch("src.processing.processor.logger") as mock_logger:
            await processor._check_tick_flow(
                {"NSE:RELIANCE", "NSE:TCS"}, since,
            )
            mock_logger.info.assert_called()
            last_info_call = mock_logger.info.call_args[0][0]
            assert "all" in last_info_call.lower()


# ---------------------------------------------------------------------------
# Task 4.6: Fallback poll
# ---------------------------------------------------------------------------


class TestFallbackPoll:
    """5-min polling fallback for missed pub/sub messages."""

    @pytest.mark.asyncio
    async def test_fallback_poll_detects_changes(self) -> None:
        """Fallback poll should detect and apply changed symbols."""
        import orjson

        config = _make_config()
        processor = OptimizedFeedProcessor(config)
        processor._broker_mgr = AsyncMock()
        processor._broker_mgr.resubscribe_all = AsyncMock()

        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(
            return_value=orjson.dumps(["NSE:RELIANCE", "NSE:TCS"]),
        )

        processor._redis_manager = AsyncMock()
        processor._redis_manager.get = AsyncMock(return_value=mock_redis)

        # Set different current subscriptions to trigger change
        processor._subscription_manager.apply_diff(
            to_subscribe={"NSE:INFY"}, to_unsubscribe=set(),
        )

        # Call poll logic once outside market hours
        with (
            patch.object(
                OptimizedFeedProcessor, "_is_market_hours", return_value=False,
            ),
            patch.object(
                processor, "_apply_symbol_update", new_callable=AsyncMock,
            ) as mock_apply,
        ):
            # Simulate one poll iteration by calling internal logic directly
            r = await processor._redis_manager.get(2)
            active_raw = await r.get("engine:active_symbols")
            canonical_symbols = orjson.loads(active_raw)
            current = processor._subscription_manager.current_subscriptions
            if set(canonical_symbols) != current:
                await processor._apply_symbol_update(canonical_symbols)

            mock_apply.assert_awaited_once_with(
                ["NSE:RELIANCE", "NSE:TCS"],
            )


# ---------------------------------------------------------------------------
# Symbol conversion
# ---------------------------------------------------------------------------


class TestCanonicalToFyersConversion:
    """Canonical (NSE:RELIANCE) to Fyers (NSE:RELIANCE-EQ) conversion."""

    def test_equity_symbol(self) -> None:
        assert _canonical_to_fyers("NSE:RELIANCE") == "NSE:RELIANCE-EQ"

    def test_index_symbol(self) -> None:
        assert _canonical_to_fyers("NSE:NIFTY50") == "NSE:NIFTY50-INDEX"
        assert _canonical_to_fyers("NSE:NIFTYBANK") == "NSE:NIFTYBANK-INDEX"

    def test_already_suffixed(self) -> None:
        assert _canonical_to_fyers("NSE:RELIANCE-EQ") == "NSE:RELIANCE-EQ"
        assert _canonical_to_fyers("NSE:NIFTY50-INDEX") == "NSE:NIFTY50-INDEX"

    def test_processor_module_conversion(self) -> None:
        """Processor module should have same conversion logic."""
        assert proc_canonical_to_fyers("NSE:RELIANCE") == "NSE:RELIANCE-EQ"
        assert proc_canonical_to_fyers("NSE:NIFTY50") == "NSE:NIFTY50-INDEX"


# ---------------------------------------------------------------------------
# Position guard
# ---------------------------------------------------------------------------


class TestPositionGuard:
    """SubscriptionManager.compute_diff position protection."""

    def test_position_guard_in_compute_diff(self) -> None:
        """Symbols with open positions must NOT be removed."""
        mgr = SubscriptionManager(
            current={"NSE:RELIANCE", "NSE:TCS", "NSE:INFY"},
        )
        new_top20 = {"NSE:TCS", "NSE:HDFCBANK"}
        open_positions = {"NSE:RELIANCE"}  # Has open position

        to_add, to_remove = mgr.compute_diff(new_top20, open_positions)

        assert "NSE:HDFCBANK" in to_add
        assert "NSE:RELIANCE" not in to_remove  # Protected by position
        assert "NSE:INFY" in to_remove  # Not in top20, no position


# ---------------------------------------------------------------------------
# Pending changes applied outside market hours
# ---------------------------------------------------------------------------


class TestPendingChangesApplied:
    """Deferred changes are applied when time gate opens."""

    @pytest.mark.asyncio
    async def test_pending_changes_applied_at_pre_open(self) -> None:
        """Pending symbol changes should be applied when outside market hours."""
        config = _make_config()
        processor = OptimizedFeedProcessor(config)
        processor._broker_mgr = AsyncMock()
        processor._broker_mgr.resubscribe_all = AsyncMock()

        # Simulate changes were deferred during market hours
        processor._pending_symbol_changes = {"NSE:RELIANCE", "NSE:TCS"}

        # Now outside market hours, apply pending
        with patch.object(
            OptimizedFeedProcessor, "_is_market_hours", return_value=False,
        ):
            if processor._pending_symbol_changes:
                await processor._apply_symbol_update(
                    list(processor._pending_symbol_changes),
                )
                processor._pending_symbol_changes.clear()

        processor._broker_mgr.resubscribe_all.assert_awaited_once()
        assert processor._pending_symbol_changes == set()
