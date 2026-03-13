"""Tests for NSE Bhavcopy download and parsing."""
from __future__ import annotations

from datetime import date

import pytest


class TestBhavcopyParser:
    """Test UDiFF bhavcopy CSV parsing."""

    def test_parse_valid_row(self):
        from src.tasks.bhavcopy_tasks import parse_bhavcopy_row

        row = {
            "TckrSymb": "RELIANCE",
            "OpnPric": "2450.00",
            "HghPric": "2480.00",
            "LwPric": "2440.00",
            "ClsPric": "2465.50",
            "TtlTradgVol": "5000000",
            "DlvryQty": "2500000",
        }
        result = parse_bhavcopy_row(row, date(2026, 3, 13))
        assert result["symbol"] == "RELIANCE"
        assert result["close"] == 2465.50
        assert result["delivery_pct"] == pytest.approx(50.0, abs=0.01)
        assert result["trade_date"] == date(2026, 3, 13)

    def test_parse_zero_volume_skips(self):
        from src.tasks.bhavcopy_tasks import parse_bhavcopy_row

        row = {
            "TckrSymb": "SOMESYM",
            "OpnPric": "100.00",
            "HghPric": "100.00",
            "LwPric": "100.00",
            "ClsPric": "100.00",
            "TtlTradgVol": "0",
            "DlvryQty": "0",
        }
        result = parse_bhavcopy_row(row, date(2026, 3, 13))
        assert result is None

    def test_parse_missing_delivery_sets_zero(self):
        from src.tasks.bhavcopy_tasks import parse_bhavcopy_row

        row = {
            "TckrSymb": "XYZ",
            "OpnPric": "100.00",
            "HghPric": "105.00",
            "LwPric": "99.00",
            "ClsPric": "103.00",
            "TtlTradgVol": "1000",
            "DlvryQty": "",
        }
        result = parse_bhavcopy_row(row, date(2026, 3, 13))
        assert result is not None
        assert result["delivery_pct"] == 0.0

    def test_compute_delivery_score(self):
        from src.tasks.bhavcopy_tasks import compute_delivery_score

        history = [40.0, 45.0, 50.0, 55.0, 60.0]  # avg = 50.0
        today = 70.0  # 40% above avg
        score = compute_delivery_score(today, history)
        assert score > 0  # Positive = accumulation signal
        assert score <= 1.0

    def test_compute_delivery_score_below_avg(self):
        from src.tasks.bhavcopy_tasks import compute_delivery_score

        history = [40.0, 45.0, 50.0, 55.0, 60.0]
        today = 30.0  # Below avg
        score = compute_delivery_score(today, history)
        assert score < 0  # Negative = distribution signal
