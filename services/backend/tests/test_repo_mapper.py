"""Tests for repository JSON column mapper utility."""
from __future__ import annotations

from src.repositories.mapper import json_col


class TestJsonCol:
    def test_string_json(self):
        row = {"config": '{"key": "value"}'}
        assert json_col(row, "config") == {"key": "value"}

    def test_already_parsed(self):
        row = {"config": {"key": "value"}}
        assert json_col(row, "config") == {"key": "value"}

    def test_none_returns_default_dict(self):
        row = {"config": None}
        assert json_col(row, "config") == {}

    def test_none_returns_custom_default(self):
        row = {"config": None}
        assert json_col(row, "config", default=[]) == []

    def test_missing_key_returns_default(self):
        row = {}
        assert json_col(row, "config") == {}

    def test_empty_string(self):
        row = {"config": '""'}
        assert json_col(row, "config") == ""

    def test_list_json(self):
        row = {"symbols": '["NIFTY", "BANKNIFTY"]'}
        assert json_col(row, "symbols", default=[]) == ["NIFTY", "BANKNIFTY"]
