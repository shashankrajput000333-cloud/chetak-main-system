# Workflow: Add a New API Endpoint

## Overview
Step-by-step guide to add a new REST API endpoint to the Chetak backend service.

## Prerequisites
- Understanding of CLAW architecture (Command -> Logic -> Adapter)
- FastAPI knowledge
- Pydantic for request/response models

---

## Step 1: Design the Endpoint

Before writing code, define:

| Attribute | Value |
|-----------|-------|
| **HTTP Method** | GET / POST / PUT / PATCH / DELETE |
| **Path** | `/api/v1/{resource}/{action}` |
| **Auth Required?** | Yes (most endpoints) / No (public) |
| **PIN Required?** | Yes (trading actions) / No |
| **Request Body** | Pydantic model or None |
| **Response Model** | Pydantic model |
| **Rate Limited?** | Yes (auth endpoints) / No |

### Path Naming Convention
```
GET    /api/v1/strategies          # List resources
GET    /api/v1/strategies/{id}     # Get single resource
POST   /api/v1/strategies          # Create resource
PATCH  /api/v1/strategies/{id}     # Update resource
DELETE /api/v1/strategies/{id}     # Delete resource
POST   /api/v1/trading/orders      # Action (side-effect)
```

## Step 2: Create Request/Response Models

File: `services/backend/src/api/v1/schemas/{resource}.py`

```python
"""Schemas for {resource} endpoints."""
from __future__ import annotations

from pydantic import BaseModel, Field


class CreateThingRequest(BaseModel):
    """Request to create a new thing."""
    name: str = Field(..., min_length=1, max_length=100)
    value: float = Field(..., ge=0)
    description: str | None = None


class ThingResponse(BaseModel):
    """Single thing response."""
    id: int
    name: str
    value: float
    description: str | None
    created_at: str

    model_config = {"from_attributes": True}


class ThingListResponse(BaseModel):
    """Paginated list of things."""
    items: list[ThingResponse]
    total: int
    page: int
    page_size: int
```

## Step 3: Create the Endpoint (Command Layer)

File: `services/backend/src/api/v1/endpoints/{resource}.py`

```python
"""API endpoints for {resource}."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from core.auth import get_current_user
from api.v1.schemas.{resource} import (
    CreateThingRequest,
    ThingResponse,
    ThingListResponse,
)
# Import Logic layer (NOT Adapter directly)
from services.thing_service import ThingService

router = APIRouter(prefix="/things", tags=["Things"])


@router.get("", response_model=ThingListResponse)
async def list_things(
    page: int = 1,
    page_size: int = 20,
    user=Depends(get_current_user),
):
    """List all things for the current user."""
    service = ThingService()  # or inject via Depends
    items, total = await service.list_for_user(user.id, page, page_size)
    return ThingListResponse(
        items=[ThingResponse.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=ThingResponse, status_code=status.HTTP_201_CREATED)
async def create_thing(
    body: CreateThingRequest,
    user=Depends(get_current_user),
):
    """Create a new thing."""
    service = ThingService()
    result = await service.create(user.id, body)
    return ThingResponse.model_validate(result)


@router.get("/{thing_id}", response_model=ThingResponse)
async def get_thing(
    thing_id: int,
    user=Depends(get_current_user),
):
    """Get a single thing by ID."""
    service = ThingService()
    result = await service.get_by_id(thing_id, user.id)
    if not result:
        raise HTTPException(status_code=404, detail="Thing not found")
    return ThingResponse.model_validate(result)
```

### CLAW Rules for Command Layer:
- **Max 15 lines of business logic** per handler.
- Parse input, validate, delegate to Logic (Service), format response.
- Never import `asyncpg`, `redis`, `aiokafka`, or broker SDKs here.

## Step 4: Create Service (Logic Layer)

File: `services/backend/src/services/thing_service.py`

```python
"""Business logic for things."""
from __future__ import annotations

from repositories.base import ThingRepository
from repositories.postgres import PostgresThingRepository


class ThingService:
    """Pure business logic -- no infrastructure imports."""

    def __init__(self, repo: ThingRepository | None = None):
        self._repo = repo or PostgresThingRepository()

    async def list_for_user(self, user_id: int, page: int, page_size: int):
        offset = (page - 1) * page_size
        items = await self._repo.list_by_user(user_id, offset, page_size)
        total = await self._repo.count_by_user(user_id)
        return items, total

    async def create(self, user_id: int, data):
        # Validate business rules
        if data.value > 1_000_000:
            raise ValueError("Value exceeds maximum allowed")
        return await self._repo.insert(user_id, data.name, data.value, data.description)

    async def get_by_id(self, thing_id: int, user_id: int):
        result = await self._repo.get(thing_id)
        if result and result.user_id != user_id:
            return None  # Don't expose other users' data
        return result
```

## Step 5: Create Repository (Adapter Layer)

If not already in `repositories/base.py`, add the abstract interface:

```python
class ThingRepository(ABC):
    @abstractmethod
    async def list_by_user(self, user_id: int, offset: int, limit: int) -> list: ...

    @abstractmethod
    async def count_by_user(self, user_id: int) -> int: ...

    @abstractmethod
    async def get(self, thing_id: int): ...

    @abstractmethod
    async def insert(self, user_id: int, name: str, value: float, description: str | None): ...
```

And the concrete implementation in `repositories/postgres.py`.

## Step 6: Register the Router

In `services/backend/src/api/v1/router.py`:

```python
from api.v1.endpoints.{resource} import router as things_router

api_router.include_router(things_router)
```

## Step 7: Add Database Migration (if needed)

```bash
cd services/backend
alembic revision -m "add_things_table"
```

```sql
-- In services/backend/alembic/versions/NNNN_add_things_table.py (upgrade function)
CREATE TABLE IF NOT EXISTS things (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    name VARCHAR(100) NOT NULL,
    value DOUBLE PRECISION NOT NULL DEFAULT 0,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_things_user_id ON things(user_id);
```

## Step 8: Write Tests

```python
# tests/unit/api/test_things.py
import pytest
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_create_thing(authenticated_client: AsyncClient):
    resp = await authenticated_client.post("/api/v1/things", json={
        "name": "Test Thing",
        "value": 42.0,
    })
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "Test Thing"
    assert data["value"] == 42.0

@pytest.mark.asyncio
async def test_list_things_empty(authenticated_client: AsyncClient):
    resp = await authenticated_client.get("/api/v1/things")
    assert resp.status_code == 200
    assert resp.json()["total"] == 0

@pytest.mark.asyncio
async def test_get_thing_not_found(authenticated_client: AsyncClient):
    resp = await authenticated_client.get("/api/v1/things/999")
    assert resp.status_code == 404
```

## Step 9: Update Documentation

Document the endpoint in your service's `README.md` or inline docstrings (FastAPI auto-generates OpenAPI at `/docs`):

```markdown
### Things

#### List Things
`GET /api/v1/things?page=1&page_size=20`

**Auth**: Required (Bearer token)

**Response** (200):
| Field | Type | Description |
|-------|------|-------------|
| items | array | List of Thing objects |
| total | int | Total count |
| page | int | Current page |
| page_size | int | Items per page |
```

## Step 10: Test End-to-End

```bash
# Start backend (forge)
docker compose -f infrastructure/docker/docker-compose.yml up -d forge

# Create
curl -X POST http://localhost:8000/api/v1/things \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name": "Test", "value": 42.0}'

# List
curl http://localhost:8000/api/v1/things \
  -H "Authorization: Bearer $TOKEN"

# Get
curl http://localhost:8000/api/v1/things/1 \
  -H "Authorization: Bearer $TOKEN"
```

---

## Checklist
- [ ] Endpoint designed (method, path, auth, models)
- [ ] Request/response Pydantic schemas created
- [ ] Endpoint handler in `api/v1/endpoints/` (Command layer)
- [ ] Service class in `services/` (Logic layer)
- [ ] Repository interface + implementation (Adapter layer)
- [ ] Router registered in `api/v1/router.py`
- [ ] Database table/migration created (if needed)
- [ ] Unit tests written and passing
- [ ] Endpoint documented (service README or OpenAPI docstrings)
- [ ] CLAW rules followed (< 15 lines logic in handler, no infra imports in Logic)
