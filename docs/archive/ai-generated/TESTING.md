> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Testing Guide

**Last Updated:** 2026-01-24

## Overview

This document provides a comprehensive guide to testing the Chetak HFT Trading Platform.

## Test Structure

```
backend/tests/
├── unit/           # Unit tests for individual modules
├── integration/    # Integration tests for API endpoints
├── component/      # Component tests for auth/trading flows
└── e2e/           # End-to-end tests
```

## Running Tests

### Prerequisites

1. Start test database:
```bash
docker-compose -f docker-compose.test.yml up -d
```

2. Set environment variables:
```bash
export DATABASE_URL="postgresql+asyncpg://test:test@localhost:5433/trading_test_db"
export REDIS_URL="redis://localhost:6380/0"
export SECRET_KEY="test-secret-key"
```

### Running Unit Tests

```bash
cd backend
python -m pytest tests/unit/ -v
```

### Running Integration Tests

```bash
cd backend
python -m pytest tests/integration/ -v
```

### Running All Tests

```bash
cd backend
python -m pytest tests/ -v --cov=app --cov-report=html
```

### Running Tests in Docker

```bash
docker run --rm --network test-network \
  -e DATABASE_URL="postgresql+asyncpg://test:test@postgres-test:5432/trading_test_db" \
  -e REDIS_URL="redis://redis-test:6379/0" \
  -e SECRET_KEY="test-secret-key" \
  advance-trading-app-cursor-backend \
  python -m pytest tests/ -v
```

## Test Coverage

### Backend Coverage (~40-50%)

**Well Tested:**
- Core: config, database, security
- Brokers: zerodha, upstox, shoonya, fyers_auth
- Order management
- Strategies

**Needs More Tests:**
- Celery tasks
- Advanced order service
- Bot service
- Strategy marketplace service

### Frontend Coverage (<5%)

- Only basic smoke test exists
- Component tests needed
- Integration tests needed

## Writing Tests

### Unit Test Example

```python
import pytest
from app.core.config import settings

def test_settings_loaded():
    assert settings is not None
    assert settings.SECRET_KEY is not None
```

### Integration Test Example

```python
import pytest
from httpx import AsyncClient
from app.main import app

@pytest.mark.asyncio
async def test_health_endpoint():
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
```

## CI/CD Integration

Tests run automatically on:
- Pull requests
- Pushes to main branch
- Scheduled nightly builds

See `.github/workflows/` for CI configuration.
