# Chetak Trading Platform - Claude Code Agent Context

> **Purpose**: Master context file for Claude Code agents. Auto-loaded on session start.
> **Self-Adapting**: Configuration automatically adjusts based on detected environment, language, and framework.

## Auto-Detection (runs on session start)

This project auto-detects and adapts to:
- **OS**: Windows/Linux/macOS (commands adjust automatically)
- **Environment**: Development/Staging/Production/CI
- **Languages**: Python 3.12+, TypeScript 5.x
- **Frameworks**: FastAPI, React, Celery
- **Tools**: ruff, mypy, pytest, eslint, vitest

Run `/auto-configure` to see detected profile or refresh detection.

## Quick Reference

| Pod | Service | Port | Key Files |
|-----|---------|------|-----------|
| 5 | Backend/OMS | 8000 | `services/backend/src/` |
| 6 | Strategy Engine | 8002 | `services/strategy-engine/src/` |
| 4 | Feed Processor | 8001 | `services/feed-processor/src/` |
| 7 | Worker/Celery | 9100 | `services/worker/src/` |
| 8 | Simulation | 8003 | `services/simulation/src/` |
| 9 | Frontend | 3000 | `services/frontend/src/` |

## Architecture: CLAW Layering

Every service follows **CLAW** (Command-Logic-Adapter-Worker):

```
Command  -> API endpoints, gRPC handlers (parse input, delegate, format response)
Logic    -> Business rules, pure functions (NO infrastructure imports)
Adapter  -> DB repos, Redis, Kafka, broker SDKs (translate between Logic and external)
Worker   -> Celery tasks, background loops (orchestrate long-running ops)
```

**Critical Rule**: Logic layer must have ZERO imports from `asyncpg`, `redis`, `aiokafka`, `grpc`, `httpx`, or broker SDKs.

## Extension Points (Registry Pattern)

Add new capabilities without modifying core code:

```python
@register_strategy("name")      # New trading strategy
@register_indicator("name")     # New technical indicator
@register_execution_adapter("name")  # New broker
@register_risk_check            # New risk check
@register_order_type("name")    # New order type
@register_channel("name")       # New notification channel
```

## Key Commands

```bash
# Backend
cd services/backend && uvicorn src.main:app --reload --port 8000

# Frontend
cd services/frontend && npm run dev

# Tests (backend)
cd services/backend && pytest tests/ -v

# Tests (frontend)
cd services/frontend && npm test

# Docker full stack
docker-compose -f infrastructure/docker/docker-compose.yml up -d

# Lint
ruff check services/ packages/
mypy services/backend/src/
```

## File Patterns

| Pattern | Description |
|---------|-------------|
| `src/api/v1/endpoints/*.py` | API routes (Command layer) |
| `src/oms/*.py` | Order Management System (Logic layer) |
| `src/repositories/*.py` | Database access (Adapter layer) |
| `src/tasks/*.py` | Celery tasks (Worker layer) |
| `packages/chetak-strategies/` | Shared strategy library |
| `tests/unit/` | Unit tests (Logic layer) |
| `tests/integration/` | Integration tests (Adapter layer) |

## Code Standards

- Python 3.12+, `from __future__ import annotations` in every file
- Type hints on ALL function signatures
- Pydantic v2 for data models (never raw `dict`)
- Async-first: all I/O must be `async def`
- Max 15 lines of business logic per API handler
- Max 300 lines per file

## Redis DB Allocation

| DB | Purpose |
|----|---------|
| 0 | Celery/Worker |
| 1 | Feed/Ticks |
| 2 | Sessions/Engine |
| 3 | Cache/Sim |
| 4 | ML |
| 5 | OMS |

## Agent Skills Available

Use these skills via `/skill-name`:

| Skill | Model | Description |
|-------|-------|-------------|
| `/model-selector` | haiku | Select optimal model for a task |
| `/gap-audit` | sonnet | Audit implementation gaps vs architecture docs |
| `/phase-implement` | opus | Implement an enhancement phase from the plan |
| `/strategy-scaffold` | opus | Generate all files for a new trading strategy |
| `/code-review` | sonnet | Review code for CLAW compliance and best practices |
| `/test-generate` | sonnet | Generate tests appropriate for each CLAW layer |
| `/parallel-work` | opus | Coordinate multi-agent work and avoid conflicts |
| `/context-optimizer` | haiku | Optimize context loading for efficiency |
| `/change-tracker` | haiku | Document changes in CHANGELOG, ADRs, enhancements |
| `/auto-configure` | haiku | Detect project characteristics and adapt config |
| `/checklist` | haiku | Run pre-commit/PR/deploy checklists |

## Documentation Tracking

**IMPORTANT**: All changes must be documented. After completing work:

| Change Type | Update These Files |
|-------------|-------------------|
| Feature/Fix | `CHANGELOG.md`, `docs/design/IMPLEMENTATION_STATUS.md` |
| Architecture Decision | Create `docs/adr/ADR-NNN-title.md`, update CHANGELOG |
| Enhancement/Tuning | Create `docs/enhancements/ENH-NNN-title.md`, update CHANGELOG |
| Session Work | Create `docs/progress/YYYY-MM-DD-NN.md` |

Quick commands:
- Use `/change-tracker` skill after completing any work
- ADR template: `docs/adr/_TEMPLATE.md`
- Enhancement template: `docs/enhancements/_TEMPLATE.md`

## Context Loading Priority

When starting work, read in this order:

1. This file (`CLAUDE.md`) - already loaded
2. `docs/design/IMPLEMENTATION_STATUS.md` - current status
3. `.cursor/rules/claw-architecture.mdc` - CLAW rules (if modifying Python)
4. Specific service's `README.md` or main module

## Parallel Work Guidelines

When multiple agents work concurrently:

1. **File Locking**: One agent per file at a time
2. **Service Isolation**: Different agents can work on different pods
3. **Shared Packages**: Coordinate changes to `packages/` directory
4. **Test Before Commit**: Run tests in your pod before marking complete

## Common Patterns

### Adding an API Endpoint

```python
# 1. Command layer: services/backend/src/api/v1/endpoints/feature.py
@router.post("/feature", response_model=FeatureResponse)
async def create_feature(
    request: FeatureRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Delegate to Logic layer
    result = await feature_service.create(request, user.id)
    return FeatureResponse.model_validate(result)

# 2. Logic layer: services/backend/src/services/feature_service.py
async def create(request: FeatureRequest, user_id: int) -> Feature:
    # Pure business logic, no DB/Redis imports
    validate_feature(request)
    return Feature(...)

# 3. Adapter layer: services/backend/src/repositories/feature_repo.py
class FeatureRepository:
    async def save(self, feature: Feature) -> Feature:
        # DB interaction here
        ...
```

### Adding a Strategy

```python
# packages/chetak-strategies/src/chetak_strategies/builtin/my_strategy.py
from chetak_strategies import StrategyBase, register_strategy

@register_strategy("my_strategy")
class MyStrategy(StrategyBase):
    async def on_tick(self, tick) -> Signal | None:
        # Pure logic, no infra imports
        return None
```

## Model Selection (Cost-Optimized)

Use the right model for each task type to optimize cost and latency:

| Model | Use For | Examples |
|-------|---------|----------|
| **Opus** | Complex reasoning, architecture, security | Design decisions, multi-file refactoring, domain logic, debugging complex issues |
| **Sonnet** | Standard development (default) | Feature implementation, bug fixes, test writing, API endpoints |
| **Haiku** | Quick operations, simple edits | File search, config updates, formatting, typo fixes, status checks |

### Automatic Model Selection by Task

```
Opus (complex):
  - Architecture design, API design, schema design
  - Security audits, performance optimization
  - Domain/core layer changes (*/domain/*, */oms/*, *engine.py)
  - Planning phases, complex refactoring

Sonnet (standard):
  - Feature implementation, bug fixes
  - Test writing, documentation
  - Endpoint/component creation
  - Code review, migrations

Haiku (quick):
  - File/code search
  - Config files (*.json, *.yml, *.toml)
  - Formatting, linting fixes
  - Status checks, dependency lookups
```

### Skill Model Mapping

| Skill | Model | Rationale |
|-------|-------|-----------|
| `/phase-implement` | Opus | Multi-file, architectural |
| `/strategy-scaffold` | Opus | Domain logic, complex |
| `/parallel-work` | Opus | Coordination complexity |
| `/code-review` | Sonnet | Standard analysis |
| `/test-generate` | Sonnet | Standard generation |
| `/gap-audit` | Sonnet | Analysis task |
| `/context-optimizer` | Haiku | Quick lookup |
| `/change-tracker` | Haiku | Simple documentation |

### Cost Optimization

- Start with lowest-cost model that fits the task
- Escalate automatically on failure: Haiku → Sonnet → Opus
- Prefer Sonnet for most development work (best cost/capability ratio)

## Do's and Don'ts

**DO:**
- Read existing code before modifying
- Follow CLAW layering strictly
- Use registry decorators for extensions
- Run tests before committing
- Keep handlers thin (< 15 lines logic)
- Use appropriate model for task complexity

**DON'T:**
- Import infrastructure in Logic layer
- Edit registry `__init__.py` manually
- Skip type hints
- Use synchronous I/O in async code
- Create files > 300 lines
- Use Opus for simple searches (waste of resources)
