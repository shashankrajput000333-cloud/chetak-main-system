"""Tests for symbol extraction from news text."""
from __future__ import annotations


class TestSymbolExtractor:
    def test_extract_reliance(self) -> None:
        from src.ml.symbol_extractor import extract_symbols

        symbols = extract_symbols("Reliance Industries reported strong Q3 earnings")
        assert "NSE:RELIANCE" in symbols

    def test_extract_multiple_symbols(self) -> None:
        from src.ml.symbol_extractor import extract_symbols

        text = "TCS and Infosys lead IT sector rally"
        symbols = extract_symbols(text)
        assert "NSE:TCS" in symbols
        assert "NSE:INFY" in symbols

    def test_extract_empty_text(self) -> None:
        from src.ml.symbol_extractor import extract_symbols

        assert extract_symbols("") == []
        assert extract_symbols("No stock mentioned here") == []

    def test_case_insensitive(self) -> None:
        from src.ml.symbol_extractor import extract_symbols

        symbols = extract_symbols("HDFC BANK announces dividend")
        assert "NSE:HDFCBANK" in symbols

    def test_no_duplicate_symbols(self) -> None:
        from src.ml.symbol_extractor import extract_symbols

        text = "Reliance and Reliance Industries both refer to RIL"
        symbols = extract_symbols(text)
        assert symbols.count("NSE:RELIANCE") == 1

    def test_extract_bank_stocks(self) -> None:
        from src.ml.symbol_extractor import extract_symbols

        text = "ICICI Bank and Axis Bank report quarterly results"
        symbols = extract_symbols(text)
        assert "NSE:ICICIBANK" in symbols
        assert "NSE:AXISBANK" in symbols

    def test_extract_abbreviated_names(self) -> None:
        from src.ml.symbol_extractor import extract_symbols

        text = "SBI posted record profits this quarter"
        symbols = extract_symbols(text)
        assert "NSE:SBIN" in symbols

    def test_extract_airtel(self) -> None:
        from src.ml.symbol_extractor import extract_symbols

        text = "Bharti Airtel gains 5G subscribers rapidly"
        symbols = extract_symbols(text)
        assert "NSE:BHARTIARTL" in symbols

    def test_word_boundary_prevents_partial_match(self) -> None:
        from src.ml.symbol_extractor import extract_symbols

        # "maruti" should match but "marutix" should not
        text = "marutix is not a real company"
        symbols = extract_symbols(text)
        assert "NSE:MARUTI" not in symbols
