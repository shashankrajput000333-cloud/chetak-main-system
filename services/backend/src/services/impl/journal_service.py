"""Concrete JournalService — trade journal CRUD with user isolation."""
from __future__ import annotations

import logging
from typing import Any

from ...core.error_handling import NotFoundError, ValidationError
from ..base import JournalEntry, JournalService

logger = logging.getLogger(__name__)

_VALID_SENTIMENTS = frozenset({"bullish", "bearish", "neutral"})
_UPDATABLE_COLUMNS = frozenset({"title", "body", "sentiment", "tags", "strategy_id", "order_id"})


class JournalServiceImpl(JournalService):
    """Trade journal service with user isolation.

    Uses raw DB pool for flexible queries (journal has dynamic
    filtering that doesn't map cleanly to repository ABCs).
    """

    def __init__(self, db_pool: Any) -> None:
        self._pool = db_pool

    async def list_entries(
        self,
        user_id: str,
        *,
        strategy_id: str | None = None,
        order_id: str | None = None,
        tag: str | None = None,
        limit: int = 100,
    ) -> list[JournalEntry]:
        # user_id column is INTEGER in DB — cast from string safely
        try:
            uid = int(user_id)
        except (ValueError, TypeError):
            uid = 0
        clauses = ["user_id = $1"]
        args: list[Any] = [uid]
        idx = 2

        if strategy_id:
            clauses.append(f"strategy_id = ${idx}")
            args.append(strategy_id)
            idx += 1
        if order_id:
            clauses.append(f"order_id = ${idx}")
            args.append(order_id)
            idx += 1
        if tag:
            clauses.append(f"${idx} = ANY(tags)")
            args.append(tag)
            idx += 1

        where = " AND ".join(clauses)
        args.append(limit)
        rows = await self._pool.fetch(
            f"SELECT * FROM trade_journal WHERE {where} ORDER BY created_at DESC LIMIT ${idx}",  # noqa: S608
            *args,
        )
        return [self._to_entry(r) for r in rows]

    async def create_entry(self, user_id: str, **fields: Any) -> JournalEntry:
        sentiment = fields.get("sentiment", "neutral")
        if sentiment not in _VALID_SENTIMENTS:
            raise ValidationError(f"Invalid sentiment: {sentiment}")

        row = await self._pool.fetchrow(
            """
            INSERT INTO trade_journal (user_id, strategy_id, order_id, title, body, sentiment, tags)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            RETURNING *
            """,
            user_id,
            fields.get("strategy_id", ""),
            fields.get("order_id", ""),
            fields.get("title", ""),
            fields.get("body", ""),
            sentiment,
            fields.get("tags", []),
        )
        return self._to_entry(row)

    async def get_entry(self, entry_id: int, user_id: str) -> JournalEntry:
        row = await self._pool.fetchrow(
            "SELECT * FROM trade_journal WHERE id = $1 AND user_id = $2",
            entry_id, user_id,
        )
        if not row:
            raise NotFoundError("Journal entry", str(entry_id))
        return self._to_entry(row)

    async def update_entry(self, entry_id: int, user_id: str, **fields: Any) -> JournalEntry:
        # Validate all field names against allowlist
        for key in fields:
            if key not in _UPDATABLE_COLUMNS:
                raise ValidationError(f"Field '{key}' is not updatable")

        if not fields:
            return await self.get_entry(entry_id, user_id)

        # Build dynamic SET clause
        set_parts = []
        args: list[Any] = []
        idx = 1
        for key, value in fields.items():
            set_parts.append(f"{key} = ${idx}")
            args.append(value)
            idx += 1

        args.extend([entry_id, user_id])
        result = await self._pool.fetchrow(
            f"UPDATE trade_journal SET {', '.join(set_parts)}, updated_at = NOW() "  # noqa: S608
            f"WHERE id = ${idx} AND user_id = ${idx + 1} RETURNING *",
            *args,
        )
        if not result:
            raise NotFoundError("Journal entry", str(entry_id))
        return self._to_entry(result)

    async def delete_entry(self, entry_id: int, user_id: str) -> None:
        result = await self._pool.execute(
            "DELETE FROM trade_journal WHERE id = $1 AND user_id = $2",
            entry_id, user_id,
        )
        if result == "DELETE 0":
            raise NotFoundError("Journal entry", str(entry_id))

    @staticmethod
    def _to_entry(row: Any) -> JournalEntry:
        return JournalEntry(
            id=row["id"],
            user_id=row.get("user_id", ""),
            strategy_id=row.get("strategy_id", ""),
            order_id=row.get("order_id", ""),
            title=row.get("title", ""),
            body=row.get("body", ""),
            sentiment=row.get("sentiment", "neutral"),
            tags=list(row.get("tags", [])),
            created_at=row.get("created_at"),
            updated_at=row.get("updated_at"),
        )
