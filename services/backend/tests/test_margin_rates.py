"""Tests for margin rate lookup and segment detection."""
from __future__ import annotations

from decimal import Decimal

from src.oms.risk.margin_rates import MarginRate, detect_segment, get_margin_rate


class TestDetectSegment:
    def test_equity_symbol(self) -> None:
        assert detect_segment("NSE:RELIANCE") == "EQ"

    def test_equity_with_eq_suffix(self) -> None:
        assert detect_segment("NSE:RELIANCE-EQ") == "EQ"

    def test_options_ce(self) -> None:
        assert detect_segment("NSE:NIFTY25MAR25000CE") == "OPT"

    def test_options_pe(self) -> None:
        assert detect_segment("NSE:BANKNIFTY25MAR50000PE") == "OPT"

    def test_futures(self) -> None:
        assert detect_segment("NSE:NIFTY25MARFUT") == "FO"

    def test_icemen_not_options(self) -> None:
        """Symbol containing 'CE' but not ending with it — must be equity."""
        assert detect_segment("NSE:ICEMEN") == "EQ"


class TestGetMarginRate:
    def test_equity_cnc_full_margin(self) -> None:
        rate = get_margin_rate("EQ", "CNC")
        assert rate.initial_pct == Decimal("1.00")

    def test_equity_mis_leveraged(self) -> None:
        rate = get_margin_rate("EQ", "MIS")
        assert rate.initial_pct == Decimal("0.20")

    def test_fo_nrml_standard(self) -> None:
        rate = get_margin_rate("FO", "NRML")
        assert rate.initial_pct == Decimal("0.15")

    def test_options_nrml(self) -> None:
        rate = get_margin_rate("OPT", "NRML")
        assert rate.initial_pct == Decimal("0.15")

    def test_unknown_segment_uses_fallback(self) -> None:
        rate = get_margin_rate("UNKNOWN", "MIS")
        assert rate.initial_pct == Decimal("0.20")

    def test_overrides_take_precedence(self) -> None:
        custom = {("EQ", "CNC"): MarginRate(Decimal("0.50"), Decimal("0"))}
        rate = get_margin_rate("EQ", "CNC", overrides=custom)
        assert rate.initial_pct == Decimal("0.50")

    def test_case_insensitive(self) -> None:
        rate = get_margin_rate("eq", "cnc")
        assert rate.initial_pct == Decimal("1.00")
