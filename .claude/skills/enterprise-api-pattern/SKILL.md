---
name: enterprise-api-pattern
description: Pattern for creating new API endpoints following the 9-layer enterprise architecture
---

# Enterprise API Pattern

When creating or modifying ANY backend API endpoint, follow this checklist:

## New Endpoint Checklist

1. **Response schema** in `api/v1/schemas/<domain>.py` — Pydantic model with `response_model=`
2. **Service method** in `services/base.py` — add to existing ABC or create new one
3. **Service impl** in `services/impl/<name>_service.py` — business logic here, NOT in endpoint
4. **DI factory** in `api/deps.py` — `get_<name>_service()` with lazy imports
5. **Endpoint** in `api/v1/endpoints/<module>.py` — thin handler: parse → call service → return mapped response
6. **Router mount** in `api/v1/router.py` — `api_router.include_router(module.router, prefix=..., tags=[...])`
7. **Conftest override** in `tests/conftest.py` — `app.dependency_overrides[get_*_service]`
8. **Test** in `tests/test_<module>.py` — at minimum: 200 OK + response body assertion

## Rules

- Endpoint handler: MAX 15 lines of business logic
- Endpoint MUST NOT import `redis`, `asyncpg`, `aioredis` directly
- Service ABCs: ZERO infra imports (QCLAW Q-Logic)
- Service impls: lazy imports inside method bodies only
- All Redis access through `RedisReader`/`RedisWriter` protocols
- Use `ChetakError` subclasses (NotFoundError, ValidationError) — NOT raw `HTTPException`
- Use `require_roles()` or `require_permission()` for auth — NEVER skip

## File Locations

```
api/v1/endpoints/<module>.py    → Thin HTTP handler (Q-Command)
api/v1/schemas/<domain>.py      → Pydantic response models
api/v1/mappers/<domain>.py      → dataclass ↔ Pydantic conversion
services/base.py                → Service ABC (Q-Logic contract)
services/impl/<name>_service.py → Service implementation
api/deps.py                     → DI factory
```
