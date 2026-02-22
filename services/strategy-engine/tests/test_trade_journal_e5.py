"""Tests for TradeJournal enhancements (E5: Trade Journal to DB)."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest

from src.analytics.trade_journal import JournalEntry, JournalEntryState, TradeJournal


class TestTradeJournal:
    def test_record_signal(self) -> None:
        journal = TradeJournal()
        jid = journal.record_signal("strat_1", "RELIANCE", "BUY", 1500.0, confidence=0.8)
        assert jid is not None
        entries = journal.get_active_trades()
        assert len(entries) == 1
        assert entries[0].strategy_id == "strat_1"
        assert entries[0].signal_price == 1500.0

    def test_record_fill_by_symbol(self) -> None:
        journal = TradeJournal()
        jid = journal.record_signal("strat_1", "RELIANCE", "BUY", 1500.0)
        result = journal.record_fill_by_symbol("strat_1", "RELIANCE", 1502.0, 10)
        assert result == jid
        entry = journal._entries[jid]
        assert entry.fill_price == 1502.0
        assert entry.fill_quantity == 10

    def test_record_exit_by_symbol(self) -> None:
        journal = TradeJournal()
        jid = journal.record_signal("strat_1", "RELIANCE", "BUY", 1500.0)
        journal.record_fill(jid, 1502.0, 10)
        entry = journal.record_exit_by_symbol("strat_1", "RELIANCE", 1510.0, "target_hit")
        assert entry is not None
        assert entry.exit_price == 1510.0
        assert entry.pnl > 0
        assert len(journal.get_completed_trades()) == 1

    def test_get_completed_by_strategy(self) -> None:
        journal = TradeJournal()
        jid1 = journal.record_signal("strat_1", "A", "BUY", 100.0)
        jid2 = journal.record_signal("strat_2", "B", "SELL", 200.0)
        journal.record_fill(jid1, 101.0, 5)
        journal.record_fill(jid2, 199.0, 3)
        journal.record_exit(jid1, 110.0, "target")
        journal.record_exit(jid2, 190.0, "stop")
        assert len(journal.get_completed_trades("strat_1")) == 1
        assert len(journal.get_completed_trades("strat_2")) == 1
        assert len(journal.get_completed_trades()) == 2

    def test_entry_slippage(self) -> None:
        journal = TradeJournal()
        jid = journal.record_signal("s", "X", "BUY", 100.0)
        journal.record_fill(jid, 100.50, 10)
        entry = journal._entries[jid]
        assert entry.entry_slippage == pytest.approx(50.0, abs=1.0)  # 50 bps

    def test_reset_daily(self) -> None:
        journal = TradeJournal()
        jid = journal.record_signal("s", "X", "BUY", 100.0)
        journal.record_fill(jid, 101.0, 5)
        journal.record_exit(jid, 110.0, "target")
        assert journal.get_trade_count() == 1
        journal.reset_daily()
        assert journal.get_trade_count() == 0

    def test_mtm_tracking(self) -> None:
        journal = TradeJournal()
        jid = journal.record_signal("s", "X", "BUY", 100.0)
        journal.record_fill(jid, 100.0, 10)
        journal.update_mtm(jid, 110.0)  # unrealized = +100
        journal.update_mtm(jid, 95.0)   # unrealized = -50
        journal.update_mtm(jid, 105.0)  # unrealized = +50
        entry = journal._entries[jid]
        assert entry.high_water_mark == 100.0  # 10 * (110-100)
        assert entry.low_water_mark == -50.0   # 10 * (95-100)

    @pytest.mark.asyncio
    async def test_flush_to_redis(self) -> None:
        journal = TradeJournal()
        jid = journal.record_signal("s", "X", "BUY", 100.0, confidence=0.9)
        journal.record_fill(jid, 101.0, 5)
        journal.record_exit(jid, 110.0, "target")

        # Mock redis
        mock_redis = AsyncMock()
        mock_redis.xadd = AsyncMock()
        mock_manager = AsyncMock()
        mock_manager.get = AsyncMock(return_value=mock_redis)

        flushed = await journal.flush_to_redis(mock_manager, db=2)
        assert flushed >= 1
        mock_redis.xadd.assert_called()
