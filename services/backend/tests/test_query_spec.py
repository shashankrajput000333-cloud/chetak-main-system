"""Tests for QuerySpec — filter building, SQL generation, validation."""
from __future__ import annotations

import pytest

from src.repositories.query_spec import Filter, FilterOp, QuerySpec


class TestFilter:
    def test_eq_filter_valid(self):
        f = Filter("symbol", FilterOp.EQ, "NSE:RELIANCE")
        f.validate()  # should not raise

    def test_invalid_column(self):
        f = Filter("drop_table", FilterOp.EQ, "x")
        with pytest.raises(ValueError, match="not in allowed columns"):
            f.validate()

    def test_between_requires_two_values(self):
        f = Filter("created_at", FilterOp.BETWEEN, [1])
        with pytest.raises(ValueError, match="2-element"):
            f.validate()

    def test_in_requires_non_empty(self):
        f = Filter("status", FilterOp.IN, [])
        with pytest.raises(ValueError, match="non-empty"):
            f.validate()


class TestQuerySpec:
    def test_empty_filters(self):
        spec = QuerySpec()
        clause, params = spec.to_sql()
        assert clause == ""
        assert params == []

    def test_eq_filter_sql(self):
        spec = QuerySpec(filters=[Filter("symbol", FilterOp.EQ, "NSE:RELIANCE")])
        clause, params = spec.to_sql()
        assert clause == "WHERE symbol = $1"
        assert params == ["NSE:RELIANCE"]

    def test_multiple_filters(self):
        spec = QuerySpec(filters=[
            Filter("symbol", FilterOp.EQ, "NSE:RELIANCE"),
            Filter("status", FilterOp.EQ, "filled"),
        ])
        clause, params = spec.to_sql()
        assert clause == "WHERE symbol = $1 AND status = $2"
        assert params == ["NSE:RELIANCE", "filled"]

    def test_in_filter_sql(self):
        spec = QuerySpec(filters=[Filter("status", FilterOp.IN, ["new", "submitted"])])
        clause, params = spec.to_sql()
        assert "IN ($1, $2)" in clause
        assert params == ["new", "submitted"]

    def test_between_filter_sql(self):
        spec = QuerySpec(filters=[Filter("created_at", FilterOp.BETWEEN, [100, 200])])
        clause, params = spec.to_sql()
        assert "BETWEEN $1 AND $2" in clause
        assert params == [100, 200]

    def test_like_filter_sql(self):
        spec = QuerySpec(filters=[Filter("name", FilterOp.LIKE, "test")])
        clause, params = spec.to_sql(allowed_columns=frozenset({"name", "created_at"}))
        assert "ILIKE $1" in clause
        assert params == ["%test%"]

    def test_is_null_filter(self):
        spec = QuerySpec(filters=[Filter("strategy_id", FilterOp.IS_NULL, True)])
        clause, params = spec.to_sql()
        assert "IS NULL" in clause
        assert params == []

    def test_is_not_null_filter(self):
        spec = QuerySpec(filters=[Filter("strategy_id", FilterOp.IS_NULL, False)])
        clause, params = spec.to_sql()
        assert "IS NOT NULL" in clause

    def test_order_clause(self):
        spec = QuerySpec(sort_by="created_at", sort_order="desc")
        assert spec.order_clause() == "ORDER BY created_at DESC"

    def test_limit_clause(self):
        spec = QuerySpec(limit=50, offset=10)
        clause, params = spec.limit_clause(param_offset=3)
        assert clause == "LIMIT $3 OFFSET $4"
        assert params == [50, 10]

    def test_invalid_sort_column(self):
        spec = QuerySpec(sort_by="drop_table")
        with pytest.raises(ValueError, match="Sort column"):
            spec.validate()

    def test_invalid_sort_order(self):
        spec = QuerySpec(sort_order="random")
        with pytest.raises(ValueError, match="Sort order"):
            spec.validate()

    def test_limit_bounds(self):
        spec = QuerySpec(limit=-1)
        with pytest.raises(ValueError, match="Limit"):
            spec.validate()

    def test_limit_upper_bound(self):
        spec = QuerySpec(limit=99999)
        with pytest.raises(ValueError, match="Limit"):
            spec.validate()

    def test_param_offset(self):
        spec = QuerySpec(filters=[Filter("symbol", FilterOp.EQ, "X")])
        clause, params = spec.to_sql(param_offset=5)
        assert "$5" in clause

    def test_default_factory(self):
        spec = QuerySpec.default()
        assert spec.limit == 100
        assert spec.offset == 0
        assert spec.sort_by == "created_at"

    def test_gt_lt_gte_lte(self):
        for op, sql_op in [(FilterOp.GT, ">"), (FilterOp.LT, "<"),
                           (FilterOp.GTE, ">="), (FilterOp.LTE, "<=")]:
            spec = QuerySpec(filters=[Filter("quantity", op, 10)])
            clause, params = spec.to_sql()
            assert sql_op in clause
            assert params == [10]

    def test_ne_filter(self):
        spec = QuerySpec(filters=[Filter("status", FilterOp.NE, "cancelled")])
        clause, params = spec.to_sql()
        assert "!=" in clause
        assert params == ["cancelled"]
