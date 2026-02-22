# Testing Infrastructure

## Test Frameworks

**Python:** pytest >=8.0.0 + pytest-asyncio >=0.23.0 + pytest-cov >=4.1.0
**Frontend:** vitest 3.0.0 + @testing-library/react 16.0.0 + msw 2.12.10 (API mocking)
**Linting:** ruff (Python), eslint (TypeScript), mypy (type checking)

## Test Organization

**Location:** Co-located `tests/` directory in each service and package
**Naming:** `test_*.py` (Python), `*.test.tsx` / `*.test.ts` (frontend)

## Test Counts (2026-02-23)

| Suite | Count | Command |
|-------|-------|---------|
| Backend (forge) | 202 | `cd services/backend && pytest tests/ -v` |
| Strategy Engine (brain) | 300 | `cd services/strategy-engine && pytest tests/ -v` |
| Feed Processor (scout) | 42 | `cd services/feed-processor && pytest tests/ -v` |
| Simulation (arena) | 25 | `cd services/simulation && pytest tests/ -v` |
| Strategies | 92 | `cd packages/chetak-strategies && pytest tests/ -v` |
| Config Common | 51 | `cd packages/chetak-config-common && pytest tests/ -v` |
| Infra Common | 17 | `cd packages/chetak-infra-common && pytest tests/ -v` |
| Analytics Common | 53 | `cd packages/chetak-analytics-common && pytest tests/ -v` |
| Events | 7 | `cd packages/chetak-events && pytest tests/ -v` |
| Projections | 15 | `cd packages/chetak-projections && pytest tests/ -v` |
| Risk Common | 23 | `cd packages/chetak-risk-common && pytest tests/ -v` |
| Models | 5 | `cd packages/chetak-models && pytest tests/ -v` |
| Frontend (visor) | 223 | `cd services/frontend && npm test` |
| **Total** | **1055** | |

## Testing Patterns

### Unit Tests

**Approach:** Pure function testing with mocked dependencies. Async tests use `pytest-asyncio`.
**Location:** `services/*/tests/test_*.py`, `packages/*/tests/test_*.py`
**Mocking:** `unittest.mock.AsyncMock` for async dependencies, `MagicMock` for sync.

**Example pattern:**
```python
@pytest.fixture
def gateway():
    gw = LocalOMSGateway()
    gw.configure(router=mock_router, lifecycle=mock_lifecycle, ...)
    return gw

async def test_kill_switch_rejects_order(gateway):
    gateway._kill_switch.update_state(KillSwitchState.HALTED, ...)
    result = await gateway.submit_order(sample_request)
    assert result.status == "rejected"
```

**Key conventions:**
- `conftest.py` loads `src.main` which triggers all imports — keep test fixtures lightweight
- RiskLayer3 has 1s TTL window — use distinct orders in tests to avoid duplicate rejection
- `from __future__ import annotations` in test files too

### Integration Tests

**Approach:** Require Docker infrastructure (TimescaleDB, Redis, Kafka)
**Location:** `services/backend/tests/integration/`
**Execution:** `./scripts/run-integration-tests.ps1` (Windows) or `.sh` (Linux)
**Count:** 69 integration tests (subset of backend total)

### Frontend Tests

**Approach:** Component testing with vitest + @testing-library/react. API mocking via msw.
**Location:** `services/frontend/src/**/*.test.tsx`
**Environment:** jsdom
**Execution:** `cd services/frontend && npm test`

## Test Execution

**All Python suites:** `cd <package-or-service> && pytest tests/ -v`
**All frontend:** `cd services/frontend && npm test`
**Linting:** `ruff check services/ packages/`
**Type checking:** `mypy services/backend/src/`

## Coverage

**Current:** Not formally measured (no coverage gates in CI)
**Goals:** Not documented
**Enforcement:** None (quality enforced via audit agents instead)

## Gotchas

- `conftest.py` imports `src.main` → ALL modules loaded. Lazy import failures cascade.
- RiskLayer3 duplicate detection: 1s TTL. Same order within 1s = rejected in tests.
- Python 3.12 `UnionType`: `get_type_hints()` returns `types.UnionType` not `typing.Union`.
- Optional deps (scipy, py_vollib_vectorized): Must use `__getattr__` lazy-load in `__init__.py`.
