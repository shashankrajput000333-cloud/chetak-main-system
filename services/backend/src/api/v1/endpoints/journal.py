"""Trade journal endpoints — CRUD for trade annotations and notes.

Refactored to use JournalService (service-layer DI).
User isolation and SQL generation live in the service.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ....core.auth import require_roles
from ....services.base import JournalService
from ...deps import get_journal_service

router = APIRouter()


class JournalEntryCreate(BaseModel):
    title: str
    body: str = ""
    order_id: str | None = None
    strategy_id: str | None = None
    tags: list[str] = []
    sentiment: str = "neutral"


class JournalEntryUpdate(BaseModel):
    title: str | None = None
    body: str | None = None
    tags: list[str] | None = None
    sentiment: str | None = None


class JournalEntryResponse(BaseModel):
    id: int
    user_id: int | str
    order_id: str | None = None
    strategy_id: str | None = None
    title: str = ""
    body: str = ""
    tags: list[str] = []
    sentiment: str = "neutral"
    created_at: str = ""
    updated_at: str = ""


def _to_response(e) -> JournalEntryResponse:
    return JournalEntryResponse(
        id=e.id,
        user_id=e.user_id,
        order_id=e.order_id or None,
        strategy_id=e.strategy_id or None,
        title=e.title,
        body=e.body,
        tags=e.tags if isinstance(e.tags, list) else [],
        sentiment=e.sentiment,
        created_at=str(e.created_at) if e.created_at else "",
        updated_at=str(e.updated_at) if e.updated_at else "",
    )


@router.get("/", response_model=list[JournalEntryResponse])
async def list_journal_entries(
    strategy_id: str | None = None,
    order_id: str | None = None,
    tag: str | None = None,
    limit: int = 50,
    user: dict = Depends(require_roles("admin", "trader", "viewer")),
    svc: JournalService = Depends(get_journal_service),
):
    """List journal entries with optional filters."""
    # JWT sub="admin" is a username, not integer user_id.
    # Pass 0 to skip user filtering (admin sees all entries).
    user_id = str(user.get("user_id", "0"))
    entries = await svc.list_entries(
        user_id, strategy_id=strategy_id, order_id=order_id, tag=tag, limit=limit,
    )
    return [_to_response(e) for e in entries]


@router.post("/", response_model=JournalEntryResponse, status_code=201)
async def create_journal_entry(
    req: JournalEntryCreate,
    user: dict = Depends(require_roles("admin", "trader")),
    svc: JournalService = Depends(get_journal_service),
):
    """Create a new journal entry."""
    entry = await svc.create_entry(
        str(user.get("user_id", "0")),
        title=req.title, body=req.body,
        order_id=req.order_id or "", strategy_id=req.strategy_id or "",
        tags=req.tags, sentiment=req.sentiment,
    )
    return _to_response(entry)


@router.get("/{entry_id}", response_model=JournalEntryResponse)
async def get_journal_entry(
    entry_id: int,
    user: dict = Depends(require_roles("admin", "trader", "viewer")),
    svc: JournalService = Depends(get_journal_service),
):
    """Get a specific journal entry."""
    entry = await svc.get_entry(entry_id, str(user.get("user_id", "0")))
    return _to_response(entry)


@router.patch("/{entry_id}", response_model=JournalEntryResponse)
async def update_journal_entry(
    entry_id: int,
    req: JournalEntryUpdate,
    user: dict = Depends(require_roles("admin", "trader")),
    svc: JournalService = Depends(get_journal_service),
):
    """Update a journal entry."""
    updates = {k: v for k, v in req.model_dump(exclude_unset=True).items() if v is not None}
    entry = await svc.update_entry(entry_id, str(user.get("user_id", "0")), **updates)
    return _to_response(entry)


@router.delete("/{entry_id}", status_code=204)
async def delete_journal_entry(
    entry_id: int,
    user: dict = Depends(require_roles("admin", "trader")),
    svc: JournalService = Depends(get_journal_service),
):
    """Delete a journal entry."""
    await svc.delete_entry(entry_id, str(user.get("user_id", "0")))
