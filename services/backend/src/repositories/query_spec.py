"""Type-safe query specification for dynamic filtering and pagination.

Usage in endpoints::

    from src.repositories.query_spec import QuerySpec, Filter, FilterOp

    spec = QuerySpec(
        filters=[
            Filter("symbol", FilterOp.EQ, "NSE:RELIANCE"),
            Filter("status", FilterOp.IN, ["new", "submitted"]),
        ],
        sort_by="created_at",
        sort_order="desc",
        limit=50,
        offset=0,
    )
    results = await repo.list_orders(spec)

Usage in repositories::

    clause, params = spec.to_sql(param_offset=1)
    order_clause = spec.order_clause()
    limit_clause = spec.limit_clause(param_offset=len(params) + 1)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class FilterOp(str, Enum):
    """Supported filter operations (maps to SQL operators)."""

    EQ = "eq"           # =
    NE = "ne"           # !=
    GT = "gt"           # >
    LT = "lt"           # <
    GTE = "gte"         # >=
    LTE = "lte"         # <=
    IN = "in"           # IN (...)
    LIKE = "like"       # ILIKE (case-insensitive)
    BETWEEN = "between" # BETWEEN ... AND ...
    IS_NULL = "is_null" # IS NULL / IS NOT NULL


# Allowed column names — prevents SQL injection via column name spoofing.
# Each repository should define its own allowed set; this is the global fallback.
_GLOBAL_ALLOWED_COLUMNS: frozenset[str] = frozenset({
    "order_id", "symbol", "side", "quantity", "status", "user_id",
    "strategy_id", "broker_order_id", "created_at", "updated_at",
    "strategy_type", "name", "enabled", "is_active",
    "exchange", "segment", "sector", "price", "fill_price",
    "timestamp", "period", "broker",
})

_SQL_OPS: dict[FilterOp, str] = {
    FilterOp.EQ: "=",
    FilterOp.NE: "!=",
    FilterOp.GT: ">",
    FilterOp.LT: "<",
    FilterOp.GTE: ">=",
    FilterOp.LTE: "<=",
}

_SORT_DIRECTIONS: frozenset[str] = frozenset({"asc", "desc"})


@dataclass(frozen=True, slots=True)
class Filter:
    """A single filter condition."""

    column: str
    op: FilterOp
    value: Any = None

    def validate(self, allowed_columns: frozenset[str] | None = None) -> None:
        """Raise ValueError if the filter is unsafe."""
        cols = allowed_columns or _GLOBAL_ALLOWED_COLUMNS
        if self.column not in cols:
            msg = f"Column '{self.column}' not in allowed columns"
            raise ValueError(msg)
        if self.op == FilterOp.BETWEEN:
            if not isinstance(self.value, (list, tuple)) or len(self.value) != 2:
                msg = "BETWEEN filter requires a 2-element list/tuple"
                raise ValueError(msg)
        if self.op == FilterOp.IN:
            if not isinstance(self.value, (list, tuple)) or len(self.value) == 0:
                msg = "IN filter requires a non-empty list/tuple"
                raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class QuerySpec:
    """Composable query specification for list/search operations.

    Parameters
    ----------
    filters:
        List of ``Filter`` conditions (ANDed together).
    sort_by:
        Column name to sort by.  Must be in the allowed set.
    sort_order:
        ``"asc"`` or ``"desc"``.
    limit:
        Maximum number of rows to return.
    offset:
        Number of rows to skip (for pagination).
    """

    filters: list[Filter] = field(default_factory=list)
    sort_by: str = "created_at"
    sort_order: str = "desc"
    limit: int = 100
    offset: int = 0

    def validate(self, allowed_columns: frozenset[str] | None = None) -> None:
        """Validate all filters and sort column."""
        cols = allowed_columns or _GLOBAL_ALLOWED_COLUMNS
        for f in self.filters:
            f.validate(cols)
        if self.sort_by not in cols:
            msg = f"Sort column '{self.sort_by}' not in allowed columns"
            raise ValueError(msg)
        if self.sort_order.lower() not in _SORT_DIRECTIONS:
            msg = f"Sort order must be 'asc' or 'desc', got '{self.sort_order}'"
            raise ValueError(msg)
        if self.limit < 0 or self.limit > 10_000:
            msg = f"Limit must be 0-10000, got {self.limit}"
            raise ValueError(msg)
        if self.offset < 0:
            msg = f"Offset must be >= 0, got {self.offset}"
            raise ValueError(msg)

    def to_sql(
        self,
        *,
        param_offset: int = 1,
        allowed_columns: frozenset[str] | None = None,
    ) -> tuple[str, list[Any]]:
        """Build a parameterized SQL WHERE clause.

        Returns
        -------
        (clause, params) where ``clause`` is e.g.
        ``"WHERE symbol = $1 AND status IN ($2, $3)"``
        and ``params`` is ``["NSE:RELIANCE", "new", "submitted"]``.
        """
        self.validate(allowed_columns)

        if not self.filters:
            return "", []

        parts: list[str] = []
        params: list[Any] = []
        idx = param_offset

        for f in self.filters:
            col = f.column  # already validated

            if f.op == FilterOp.IS_NULL:
                if f.value:
                    parts.append(f"{col} IS NULL")
                else:
                    parts.append(f"{col} IS NOT NULL")

            elif f.op == FilterOp.IN:
                placeholders = ", ".join(f"${idx + i}" for i in range(len(f.value)))
                parts.append(f"{col} IN ({placeholders})")
                params.extend(f.value)
                idx += len(f.value)

            elif f.op == FilterOp.BETWEEN:
                parts.append(f"{col} BETWEEN ${idx} AND ${idx + 1}")
                params.extend(f.value)
                idx += 2

            elif f.op == FilterOp.LIKE:
                parts.append(f"{col} ILIKE ${idx}")
                params.append(f"%{f.value}%")
                idx += 1

            elif f.op in _SQL_OPS:
                parts.append(f"{col} {_SQL_OPS[f.op]} ${idx}")
                params.append(f.value)
                idx += 1

        clause = "WHERE " + " AND ".join(parts) if parts else ""
        return clause, params

    def order_clause(self) -> str:
        """Build an ORDER BY clause (column already validated)."""
        direction = self.sort_order.upper()
        return f"ORDER BY {self.sort_by} {direction}"

    def limit_clause(self, *, param_offset: int = 1) -> tuple[str, list[Any]]:
        """Build LIMIT/OFFSET clause with parameterized values."""
        return f"LIMIT ${param_offset} OFFSET ${param_offset + 1}", [self.limit, self.offset]

    @staticmethod
    def default() -> QuerySpec:
        """Return a default spec (latest 100, no filters)."""
        return QuerySpec()
