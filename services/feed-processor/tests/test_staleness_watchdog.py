"""Tests for tick staleness watchdog in BrokerAdapterBase."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest

from chetak_config_common.clock import IST, now_ms
from src.broker_adapters.base import BrokerAdapterBase
from src.models import ConnectionState, NormalizedTick

# ── Concrete test adapter ────────────────────────────────────────────


class _StubAdapter(BrokerAdapterBase):
    """Minimal concrete adapter for testing base class behaviour."""

    broker_name = "test_broker"

    def connect(self, credentials: dict) -> None:
        self._credentials = credentials
        self._state = ConnectionState.CONNECTED

    def subscribe(self, symbols: list[str], mode: str = "MODE_L2_FULL") -> None:
        self._subscribed_symbols.update(symbols)

    def disconnect(self) -> None:
        self._state = ConnectionState.DISCONNECTED

    def normalize(self, raw: dict) -> NormalizedTick:
        return NormalizedTick(
            symbol=raw.get("symbol", "NSE:TEST"),
            timestamp=now_ms(),
            price=raw.get("price", 100.0),
            volume=0,
            bid=0.0,
            ask=0.0,
            broker="test_broker",
            sequence=0,
        )


class _FyersLikeAdapter(_StubAdapter):
    """Adapter that overrides _teardown_sdk (simulates Fyers singleton)."""

    broker_name = "fyers_like"
    teardown_called: bool = False

    def _teardown_sdk(self) -> None:
        self.teardown_called = True


@pytest.fixture
def loop():
    lp = asyncio.new_event_loop()
    yield lp
    lp.close()


@pytest.fixture
def adapter(loop: asyncio.AbstractEventLoop) -> _StubAdapter:
    a = _StubAdapter(loop)
    a.set_tick_queue(asyncio.Queue(maxsize=1000))
    return a


# ── _in_market_hours tests ───────────────────────────────────────────


class TestInMarketHours:
    """Test market-hours guard used by the watchdog."""

    def test_weekday_during_market(self) -> None:
        # Monday 10:30 IST
        mock_dt = datetime(2026, 3, 9, 10, 30, tzinfo=IST)
        with patch("src.broker_adapters.base.datetime") as dt_mock:
            dt_mock.now.return_value = mock_dt
            dt_mock.side_effect = lambda *a, **kw: datetime(*a, **kw)
            assert BrokerAdapterBase._in_market_hours() is True

    def test_weekday_before_market(self) -> None:
        # Monday 09:00 IST (before 09:15)
        mock_dt = datetime(2026, 3, 9, 9, 0, tzinfo=IST)
        with patch("src.broker_adapters.base.datetime") as dt_mock:
            dt_mock.now.return_value = mock_dt
            dt_mock.side_effect = lambda *a, **kw: datetime(*a, **kw)
            assert BrokerAdapterBase._in_market_hours() is False

    def test_weekday_after_market(self) -> None:
        # Monday 16:00 IST (after 15:30)
        mock_dt = datetime(2026, 3, 9, 16, 0, tzinfo=IST)
        with patch("src.broker_adapters.base.datetime") as dt_mock:
            dt_mock.now.return_value = mock_dt
            dt_mock.side_effect = lambda *a, **kw: datetime(*a, **kw)
            assert BrokerAdapterBase._in_market_hours() is False

    def test_weekend_returns_false(self) -> None:
        # Saturday 10:30 IST
        mock_dt = datetime(2026, 3, 7, 10, 30, tzinfo=IST)
        with patch("src.broker_adapters.base.datetime") as dt_mock:
            dt_mock.now.return_value = mock_dt
            dt_mock.side_effect = lambda *a, **kw: datetime(*a, **kw)
            assert BrokerAdapterBase._in_market_hours() is False

    def test_market_open_boundary(self) -> None:
        # Exactly 09:15 IST
        mock_dt = datetime(2026, 3, 9, 9, 15, tzinfo=IST)
        with patch("src.broker_adapters.base.datetime") as dt_mock:
            dt_mock.now.return_value = mock_dt
            dt_mock.side_effect = lambda *a, **kw: datetime(*a, **kw)
            assert BrokerAdapterBase._in_market_hours() is True

    def test_market_close_boundary(self) -> None:
        # Exactly 15:30 IST
        mock_dt = datetime(2026, 3, 9, 15, 30, tzinfo=IST)
        with patch("src.broker_adapters.base.datetime") as dt_mock:
            dt_mock.now.return_value = mock_dt
            dt_mock.side_effect = lambda *a, **kw: datetime(*a, **kw)
            assert BrokerAdapterBase._in_market_hours() is True


# ── Bridge tick updates monotonic clock ──────────────────────────────


class TestBridgeTickMono:
    """_bridge_tick() must update _last_tick_mono."""

    def test_bridge_tick_sets_monotonic(self, adapter: _StubAdapter) -> None:
        before = adapter._last_tick_mono
        tick = adapter.normalize({"symbol": "NSE:TEST", "price": 100.0})
        adapter._bridge_tick(tick)
        assert adapter._last_tick_mono > before

    def test_monotonic_starts_at_zero(self, adapter: _StubAdapter) -> None:
        assert adapter._last_tick_mono == 0.0


# ── Watchdog behaviour ───────────────────────────────────────────────


class TestStalenessWatchdog:
    """Test the async staleness detection loop."""

    @pytest.mark.asyncio
    async def test_watchdog_triggers_reconnect_on_stale(self, loop) -> None:
        """If connected + market hours + no ticks for > threshold → reconnect."""
        adapter = _StubAdapter(loop)
        adapter.set_tick_queue(asyncio.Queue(maxsize=1000))
        adapter._state = ConnectionState.CONNECTED
        adapter._subscribed_symbols = {"NSE:RELIANCE"}
        adapter._credentials = {"access_token": "test"}
        adapter.STALENESS_THRESHOLD = 0.1  # 100ms for fast test
        adapter.STALENESS_CHECK_INTERVAL = 0.05  # 50ms check interval
        adapter._last_tick_mono = time.monotonic() - 1.0  # 1s ago (> threshold)

        # Mock _force_reconnect
        adapter._force_reconnect = AsyncMock()

        with patch.object(BrokerAdapterBase, "_in_market_hours", return_value=True):
            task = asyncio.ensure_future(adapter._tick_staleness_watchdog())
            await asyncio.sleep(0.15)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        adapter._force_reconnect.assert_called()

    @pytest.mark.asyncio
    async def test_watchdog_skips_when_disconnected(self, loop) -> None:
        """Watchdog must not fire when not CONNECTED."""
        adapter = _StubAdapter(loop)
        adapter._state = ConnectionState.DISCONNECTED
        adapter._subscribed_symbols = {"NSE:RELIANCE"}
        adapter._last_tick_mono = time.monotonic() - 120.0  # Very stale
        adapter.STALENESS_CHECK_INTERVAL = 0.05

        adapter._force_reconnect = AsyncMock()

        with patch.object(BrokerAdapterBase, "_in_market_hours", return_value=True):
            task = asyncio.ensure_future(adapter._tick_staleness_watchdog())
            await asyncio.sleep(0.15)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        adapter._force_reconnect.assert_not_called()

    @pytest.mark.asyncio
    async def test_watchdog_skips_outside_market_hours(self, loop) -> None:
        """Watchdog must not fire outside market hours."""
        adapter = _StubAdapter(loop)
        adapter._state = ConnectionState.CONNECTED
        adapter._subscribed_symbols = {"NSE:RELIANCE"}
        adapter._last_tick_mono = time.monotonic() - 120.0
        adapter.STALENESS_CHECK_INTERVAL = 0.05

        adapter._force_reconnect = AsyncMock()

        with patch.object(BrokerAdapterBase, "_in_market_hours", return_value=False):
            task = asyncio.ensure_future(adapter._tick_staleness_watchdog())
            await asyncio.sleep(0.15)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        adapter._force_reconnect.assert_not_called()

    @pytest.mark.asyncio
    async def test_watchdog_skips_when_no_symbols(self, loop) -> None:
        """Watchdog must not fire when no symbols are subscribed."""
        adapter = _StubAdapter(loop)
        adapter._state = ConnectionState.CONNECTED
        adapter._subscribed_symbols = set()  # No symbols
        adapter._last_tick_mono = time.monotonic() - 120.0
        adapter.STALENESS_CHECK_INTERVAL = 0.05

        adapter._force_reconnect = AsyncMock()

        with patch.object(BrokerAdapterBase, "_in_market_hours", return_value=True):
            task = asyncio.ensure_future(adapter._tick_staleness_watchdog())
            await asyncio.sleep(0.15)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        adapter._force_reconnect.assert_not_called()

    @pytest.mark.asyncio
    async def test_watchdog_does_not_fire_when_ticks_flowing(self, loop) -> None:
        """Fresh ticks within threshold → no reconnect."""
        adapter = _StubAdapter(loop)
        adapter._state = ConnectionState.CONNECTED
        adapter._subscribed_symbols = {"NSE:RELIANCE"}
        adapter._last_tick_mono = time.monotonic()  # Just now
        adapter.STALENESS_THRESHOLD = 60.0
        adapter.STALENESS_CHECK_INTERVAL = 0.05

        adapter._force_reconnect = AsyncMock()

        with patch.object(BrokerAdapterBase, "_in_market_hours", return_value=True):
            task = asyncio.ensure_future(adapter._tick_staleness_watchdog())
            await asyncio.sleep(0.15)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        adapter._force_reconnect.assert_not_called()


# ── Force reconnect ──────────────────────────────────────────────────


class TestForceReconnect:
    """Test _force_reconnect() flow."""

    @pytest.mark.asyncio
    async def test_force_reconnect_calls_teardown(self) -> None:
        """_force_reconnect must call _teardown_sdk() between disconnect and connect."""
        loop = asyncio.get_event_loop()
        adapter = _FyersLikeAdapter(loop)
        adapter._credentials = {"access_token": "test"}
        adapter._subscribed_symbols = {"NSE:RELIANCE"}
        adapter._state = ConnectionState.CONNECTED

        await adapter._force_reconnect()

        assert adapter.teardown_called is True
        assert adapter._state == ConnectionState.CONNECTED

    @pytest.mark.asyncio
    async def test_force_reconnect_resubscribes(self) -> None:
        """After reconnect, previously subscribed symbols must be re-subscribed."""
        loop = asyncio.get_event_loop()
        adapter = _StubAdapter(loop)
        adapter._credentials = {"access_token": "test"}
        adapter._subscribed_symbols = {"NSE:RELIANCE", "NSE:TCS"}
        adapter._state = ConnectionState.CONNECTED

        await adapter._force_reconnect()

        assert adapter._subscribed_symbols == {"NSE:RELIANCE", "NSE:TCS"}
        assert adapter._state == ConnectionState.CONNECTED

    @pytest.mark.asyncio
    async def test_force_reconnect_refreshes_credentials(self) -> None:
        """If credential_refresher is set, it must be called."""
        loop = asyncio.get_event_loop()
        adapter = _StubAdapter(loop)
        adapter._credentials = {"access_token": "old"}
        adapter._credential_refresher = lambda: {"access_token": "new"}
        adapter._state = ConnectionState.CONNECTED

        await adapter._force_reconnect()

        assert adapter._credentials == {"access_token": "new"}

    @pytest.mark.asyncio
    async def test_force_reconnect_noop_without_credentials(self) -> None:
        """No credentials → early return, no crash."""
        loop = asyncio.get_event_loop()
        adapter = _StubAdapter(loop)
        adapter._credentials = None

        await adapter._force_reconnect()
        # Should not crash


# ── _teardown_sdk default ────────────────────────────────────────────


class TestTeardownSDK:
    """Default _teardown_sdk() is a no-op."""

    def test_default_teardown_is_noop(self, adapter: _StubAdapter) -> None:
        adapter._teardown_sdk()  # Should not raise

    def test_fyers_like_teardown_clears_state(self, loop) -> None:
        adapter = _FyersLikeAdapter(loop)
        adapter._teardown_sdk()
        assert adapter.teardown_called is True


# ── on_connect starts watchdog ───────────────────────────────────────


class TestOnConnectStartsWatchdog:
    """_on_connect() must reset monotonic clock and start watchdog."""

    def test_on_connect_resets_monotonic(self, adapter: _StubAdapter) -> None:
        adapter._last_tick_mono = 0.0
        with patch.object(adapter, "_start_watchdog"):
            adapter._on_connect()
        assert adapter._last_tick_mono > 0.0

    def test_on_connect_calls_start_watchdog(self, adapter: _StubAdapter) -> None:
        with patch.object(adapter, "_start_watchdog") as mock_sw:
            adapter._on_connect()
        mock_sw.assert_called_once()


# ── Auth error (-300) triggers force reconnect ──────────────────────


class TestAuthErrorReconnect:
    """Fyers -300 'invalid token' must trigger _force_reconnect, not sit in ERROR."""

    def test_auth_error_schedules_force_reconnect(self, adapter: _StubAdapter) -> None:
        """on_error with code -300 must schedule _force_reconnect via event loop."""
        adapter._state = ConnectionState.CONNECTED

        with patch.object(adapter._loop, "call_soon_threadsafe") as mock_call:
            adapter._on_error({"code": -300, "message": "Please provide valid token"})

        # State should be RECONNECTING (not ERROR)
        assert adapter._state == ConnectionState.RECONNECTING
        # call_soon_threadsafe must have been called to schedule _force_reconnect
        mock_call.assert_called_once()

    def test_non_auth_error_sets_error_state(self, adapter: _StubAdapter) -> None:
        """Non-auth errors must still set ERROR state (old behavior)."""
        adapter._state = ConnectionState.CONNECTED
        adapter._on_error("some random network error")

        assert adapter._state == ConnectionState.ERROR

    def test_auth_error_does_not_set_error_state(self, adapter: _StubAdapter) -> None:
        """Auth error must NOT leave adapter in ERROR (which blocks watchdog)."""
        adapter._state = ConnectionState.CONNECTED

        with patch.object(adapter._loop, "call_soon_threadsafe"):
            adapter._on_error({"code": -300, "message": "Please provide valid token"})

        assert adapter._state != ConnectionState.ERROR

    def test_non_dict_error_sets_error_state(self, adapter: _StubAdapter) -> None:
        """String errors must set ERROR state (regression check)."""
        adapter._state = ConnectionState.CONNECTED
        adapter._on_error("WebSocket connection lost")
        assert adapter._state == ConnectionState.ERROR


# ── Watchdog fires in ERROR state too ───────────────────────────────


class TestWatchdogErrorState:
    """Watchdog must also trigger for ERROR state (defense-in-depth)."""

    @pytest.mark.asyncio
    async def test_watchdog_triggers_reconnect_in_error_state(self, loop) -> None:
        """If state=ERROR + market hours + stale ticks → reconnect."""
        adapter = _StubAdapter(loop)
        adapter.set_tick_queue(asyncio.Queue(maxsize=1000))
        adapter._state = ConnectionState.ERROR  # Previously blocked the watchdog
        adapter._subscribed_symbols = {"NSE:RELIANCE"}
        adapter._credentials = {"access_token": "test"}
        adapter.STALENESS_THRESHOLD = 0.1
        adapter.STALENESS_CHECK_INTERVAL = 0.05
        adapter._last_tick_mono = time.monotonic() - 1.0

        adapter._force_reconnect = AsyncMock()

        with patch.object(BrokerAdapterBase, "_in_market_hours", return_value=True):
            task = asyncio.ensure_future(adapter._tick_staleness_watchdog())
            await asyncio.sleep(0.15)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        adapter._force_reconnect.assert_called()

    @pytest.mark.asyncio
    async def test_watchdog_still_skips_reconnecting(self, loop) -> None:
        """RECONNECTING state must still be skipped (avoid double reconnect)."""
        adapter = _StubAdapter(loop)
        adapter._state = ConnectionState.RECONNECTING
        adapter._subscribed_symbols = {"NSE:RELIANCE"}
        adapter._last_tick_mono = time.monotonic() - 120.0
        adapter.STALENESS_CHECK_INTERVAL = 0.05

        adapter._force_reconnect = AsyncMock()

        with patch.object(BrokerAdapterBase, "_in_market_hours", return_value=True):
            task = asyncio.ensure_future(adapter._tick_staleness_watchdog())
            await asyncio.sleep(0.15)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        adapter._force_reconnect.assert_not_called()
