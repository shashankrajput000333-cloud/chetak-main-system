"""Trade journal endpoints -- CRUD for trade annotations and notes."""
from __future__ import annotations

import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ....core.auth import require_roles
from ...deps import get_db_pool

router = APIRouter()


class JournalEntryCreate(BaseModel):
    title: str
    body: str = ""
    order_id: str | None = None
    strategy_id: str | None = None
    tags: list[str] = []
    sentiment: str = "neutral"  # bullish, bearish, neutral


class JournalEntryUpdate(BaseModel):
    title: str | None = None
    body: str | None = None
    tags: list[str] | None = None
    sentiment: str | None = None


class JournalEntryResponse(BaseModel):
    id: int
    user_id: int
    order_id: str | None = None
    strategy_id: str | None = None
    title: str
    body: str = ""
    tags: list[str] = []
    sentiment: str = "neutral"
    created_at: str = ""
    updated_at: str = ""


@router.get("/", response_model=list[JournalEntryResponse])
async def list_journal_entries(
    strategy_id: str | None = None,
    order_id: str | None = None,
    tag: str | None = None,
    limit: int = 50,
    user: dict = Depends(require_roles("admin", "trader", "viewer")),
    pool=Depends(get_db_pool),
):
    """List journal entries with optional filters."""
    conditions = ["user_id = $1"]
    args: list = [int(user.get("user_id", 0))]
    idx = 2

    if strategy_id:
        conditions.append(f"strategy_id = ${idx}")
        args.append(strategy_id)
        idx += 1
    if order_id:
        conditions.append(f"order_id = ${idx}")
        args.append(order_id)
        idx += 1
    if tag:
        conditions.append(f"${idx} = ANY(tags)")
        args.append(tag)
        idx += 1

    args.append(min(limit, 200))
    where = " AND ".join(conditions)
    rows = await pool.fetch(
        f"SELECT * FROM trade_journal WHERE {where} ORDER BY created_at DESC LIMIT ${idx}",
        *args,
    )
    return [_row_to_response(r) for r in rows]


@router.post("/", response_model=JournalEntryResponse, status_code=201)
async def create_journal_entry(
    req: JournalEntryCreate,
    user: dict = Depends(require_roles("admin", "trader")),
    pool=Depends(get_db_pool),
):
    """Create a new journal entry."""
    if req.sentiment not in ("bullish", "bearish", "neutral"):
        raise HTTPException(status_code=400, detail="Sentiment must be bullish, bearish, or neutral")

    user_id = int(user.get("user_id", 0))
    row = await pool.fetchrow(
        """
        INSERT INTO trade_journal (user_id, order_id, strategy_id, title, body, tags, sentiment)
        VALUES ($1, $2, $3, $4, $5, $6, $7)
        RETURNING *
        """,
        user_id,
        req.order_id,
        req.strategy_id,
        req.title,
        req.body,
        req.tags,
        req.sentiment,
    )
    return _row_to_response(row)


@router.get("/{entry_id}", response_model=JournalEntryResponse)
async def get_journal_entry(
    entry_id: int,
    user: dict = Depends(require_roles("admin", "trader", "viewer")),
    pool=Depends(get_db_pool),
):
    """Get a specific journal entry."""
    row = await pool.fetchrow(
        "SELECT * FROM trade_journal WHERE id = $1 AND user_id = $2",
        entry_id,
        int(user.get("user_id", 0)),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Journal entry not found")
    return _row_to_response(row)


@router.patch("/{entry_id}", response_model=JournalEntryResponse)
async def update_journal_entry(
    entry_id: int,
    req: JournalEntryUpdate,
    user: dict = Depends(require_roles("admin", "trader")),
    pool=Depends(get_db_pool),
):
    """Update a journal entry."""
    user_id = int(user.get("user_id", 0))
    existing = await pool.fetchrow(
        "SELECT * FROM trade_journal WHERE id = $1 AND user_id = $2",
        entry_id,
        user_id,
    )
    if not existing:
        raise HTTPException(status_code=404, detail="Journal entry not found")

    updates = req.model_dump(exclude_unset=True)
    if not updates:
        return _row_to_response(existing)

    sets: list[str] = []
    args: list = []
    idx = 1
    for key, val in updates.items():
        if val is not None:
            sets.append(f"{key} = ${idx}")
            args.append(val)
            idx += 1
    sets.append(f"updated_at = NOW()")
    args.append(entry_id)
    args.append(user_id)

    row = await pool.fetchrow(
        f"UPDATE trade_journal SET {', '.join(sets)} WHERE id = ${idx} AND user_id = ${idx + 1} RETURNING *",
        *args,
    )
    return _row_to_response(row)


@router.delete("/{entry_id}", status_code=204)
async def delete_journal_entry(
    entry_id: int,
    user: dict = Depends(require_roles("admin", "trader")),
    pool=Depends(get_db_pool),
):
    """Delete a journal entry."""
    result = await pool.execute(
        "DELETE FROM trade_journal WHERE id = $1 AND user_id = $2",
        entry_id,
        int(user.get("user_id", 0)),
    )
    if result == "DELETE 0":
        raise HTTPException(status_code=404, detail="Journal entry not found")


def _row_to_response(row) -> JournalEntryResponse:
    return JournalEntryResponse(
        id=row["id"],
        user_id=row["user_id"],
        order_id=row.get("order_id"),
        strategy_id=row.get("strategy_id"),
        title=row["title"],
        body=row.get("body", ""),
        tags=list(row.get("tags", [])),
        sentiment=row.get("sentiment", "neutral"),
        created_at=str(row["created_at"]) if row.get("created_at") else "",
        updated_at=str(row["updated_at"]) if row.get("updated_at") else "",
    )
