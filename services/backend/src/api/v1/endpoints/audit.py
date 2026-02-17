"""Audit log API endpoints -- read-only access for admin users."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from ....core.auth import require_roles
from ...deps import get_db_pool

router = APIRouter()
logger = logging.getLogger(__name__)


class AuditEntryResponse(BaseModel):
    id: int
    action: str
    user_id: int | None = None
    username: str = ""
    ip_address: str = ""
    resource_type: str = ""
    resource_id: str = ""
    old_value: str | None = None
    new_value: str | None = None
    result: str = "success"
    details: str = ""
    request_id: str = ""
    created_at: str = ""


class AuditLogResponse(BaseModel):
    entries: list[AuditEntryResponse]
    total: int
    page: int
    page_size: int


@router.get("/", response_model=AuditLogResponse)
async def list_audit_log(
    _: dict = Depends(require_roles("admin")),
    pool=Depends(get_db_pool),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    action: str | None = Query(None),
    username: str | None = Query(None),
    resource_type: str | None = Query(None),
    search: str | None = Query(None),
):
    """List audit log entries with pagination and filters. Requires admin role."""
    offset = (page - 1) * page_size
    conditions: list[str] = []
    params: list = []
    param_idx = 1

    if action:
        conditions.append(f"action = ${param_idx}")
        params.append(action)
        param_idx += 1

    if username:
        conditions.append(f"username ILIKE ${param_idx}")
        params.append(f"%{username}%")
        param_idx += 1

    if resource_type:
        conditions.append(f"resource_type = ${param_idx}")
        params.append(resource_type)
        param_idx += 1

    if search:
        conditions.append(
            f"(action ILIKE ${param_idx} OR username ILIKE ${param_idx} "
            f"OR resource_type ILIKE ${param_idx} OR resource_id ILIKE ${param_idx})"
        )
        params.append(f"%{search}%")
        param_idx += 1

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    async with pool.acquire() as conn:
        # Get total count
        count_row = await conn.fetchval(
            f"SELECT COUNT(*) FROM audit_log {where}", *params
        )

        # Fetch page
        rows = await conn.fetch(
            f"""
            SELECT id, action, user_id, username, ip_address,
                   resource_type, resource_id, old_value, new_value,
                   result, details, request_id, created_at
            FROM audit_log
            {where}
            ORDER BY created_at DESC
            LIMIT ${param_idx} OFFSET ${param_idx + 1}
            """,
            *params,
            page_size,
            offset,
        )

    entries = [
        AuditEntryResponse(
            id=row["id"],
            action=row["action"],
            user_id=row["user_id"],
            username=row["username"] or "",
            ip_address=row["ip_address"] or "",
            resource_type=row["resource_type"] or "",
            resource_id=row["resource_id"] or "",
            old_value=row["old_value"],
            new_value=row["new_value"],
            result=row["result"] or "success",
            details=row["details"] or "",
            request_id=row["request_id"] or "",
            created_at=str(row["created_at"] or ""),
        )
        for row in rows
    ]

    return AuditLogResponse(
        entries=entries,
        total=count_row or 0,
        page=page,
        page_size=page_size,
    )


class ComplianceReportResponse(BaseModel):
    task_id: str
    status: str = "generating"


@router.post("/compliance-report", response_model=ComplianceReportResponse)
async def generate_compliance_report(
    _: dict = Depends(require_roles("admin")),
    period_days: int = Query(7, ge=1, le=90),
):
    """Trigger async compliance report generation via worker. Returns task ID for polling."""
    try:
        from celery import Celery

        worker_app = Celery("chetak-worker", broker="redis://pulse:6379/0")
        result = worker_app.send_task(
            "worker.generate_compliance_report",
            args=[period_days],
            queue="notifications",
        )
        return ComplianceReportResponse(task_id=result.id, status="generating")
    except Exception as exc:
        logger.exception("Failed to enqueue compliance report task")
        raise HTTPException(status_code=500, detail=str(exc))
