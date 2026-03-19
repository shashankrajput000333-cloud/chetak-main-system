"""Tests for Anti-Corruption Layer — broker-specific translation."""
from __future__ import annotations

import pytest

from src.oms.execution.anti_corruption import (
    FyersTranslator,
    ShoonyaTranslator,
    UpstoxTranslator,
    ZerodhaTranslator,
    get_translator,
)


class TestFyersTranslator:
    def setup_method(self):
        self.t = FyersTranslator()

    def test_normalize_eq_symbol(self):
        assert self.t.normalize_symbol("NSE:RELIANCE-EQ") == "NSE:RELIANCE"

    def test_normalize_index_symbol(self):
        assert self.t.normalize_symbol("NSE:NIFTY50-INDEX") == "NSE:NIFTY50"

    def test_to_broker_eq(self):
        assert self.t.to_broker_symbol("NSE:RELIANCE") == "NSE:RELIANCE-EQ"

    def test_to_broker_index(self):
        assert self.t.to_broker_symbol("NSE:NIFTY50") == "NSE:NIFTY50-INDEX"

    def test_status_filled(self):
        assert self.t.normalize_status(2) == "filled"
        assert self.t.normalize_status("2") == "filled"

    def test_status_submitted(self):
        assert self.t.normalize_status(1) == "submitted"

    def test_status_cancelled(self):
        assert self.t.normalize_status(4) == "cancelled"

    def test_status_rejected(self):
        assert self.t.normalize_status(5) == "rejected"

    def test_normalize_fill(self):
        fill = self.t.normalize_fill({
            "id": "F123",
            "orderNumber": "O456",
            "symbol": "NSE:RELIANCE-EQ",
            "side": "1",
            "tradedQty": 10,
            "tradePrice": 2500.50,
        })
        assert fill.broker_fill_id == "F123"
        assert fill.broker_order_id == "O456"
        assert fill.symbol == "NSE:RELIANCE"
        assert fill.side == "buy"
        assert fill.quantity == 10
        assert fill.price == 2500.50

    def test_normalize_fill_sell(self):
        fill = self.t.normalize_fill({"side": "-1", "symbol": "NSE:TCS-EQ"})
        assert fill.side == "sell"

    def test_normalize_order_status(self):
        status = self.t.normalize_order_status({
            "id": "O789", "status": 2, "filledQty": 10, "tradedPrice": 100.0,
        })
        assert status.broker_order_id == "O789"
        assert status.status == "filled"
        assert status.filled_qty == 10


class TestZerodhaTranslator:
    def setup_method(self):
        self.t = ZerodhaTranslator()

    def test_normalize_symbol(self):
        assert self.t.normalize_symbol("RELIANCE") == "NSE:RELIANCE"

    def test_normalize_already_canonical(self):
        assert self.t.normalize_symbol("NSE:RELIANCE") == "NSE:RELIANCE"

    def test_to_broker_symbol(self):
        assert self.t.to_broker_symbol("NSE:RELIANCE") == "RELIANCE"

    def test_status_complete(self):
        assert self.t.normalize_status("COMPLETE") == "filled"

    def test_status_open(self):
        assert self.t.normalize_status("OPEN") == "submitted"

    def test_status_cancelled(self):
        assert self.t.normalize_status("CANCELLED") == "cancelled"


class TestUpstoxTranslator:
    def setup_method(self):
        self.t = UpstoxTranslator()

    def test_normalize_symbol(self):
        assert self.t.normalize_symbol("NSE_EQ|RELIANCE") == "NSE:RELIANCE"

    def test_to_broker_symbol(self):
        assert self.t.to_broker_symbol("NSE:RELIANCE") == "NSE_EQ|RELIANCE"

    def test_status_complete(self):
        assert self.t.normalize_status("complete") == "filled"

    def test_status_rejected(self):
        assert self.t.normalize_status("rejected") == "rejected"


class TestShoonyaTranslator:
    def setup_method(self):
        self.t = ShoonyaTranslator()

    def test_normalize_symbol(self):
        assert self.t.normalize_symbol("RELIANCE-EQ") == "NSE:RELIANCE"

    def test_status_complete(self):
        assert self.t.normalize_status("COMPLETE") == "filled"

    def test_normalize_fill(self):
        fill = self.t.normalize_fill({
            "flid": "FL1", "norenordno": "NO1",
            "tsym": "RELIANCE-EQ", "trantype": "B",
            "fillshares": "5", "flprc": "2500.0",
        })
        assert fill.broker_fill_id == "FL1"
        assert fill.symbol == "NSE:RELIANCE"
        assert fill.side == "buy"
        assert fill.quantity == 5


class TestGetTranslator:
    def test_known_brokers(self):
        for name in ["fyers", "zerodha", "upstox", "shoonya"]:
            t = get_translator(name)
            assert t is not None

    def test_unknown_broker_fallback(self):
        t = get_translator("unknown_broker")
        assert isinstance(t, FyersTranslator)

    def test_case_insensitive(self):
        t = get_translator("FYERS")
        assert isinstance(t, FyersTranslator)
