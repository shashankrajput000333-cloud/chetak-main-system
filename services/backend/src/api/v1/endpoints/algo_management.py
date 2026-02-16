"""Algo Management API - SEBI Compliance.

Handles algorithm registration, approval workflows, and status management.
Only admin users can approve algorithms.

NOTE: This module requires SQLAlchemy AsyncEngine on ``app.state.db_engine``.
It is NOT registered in the router until that dependency is available.
"""
from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Body
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from ...deps import get_db_engine
from ....core.auth import get_current_user, require_roles

router = APIRouter()


class AlgoBase(BaseModel):
    algo_id: str
    strategy_name: str
    version: str
    description: str | None = None
    exchange_approval_ref: str | None = None
    max_order_value: float | None = None
    max_open_positions: int | None = None


class AlgoCreate(AlgoBase):
    pass


class AlgoUpdate(BaseModel):
    approval_status: str | None = None
    exchange_approval_ref: str | None = None
    description: str | None = None
    max_order_value: float | None = None
    max_open_positions: int | None = None


class AlgoResponse(AlgoBase):
    approval_status: str
    approved_at: str | None = None
    approved_by: str | None = None
    created_at: str
    updated_at: str
    created_by: str | None = None


@router.post("/register", response_model=AlgoResponse)
async def register_algo(
    algo: AlgoCreate,
    current_user: Annotated[dict, Depends(get_current_user)],
    db_engine: Annotated[AsyncEngine, Depends(get_db_engine)],
) -> dict[str, Any]:
    """
    Register a new algorithm (Draft/Pending state).
    """
    query = text("""
        INSERT INTO algo_registry (
            algo_id, strategy_name, version, description, 
            exchange_approval_ref, max_order_value, max_open_positions,
            created_by, approval_status
        ) VALUES (
            :algo_id, :strategy_name, :version, :description,
            :exchange_approval_ref, :max_order_value, :max_open_positions,
            :created_by, 'PENDING'
        )
        RETURNING *
    """)
    
    try:
        async with db_engine.begin() as conn:
            result = await conn.execute(query, {
                **algo.model_dump(),
                "created_by": current_user["sub"]
            })
            row = result.fetchone()
            
            if not row:
                raise HTTPException(status_code=500, detail="Failed to create algo")
                
            # Convert row to dict
            return dict(row._mapping)
            
    except Exception as e:
        if "unique constraint" in str(e).lower():
            raise HTTPException(status_code=400, detail="Algo ID already exists")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{algo_id}/approve", response_model=AlgoResponse)
async def approve_algo(
    algo_id: str,
    exchange_ref: Annotated[str, Body(embed=True)],
    current_user: Annotated[dict, Depends(require_roles("admin"))],
    db_engine: Annotated[AsyncEngine, Depends(get_db_engine)],
) -> dict[str, Any]:
    """
    Approve an algorithm (Admin only).
    """
    
    query = text("""
        UPDATE algo_registry
        SET approval_status = 'APPROVED',
            exchange_approval_ref = :exchange_ref,
            approved_at = NOW(),
            approved_by = :approved_by,
            updated_at = NOW()
        WHERE algo_id = :algo_id
        RETURNING *
    """)
    
    async with db_engine.begin() as conn:
        result = await conn.execute(query, {
            "algo_id": algo_id,
            "exchange_ref": exchange_ref,
            "approved_by": current_user["sub"]
        })
        row = result.fetchone()
        
        if not row:
            raise HTTPException(status_code=404, detail="Algo not found")
            
        return dict(row._mapping)


@router.put("/{algo_id}/reject", response_model=AlgoResponse)
async def reject_algo(
    algo_id: str,
    current_user: Annotated[dict, Depends(require_roles("admin"))],
    db_engine: Annotated[AsyncEngine, Depends(get_db_engine)],
) -> dict[str, Any]:
    """
    Reject an algorithm (Admin only).
    """
    
    query = text("""
        UPDATE algo_registry
        SET approval_status = 'REJECTED',
            updated_at = NOW()
        WHERE algo_id = :algo_id
        RETURNING *
    """)
    
    async with db_engine.begin() as conn:
        result = await conn.execute(query, {"algo_id": algo_id})
        row = result.fetchone()
        
        if not row:
            raise HTTPException(status_code=404, detail="Algo not found")
            
        return dict(row._mapping)


@router.get("/", response_model=list[AlgoResponse])
async def list_algos(
    current_user: Annotated[dict, Depends(get_current_user)],
    db_engine: Annotated[AsyncEngine, Depends(get_db_engine)],
    status: str | None = None,
) -> list[dict[str, Any]]:
    """
    List all algorithms, optionally filtered by status.
    """
    if status:
        query = text("SELECT * FROM algo_registry WHERE approval_status = :status ORDER BY created_at DESC")
        params = {"status": status}
    else:
        query = text("SELECT * FROM algo_registry ORDER BY created_at DESC")
        params = {}
        
    async with db_engine.connect() as conn:
        result = await conn.execute(query, params)
        return [dict(row._mapping) for row in result]


@router.get("/{algo_id}", response_model=AlgoResponse)
async def get_algo(
    algo_id: str,
    current_user: Annotated[dict, Depends(get_current_user)],
    db_engine: Annotated[AsyncEngine, Depends(get_db_engine)],
) -> dict[str, Any]:
    """
    Get algorithm details.
    """
    query = text("SELECT * FROM algo_registry WHERE algo_id = :algo_id")
    
    async with db_engine.connect() as conn:
        result = await conn.execute(query, {"algo_id": algo_id})
        row = result.fetchone()
        
        if not row:
            raise HTTPException(status_code=404, detail="Algo not found")
            
        return dict(row._mapping)
