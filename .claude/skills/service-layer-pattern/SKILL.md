---
name: service-layer-pattern
description: Pattern for creating service ABCs and implementations in the backend service layer
---

# Service Layer Pattern

When adding business logic to the backend, it MUST go through a service — never inline in endpoints.

## Creating a New Service

### Step 1: Define ABC in `services/base.py`

```python
class FooService(ABC):
    """One-line description."""

    @abstractmethod
    async def get_thing(self, id: str) -> dict[str, Any]: ...

    @abstractmethod
    async def list_things(self, *, limit: int = 100) -> list[dict[str, Any]]: ...
```

Rules:
- ZERO imports from `redis`, `asyncpg`, `kafka`, `httpx`
- Accept `RedisReader`/`RedisWriter` protocols, NOT concrete Redis classes
- Return frozen dataclasses or plain dicts — NOT Pydantic models
- Raise `ChetakError` subclasses for domain errors

### Step 2: Create Implementation in `services/impl/foo_service.py`

```python
class FooServiceImpl(FooService):
    def __init__(self, foo_repo: FooRepository, redis_reader: RedisReader | None = None):
        self._repo = foo_repo
        self._redis = redis_reader

    async def get_thing(self, id: str) -> dict[str, Any]:
        record = await self._repo.get_by_id(id)
        if not record:
            raise NotFoundError("Foo", id)
        return {"id": record.id, "name": record.name}
```

Rules:
- Lazy imports for optional deps: `import orjson` inside method body
- Constructor injection for ALL dependencies
- `RedisReader` protocol methods: `get(db, key)`, `scan_keys(db, pattern)`, `lrange(db, key, start, stop)`
- `RedisWriter` protocol methods: `set(db, key, value, ttl=)`, `publish(db, channel, msg)`, `delete(db, key)`

### Step 3: Add DI Factory in `api/deps.py`

```python
def get_foo_service(request: Request) -> FooService:
    from ..services.impl.foo_service import FooServiceImpl
    pool = _pool(request)
    reader, writer = _redis_adapters(request)
    return FooServiceImpl(foo_repo=PgFooRepository(pool), redis_reader=reader)
```

### Step 4: Wire in Conftest

```python
from src.api.deps import get_foo_service
# ... in client fixture:
from src.services.impl.foo_service import FooServiceImpl
app.dependency_overrides[get_foo_service] = lambda: FooServiceImpl(foo_repo=mock_repo)
```

### Step 5: Use in Endpoint

```python
@router.get("/things/{id}", response_model=ThingResponse)
async def get_thing(
    id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    svc: FooService = Depends(get_foo_service),
):
    data = await svc.get_thing(id)
    return ThingResponse(**data)
```
