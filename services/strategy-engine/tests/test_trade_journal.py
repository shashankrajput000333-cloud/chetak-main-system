"""Tests for TradeJournal and JournalEntry."""
from __future__ import annotations

import pytest

from src.analytics.trade_journal import (
    JournalEntry,
    JournalEntryState,
    TradeJournal,
)


# ── JournalEntry ────────────────────────────────────────────────────


class TestJournalEntry:
    def test_entry_slippage_bps(self) -> None:
        entry = JournalEntry(
            journal_id="j-1", strategy_id="s1", symbol="X", side="BUY",
            signal_price=100.0, fill_price=100.10,
        )
        # (0.10 / 100.0) * 10_000 = 10 bps
        assert entry.entry_slippage == pytest.approx(10.0)

    def test_entry_slippage_zero_signal_price(self) -> None:
        entry = JournalEntry(
            journal_id="j-1", strategy_id="s1", symbol="X", side="BUY",
            signal_price=0, fill_price=100.0,
        )
        assert entry.entry_slippage == 0.0

    def test_pnl_buy(self) -> None:
        entry = JournalEntry(
            journal_id="j-1", strategy_id="s1", symbol="X", side="BUY",
            fill_price=100.0, exit_price=110.0, fill_quantity=10, fill_fees=5.0,
        )
        # (110 - 100) * 10 - 5 = 95
        assert entry.pnl == pytest.approx(95.0)

    def test_pnl_sell(self) -> None:
        entry = JournalEntry(
            journal_id="j-1", strategy_id="s1", symbol="X", side="SELL",
            fill_price=100.0, exit_price=90.0, fill_quantity=10, fill_fees=5.0,
        )
        # (100 - 90) * 10 - 5 = 95
        assert entry.pnl == pytest.approx(95.0)

    def test_pnl_zero_prices(self) -> None:
        entry = JournalEntry(
            journal_id="j-1", strategy_id="s1", symbol="X", side="BUY",
        )
        assert entry.pnl == 0.0

    def test_return_pct_buy(self) -> None:
        entry = JournalEntry(
            journal_id="j-1", strategy_id="s1", symbol="X", side="BUY",
            fill_price=100.0, exit_price=110.0,
        )
        assert entry.return_pct == pytest.approx(10.0)

    def test_r_multiple(self) -> None:
        entry = JournalEntry(
            journal_id="j-1", strategy_id="s1", symbol="X", side="BUY",
            fill_price=100.0, exit_price=120.0, fill_quantity=10,
            stop_loss=95.0,
        )
        # PnL = (120-100)*10 = 200
        # Risk = |100-95|*10 = 50
        # R = 200/50 = 4.0
        assert entry.r_multiple == pytest.approx(4.0)

    def test_r_multiple_no_stop(self) -> None:
        entry = JournalEntry(
            journal_id="j-1", strategy_id="s1", symbol="X", side="BUY",
            fill_price=100.0, exit_price=110.0, fill_quantity=10,
        )
        assert entry.r_multiple == 0.0

    def test_holding_time_sec(self) -> None:
        entry = JournalEntry(
            journal_id="j-1", strategy_id="s1", symbol="X", side="BUY",
            fill_time=1_000_000, exit_time=1_060_000,
        )
        assert entry.holding_time_sec == pytest.approx(60.0)

    def test_mae_mfe(self) -> None:
        entry = JournalEntry(
            journal_id="j-1", strategy_id="s1", symbol="X", side="BUY",
            high_water_mark=500.0, low_water_mark=-200.0,
        )
        assert entry.mfe == 500.0
        assert entry.mae == -200.0

    def test_to_dict(self) -> None:
        entry = JournalEntry(
            journal_id="j-1", strategy_id="s1", symbol="X", side="BUY",
        )
        d = entry.to_dict()
        assert d["journal_id"] == "j-1"
        assert "pnl" in d
        assert "r_multiple" in d


# ── TradeJournal ────────────────────────────────────────────────────


class TestTradeJournal:
    def test_record_signal(self) -> None:
        journal = TradeJournal()
        jid = journal.record_signal("s1", "NSE:REL", "BUY", 100.0)
        assert jid.startswith("j-")
        assert len(journal.get_active_trades()) == 1

    def test_full_lifecycle(self) -> None:
        journal = TradeJournal()
        jid = journal.record_signal("s1", "NSE:REL", "BUY", 100.0, confidence=0.8)

        journal.record_order(jid, price=100.0, quantity=10, order_type="LIMIT")
        entry = journal._entries[jid]
        assert entry.state == JournalEntryState.ORDER

        journal.record_fill(jid, fill_price=100.05, quantity=10, fees=5.0, stop_loss=95.0)
        entry = journal._entries[jid]
        assert entry.state == JournalEntryState.FILLED

        journal.update_mtm(jid, 105.0)  # unrealized = (105-100.05)*10 = 49.5
        journal.update_mtm(jid, 98.0)   # unrealized = (98-100.05)*10 = -20.5
        journal.update_mtm(jid, 112.0)  # unrealized = (112-100.05)*10 = 119.5

        completed = journal.record_exit(jid, exit_price=110.0, reason="target")
        assert completed is not None
        assert completed.state == JournalEntryState.CLOSED
        assert completed.pnl == pytest.approx((110.0 - 100.05) * 10 - 5.0)
        assert completed.high_water_mark == pytest.approx(119.5)
        assert completed.low_water_mark == pytest.approx(-20.5)
        assert completed.exit_reason == "target"

        assert len(journal.get_active_trades()) == 0
        assert len(journal.get_completed_trades()) == 1

    def test_record_fill_by_symbol(self) -> None:
        journal = TradeJournal()
        journal.record_signal("s1", "NSE:REL", "BUY", 100.0)
        jid = journal.record_fill_by_symbol("s1", "NSE:REL", 100.0, 10)
        assert jid is not None
        entry = journal._entries[jid]
        assert entry.state == JournalEntryState.FILLED

    def test_record_fill_by_symbol_not_found(self) -> None:
        journal = TradeJournal()
        result = journal.record_fill_by_symbol("s1", "UNKNOWN", 100.0, 10)
        assert result is None

    def test_record_exit_by_symbol(self) -> None:
        journal = TradeJournal()
        jid = journal.record_signal("s1", "NSE:REL", "BUY", 100.0)
        journal.record_fill(jid, 100.0, 10)
        completed = journal.record_exit_by_symbol("s1", "NSE:REL", 110.0, "stop")
        assert completed is not None
        assert completed.exit_price == 110.0

    def test_record_exit_unknown(self) -> None:
        journal = TradeJournal()
        result = journal.record_exit("nonexistent", 100.0)
        assert result is None

    def test_update_mtm_only_on_filled(self) -> None:
        journal = TradeJournal()
        jid = journal.record_signal("s1", "X", "BUY", 100.0)
        # Not yet filled -- update_mtm should be no-op
        journal.update_mtm(jid, 200.0)
        entry = journal._entries[jid]
        assert entry.high_water_mark == 0.0

    def test_completed_filter_by_strategy(self) -> None:
        journal = TradeJournal()
        j1 = journal.record_signal("s1", "X", "BUY", 100.0)
        journal.record_fill(j1, 100.0, 10)
        journal.record_exit(j1, 110.0)

        j2 = journal.record_signal("s2", "Y", "SELL", 200.0)
        journal.record_fill(j2, 200.0, 5)
        journal.record_exit(j2, 190.0)

        assert len(journal.get_completed_trades("s1")) == 1
        assert len(journal.get_completed_trades("s2")) == 1
        assert len(journal.get_completed_trades()) == 2

    def test_trade_count(self) -> None:
        journal = TradeJournal()
        jid = journal.record_signal("s1", "X", "BUY", 100.0)
        journal.record_fill(jid, 100.0, 10)
        journal.record_exit(jid, 110.0)
        assert journal.get_trade_count() == 1
