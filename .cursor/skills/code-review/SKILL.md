---
name: code-review
description: Reviews code for CLAW architecture compliance, security issues, and best practices. Use when asked to review code, check compliance, validate architecture, or audit a file/module for quality.
---

# Code Review Skill

Perform comprehensive code review focusing on CLAW compliance, security, and best practices.

## When to Use

- User asks "review this code", "check this file", "is this correct"
- Before merging significant changes
- After implementing a new feature
- When onboarding to understand code quality

## Review Process

### Step 1: Identify Layer

Determine which CLAW layer the file belongs to:

| Path Pattern | Layer | Rules |
|--------------|-------|-------|
| `api/`, `routes/`, `endpoints/` | Command | Max 15 lines logic, parse/delegate/format |
| `oms/`, `strategies/`, `risk/`, `services/` | Logic | NO infra imports |
| `repositories/`, `adapters/`, `clients/` | Adapter | Implement Logic interfaces |
| `tasks/`, `engine.py`, `processor.py` | Worker | Delegate to Logic |

### Step 2: Check Layer Compliance

#### For Command Layer
- [ ] Handler has < 15 lines of business logic
- [ ] Input validation via Pydantic
- [ ] Delegates to Logic layer (not direct DB access)
- [ ] Returns proper response model
- [ ] Has `Depends()` for auth/db

#### For Logic Layer
- [ ] **CRITICAL**: No imports from `asyncpg`, `redis`, `aiokafka`, `grpc`, `httpx`, broker SDKs
- [ ] Pure functions where possible
- [ ] Uses Protocol/ABC for external dependencies
- [ ] Testable without mocks for infra

#### For Adapter Layer
- [ ] Implements interfaces from Logic layer
- [ ] Handles connection pooling properly
- [ ] Has proper error handling for external failures
- [ ] Uses async for all I/O

#### For Worker Layer
- [ ] Delegates heavy logic to Logic layer
- [ ] Proper task retry configuration
- [ ] Handles failures gracefully
- [ ] Uses appropriate timeouts

### Step 3: Check Code Standards

#### Python Standards
- [ ] `from __future__ import annotations` present
- [ ] Type hints on all function signatures
- [ ] Pydantic v2 for data models
- [ ] No `dict` for domain objects
- [ ] Async for all I/O operations
- [ ] Proper exception handling (not bare `except`)
- [ ] Logging with context (pod_name, request_id)

#### TypeScript Standards
- [ ] Strict TypeScript (no `any`)
- [ ] Proper component typing
- [ ] Error boundaries where needed
- [ ] React Query for server state
- [ ] Zustand for client state

### Step 4: Security Review

- [ ] No hardcoded secrets
- [ ] Auth required on sensitive endpoints
- [ ] Input validation/sanitization
- [ ] No SQL injection vulnerabilities
- [ ] No command injection
- [ ] Proper CORS configuration
- [ ] Rate limiting on auth endpoints

### Step 5: Performance Review

- [ ] No N+1 queries
- [ ] Proper pagination
- [ ] Connection pooling configured
- [ ] Caching where appropriate
- [ ] Async operations used correctly
- [ ] No blocking calls in async context

## Output Format

```markdown
# Code Review: {file_path}

## Summary
- **Layer**: {Command|Logic|Adapter|Worker}
- **Compliance**: {Pass|Fail}
- **Issues Found**: {count}
- **Severity**: {Critical|High|Medium|Low}

## Layer Compliance
{Pass/fail for each check}

## Issues

### Issue 1: {title}
- **Severity**: {Critical|High|Medium|Low}
- **Line**: {line_number}
- **Description**: {description}
- **Fix**: {suggested_fix}

## Recommendations
1. {recommendation}
2. {recommendation}

## Verdict
{APPROVED | CHANGES_REQUIRED | BLOCKED}
```

## Quick Checks

### Infra Import Check (Logic Layer)
```python
# These should NEVER appear in Logic layer:
import asyncpg       # BLOCKED
import redis         # BLOCKED
import aiokafka      # BLOCKED
import grpc          # BLOCKED
import httpx         # BLOCKED
from fyers_api ...   # BLOCKED
from kiteconnect ... # BLOCKED
```

### Handler Size Check (Command Layer)
If a handler has more than 15 lines of non-trivial logic, flag it:
```python
# BAD - too much logic
@router.post("/order")
async def create_order(...):
    # 20+ lines of business logic here
    ...

# GOOD - delegates to Logic layer
@router.post("/order")
async def create_order(...):
    order = await order_service.create(request)
    return OrderResponse.model_validate(order)
```

## Severity Definitions

| Severity | Meaning | Action |
|----------|---------|--------|
| Critical | Security vulnerability, data loss risk | Block merge |
| High | CLAW violation, missing tests for critical path | Request changes |
| Medium | Code smell, missing type hints | Recommend fix |
| Low | Style issue, minor improvement | Optional |
