> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# CI/CD Pipeline Documentation

## Overview

The Chetak platform uses a multi-service microservices architecture with independent CI/CD pipelines for each pod. Each service has its own test suite, Docker build process, and deployment workflow.

> **QCLAW v2.0**: CI pipeline now includes test stages for `packages/chetak-events` (event schema + publisher tests) and `packages/chetak-projections` (projection consumer tests). Docker build stage includes `worker-projection` and `worker-compliance` images.

## Architecture

The platform consists of 7 independent services (pods):

| Pod | Service | Port | Language | Tests |
|-----|---------|------|----------|-------|
| 4 | Feed Processor | 8001 | Python | Integration |
| 5 | Backend/OMS | 8000 | Python | 220+ unit |
| 6 | Strategy Engine | 8002 | Python | 55 unit |
| 7 | Worker/Celery | 9100 | Python | N/A |
| 8 | Simulation | 8003 | Python | 25 unit |
| 9 | Frontend | 3000 | TypeScript | 223 unit |
| 10 | Telegram Bot | N/A | Python | N/A |

## Test Stage

Each service has independent test commands:

### Backend (Pod 5) - 220+ Tests

**Location**: `services/backend/tests/`

```bash
cd services/backend
pytest tests/ -v --tb=short --cov=src --cov-report=term-missing
```

**Test Coverage**:
- API endpoints: `tests/api/`
- OMS logic: `tests/oms/`
- Risk checks: `tests/risk/`
- Repositories: `tests/repositories/`
- Services: `tests/services/`

**Test Breakdown**:
- Unit tests: 180+
- Integration tests: 40+

**Key Test Files**:
- `tests/oms/test_gateway.py` - OMS gateway logic
- `tests/risk/test_portfolio_risk.py` - Portfolio risk calculations
- `tests/api/v1/endpoints/test_trading.py` - Trading API

### Strategy Engine (Pod 6) - 55 Tests

**Location**: `services/strategy-engine/tests/`

```bash
cd services/strategy-engine
pytest tests/ -v --tb=short
```

**Test Coverage**:
- Strategy execution: `tests/strategies/`
- Indicator calculations: `tests/indicators/`
- Signal generation: `tests/signals/`

**Key Test Files**:
- `tests/strategies/test_mean_reversion.py`
- `tests/strategies/test_momentum.py`
- `tests/engine/test_engine.py`

### Simulation (Pod 8) - 25 Tests

**Location**: `services/simulation/tests/`

```bash
cd services/simulation
pytest tests/ -v --tb=short
```

**Test Coverage**:
- Backtesting engine: `tests/backtesting/`
- Monte Carlo simulation: `tests/monte_carlo/`
- Walk-forward analysis: `tests/walk_forward/`

**Key Test Files**:
- `tests/backtesting/test_engine.py`
- `tests/monte_carlo/test_monte_carlo.py`

### Frontend (Pod 9) - 223 Tests

**Location**: `services/frontend/src/`

```bash
cd services/frontend
npx vitest run --coverage
```

**Test Coverage**:
- Components: `src/components/**/*.test.tsx`
- Hooks: `src/hooks/**/*.test.ts`
- Stores: `src/stores/**/*.test.ts`
- API client: `src/api/**/*.test.ts`

**Test Breakdown**:
- Component tests: 150+
- Hook tests: 30+
- Store tests: 25+
- API tests: 18+

**Key Test Files**:
- `src/components/ui/Badge.test.tsx`
- `src/components/ui/Card.test.tsx`
- `src/components/ui/Input.test.tsx`
- `src/api/endpoints/auth.test.ts`
- `src/api/endpoints/trading.test.ts`
- `src/hooks/useKeyboardShortcut.test.ts`
- `src/stores/analyticsStore.test.ts`

### Linting and Type Checking

**Python Services**:
```bash
# Linting (all services)
ruff check services/ packages/

# Type checking (backend only - most comprehensive)
mypy services/backend/src/
```

**Frontend**:
```bash
cd services/frontend
npm run lint        # ESLint
npm run type-check  # TypeScript compiler
```

**Configuration Files**:
- `ruff.toml` - Python linting rules
- `mypy.ini` - Type checking configuration
- `services/frontend/.eslintrc.cjs` - ESLint configuration
- `services/frontend/tsconfig.json` - TypeScript configuration

## Build Stage

Each service has a multi-stage Dockerfile optimized for production:

### Backend Dockerfile

**Location**: `services/backend/Dockerfile`

```dockerfile
# Stage 1: Builder
FROM python:3.12-slim AS builder
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Stage 2: Runtime
FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 appuser
COPY --from=builder --chown=appuser:appuser /root/.local /home/appuser/.local
COPY --chown=appuser:appuser src/ ./src/
USER appuser
ENV PATH=/home/appuser/.local/bin:$PATH
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Security Features**:
- Non-root user (`appuser`)
- Multi-stage build (smaller image)
- No dev dependencies in production
- Minimal base image (`python:3.12-slim`)

### Strategy Engine Dockerfile

**Location**: `services/strategy-engine/Dockerfile`

Similar structure to backend, runs on port 8002.

### Feed Processor Dockerfile

**Location**: `services/feed-processor/Dockerfile`

Similar structure, includes gRPC server on port 8001.

### Worker Dockerfile

**Location**: `services/worker/Dockerfile`

```dockerfile
# Same multi-stage pattern
CMD ["celery", "-A", "src.celery_app", "worker", "-l", "info"]
```

**ML Variant**: `services/worker/Dockerfile.ml`

Includes ML libraries (XGBoost, LightGBM, scikit-learn):

```dockerfile
COPY requirements-ml.txt .
RUN pip install --no-cache-dir --user -r requirements-ml.txt
```

### Simulation Dockerfile

**Location**: `services/simulation/Dockerfile`

Similar structure, runs on port 8003.

### Frontend Dockerfile

**Location**: `services/frontend/Dockerfile`

```dockerfile
# Stage 1: Build
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

# Stage 2: Production
FROM nginx:alpine
RUN adduser -D -u 1000 nginx || true
COPY --from=builder --chown=nginx:nginx /app/dist /usr/share/nginx/html
COPY --chown=nginx:nginx nginx.conf /etc/nginx/nginx.conf
COPY --chown=nginx:nginx docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh
USER nginx
EXPOSE 3000
ENTRYPOINT ["/docker-entrypoint.sh"]
CMD ["nginx", "-g", "daemon off;"]
```

**Features**:
- Vite build optimization
- Nginx with runtime config injection
- Non-root user
- Custom entrypoint for environment variable substitution

**Runtime Config**: `services/frontend/docker-entrypoint.sh`

```bash
#!/bin/sh
# Inject environment variables into config.js
envsubst < /usr/share/nginx/html/config.js.template > /usr/share/nginx/html/config.js
exec "$@"
```

### Telegram Bot Dockerfile

**Location**: `services/telegram-bot/Dockerfile`

```dockerfile
FROM python:3.11-slim  # Note: Uses Python 3.11 (others use 3.12)
WORKDIR /app
RUN useradd -m -u 1000 appuser
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=appuser:appuser src/ ./src/
USER appuser
CMD ["python", "src/bot.py"]
```

**Note**: No multi-stage build, no healthcheck (future improvement).

## Infrastructure

### Docker Compose

**Location**: `infrastructure/docker/docker-compose.yml`

Full stack deployment with 10 services:

```yaml
services:
  timescaledb:
    image: timescale/timescaledb:latest-pg14
    ports: ["5432:5432"]
    volumes:
      - ../timescaledb/init.sql:/docker-entrypoint-initdb.d/init.sql

  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]

  kafka:
    image: confluentinc/cp-kafka:7.5.0
    ports: ["9092:9092"]

  backend:
    build: ../../services/backend
    ports: ["8000:8000"]
    depends_on: [timescaledb, redis, kafka]

  strategy-engine:
    build: ../../services/strategy-engine
    ports: ["8002:8002"]

  feed-processor:
    build: ../../services/feed-processor
    ports: ["8001:8001"]

  worker:
    build: ../../services/worker
    depends_on: [redis, timescaledb]

  simulation:
    build: ../../services/simulation
    ports: ["8003:8003"]

  frontend:
    build: ../../services/frontend
    ports: ["3000:3000"]

  telegram-bot:
    build: ../../services/telegram-bot
    depends_on: [backend]
```

**Start Full Stack**:
```bash
docker-compose -f infrastructure/docker/docker-compose.yml up -d
```

**View Logs**:
```bash
docker-compose -f infrastructure/docker/docker-compose.yml logs -f backend
```

**Stop All**:
```bash
docker-compose -f infrastructure/docker/docker-compose.yml down
```

### TimescaleDB Initialization

**Location**: `infrastructure/timescaledb/init.sql`

Creates schemas, tables, and hypertables on first run:

```sql
-- Schemas
CREATE SCHEMA IF NOT EXISTS market_data;
CREATE SCHEMA IF NOT EXISTS postgres;

-- Hypertables
CREATE TABLE market_data.ohlcv_1m (
    time TIMESTAMPTZ NOT NULL,
    symbol TEXT NOT NULL,
    open DECIMAL(20, 4) NOT NULL,
    high DECIMAL(20, 4) NOT NULL,
    low DECIMAL(20, 4) NOT NULL,
    close DECIMAL(20, 4) NOT NULL,
    volume BIGINT NOT NULL,
    PRIMARY KEY (time, symbol)
);

SELECT create_hypertable(
    'market_data.ohlcv_1m',
    'time',
    chunk_time_interval => INTERVAL '1 day'
);

-- Compression policy (after 7 days)
SELECT add_compression_policy(
    'market_data.ohlcv_1m',
    INTERVAL '7 days'
);

-- Retention policy (2 years)
SELECT add_retention_policy(
    'market_data.ohlcv_1m',
    INTERVAL '2 years'
);
```

### Alembic Migrations

**Location**: `services/backend/alembic/versions/`

10 migration files track schema evolution:

```bash
# Run migrations
cd services/backend
alembic upgrade head

# Create new migration
alembic revision --autogenerate -m "Add new table"

# Rollback
alembic downgrade -1
```

**Migration Files**:
- `001_initial_schema.py` - Users, brokers, strategies
- `002_add_positions.py` - Positions table
- `003_add_orders.py` - Orders table
- `004_add_trades.py` - Trades table
- `005_add_notifications.py` - Notifications table
- `006_add_journal.py` - Trading journal
- `007_add_risk_limits.py` - Risk limits table
- `008_add_iv_surface.py` - Implied volatility surface
- `009_add_data_gaps.py` - Data gap tracking
- `010_add_reconciliation.py` - Reconciliation log

### Integration Tests

**Location**: `infrastructure/docker/docker-compose.test.yml`

Separate compose file for integration testing with test database:

```yaml
services:
  test-db:
    image: timescale/timescaledb:latest-pg14
    environment:
      POSTGRES_DB: chetak_test

  test-redis:
    image: redis:7-alpine

  test-backend:
    build: ../../services/backend
    environment:
      DATABASE_URL: postgresql://test-db/chetak_test
      REDIS_URL: redis://test-redis:6379
    command: pytest tests/ -v
```

**Run Integration Tests**:
```bash
docker-compose -f infrastructure/docker/docker-compose.test.yml up --abort-on-container-exit
```

## GitHub Actions

**Location**: `.github/workflows/ci.yml`

Comprehensive CI pipeline with parallel jobs:

### Trigger Events

```yaml
on:
  push:
    branches: [master]
  pull_request:
    branches: [master]
```

### Jobs

#### 1. Lint Job

```yaml
lint:
  runs-on: ubuntu-latest
  steps:
    - uses: actions/checkout@v4

    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.12'

    - name: Install ruff
      run: pip install ruff

    - name: Lint with ruff
      run: ruff check services/ packages/

    - name: Set up Node.js
      uses: actions/setup-node@v4
      with:
        node-version: '20'

    - name: Lint frontend
      run: |
        cd services/frontend
        npm ci
        npm run lint
```

#### 2. Test Backend Job

```yaml
test-backend:
  runs-on: ubuntu-latest
  services:
    postgres:
      image: timescale/timescaledb:latest-pg14
      env:
        POSTGRES_PASSWORD: postgres
      options: >-
        --health-cmd pg_isready
        --health-interval 10s
        --health-timeout 5s
        --health-retries 5

    redis:
      image: redis:7-alpine
      options: >-
        --health-cmd "redis-cli ping"
        --health-interval 10s
        --health-timeout 5s
        --health-retries 5

  steps:
    - uses: actions/checkout@v4

    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.12'

    - name: Install dependencies
      run: |
        cd services/backend
        pip install -r requirements.txt
        pip install -r requirements-dev.txt

    - name: Run migrations
      run: |
        cd services/backend
        alembic upgrade head
      env:
        DATABASE_URL: postgresql://postgres:postgres@localhost/postgres

    - name: Run tests
      run: |
        cd services/backend
        pytest tests/ -v --cov=src --cov-report=xml
      env:
        DATABASE_URL: postgresql://postgres:postgres@localhost/postgres
        REDIS_URL: redis://localhost:6379

    - name: Upload coverage
      uses: codecov/codecov-action@v3
      with:
        file: services/backend/coverage.xml
        flags: backend
```

#### 3. Test Strategy Engine Job

```yaml
test-strategy-engine:
  runs-on: ubuntu-latest
  steps:
    - uses: actions/checkout@v4

    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.12'

    - name: Install dependencies
      run: |
        cd services/strategy-engine
        pip install -r requirements.txt
        pip install -r requirements-dev.txt

    - name: Run tests
      run: |
        cd services/strategy-engine
        pytest tests/ -v
```

#### 4. Test Simulation Job

```yaml
test-simulation:
  runs-on: ubuntu-latest
  steps:
    - uses: actions/checkout@v4

    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.12'

    - name: Install dependencies
      run: |
        cd services/simulation
        pip install -r requirements.txt

    - name: Run tests
      run: |
        cd services/simulation
        pytest tests/ -v
```

#### 5. Test Frontend Job

```yaml
test-frontend:
  runs-on: ubuntu-latest
  steps:
    - uses: actions/checkout@v4

    - name: Set up Node.js
      uses: actions/setup-node@v4
      with:
        node-version: '20'

    - name: Install dependencies
      run: |
        cd services/frontend
        npm ci

    - name: Run tests
      run: |
        cd services/frontend
        npx vitest run --coverage

    - name: Upload coverage
      uses: codecov/codecov-action@v3
      with:
        file: services/frontend/coverage/coverage-final.json
        flags: frontend
```

#### 6. Build Docker Images Job

```yaml
build-docker:
  runs-on: ubuntu-latest
  needs: [lint, test-backend, test-strategy-engine, test-simulation, test-frontend]
  steps:
    - uses: actions/checkout@v4

    - name: Set up Docker Buildx
      uses: docker/setup-buildx-action@v3

    - name: Build backend image
      run: |
        docker build -t chetak-backend:${{ github.sha }} services/backend

    - name: Build strategy-engine image
      run: |
        docker build -t chetak-strategy-engine:${{ github.sha }} services/strategy-engine

    - name: Build feed-processor image
      run: |
        docker build -t chetak-feed-processor:${{ github.sha }} services/feed-processor

    - name: Build worker image
      run: |
        docker build -t chetak-worker:${{ github.sha }} services/worker

    - name: Build simulation image
      run: |
        docker build -t chetak-simulation:${{ github.sha }} services/simulation

    - name: Build frontend image
      run: |
        docker build -t chetak-frontend:${{ github.sha }} services/frontend

    - name: Build telegram-bot image
      run: |
        docker build -t chetak-telegram-bot:${{ github.sha }} services/telegram-bot
```

### Caching Strategy

**Python Dependencies**:
```yaml
- name: Cache pip packages
  uses: actions/cache@v3
  with:
    path: ~/.cache/pip
    key: ${{ runner.os }}-pip-${{ hashFiles('**/requirements*.txt') }}
```

**Node.js Dependencies**:
```yaml
- name: Cache npm packages
  uses: actions/cache@v3
  with:
    path: ~/.npm
    key: ${{ runner.os }}-npm-${{ hashFiles('**/package-lock.json') }}
```

## Manual Testing Commands

### Run All Tests Locally

```bash
# Backend
cd services/backend && pytest tests/ -v

# Strategy Engine
cd services/strategy-engine && pytest tests/ -v

# Simulation
cd services/simulation && pytest tests/ -v

# Frontend
cd services/frontend && npm test
```

### Build All Docker Images

```bash
# From project root
docker build -t chetak-backend services/backend
docker build -t chetak-strategy-engine services/strategy-engine
docker build -t chetak-feed-processor services/feed-processor
docker build -t chetak-worker services/worker
docker build -t chetak-simulation services/simulation
docker build -t chetak-frontend services/frontend
docker build -t chetak-telegram-bot services/telegram-bot
```

### Run Security Scan

```bash
# Install Trivy
# On Ubuntu: apt-get install trivy
# On macOS: brew install trivy

# Scan filesystem
trivy fs .

# Scan Docker image
trivy image chetak-backend:latest
```

## Deployment

### Local Development

```bash
# Start full stack
docker-compose -f infrastructure/docker/docker-compose.yml up -d

# View logs
docker-compose -f infrastructure/docker/docker-compose.yml logs -f

# Restart single service
docker-compose -f infrastructure/docker/docker-compose.yml restart backend

# Stop all
docker-compose -f infrastructure/docker/docker-compose.yml down
```

### Production Deployment (Docker Swarm)

```bash
# Initialize swarm
docker swarm init

# Deploy stack
docker stack deploy -c infrastructure/docker/docker-compose.yml chetak

# View services
docker service ls

# Scale service
docker service scale chetak_worker=5

# Update service
docker service update --image chetak-backend:latest chetak_backend

# Remove stack
docker stack rm chetak
```

### Production Deployment (Kubernetes)

**Note**: Kubernetes manifests not yet implemented. Planned for future release.

## Monitoring and Observability

### Health Checks

**Backend**:
```python
@router.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "version": "1.0.0",
        "timestamp": datetime.utcnow()
    }
```

**Frontend Nginx**:
```nginx
location /health {
    access_log off;
    return 200 "healthy\n";
    add_header Content-Type text/plain;
}
```

### Logging

All services log to stdout (Docker captures):

```bash
# View logs
docker-compose logs -f backend

# Filter logs
docker-compose logs backend | grep ERROR

# Last 100 lines
docker-compose logs --tail=100 backend
```

### Metrics (Future)

Planned Prometheus integration:
- Request latency
- Error rate
- Database query time
- Celery task duration

## Troubleshooting

### Test Failures

**Database Connection Issues**:
```bash
# Check if TimescaleDB is running
docker ps | grep timescaledb

# Check logs
docker-compose logs timescaledb

# Reset database
docker-compose down -v
docker-compose up -d timescaledb
```

**Redis Connection Issues**:
```bash
# Test Redis connectivity
docker exec -it redis redis-cli ping

# Check Redis logs
docker-compose logs redis
```

### Build Failures

**Python Dependency Issues**:
```bash
# Clear pip cache
pip cache purge

# Reinstall dependencies
pip install --no-cache-dir -r requirements.txt
```

**Node.js Dependency Issues**:
```bash
# Clear npm cache
npm cache clean --force

# Remove node_modules
rm -rf node_modules package-lock.json

# Reinstall
npm install
```

### Deployment Failures

**Docker Image Issues**:
```bash
# Check image exists
docker images | grep chetak

# Remove old images
docker image prune -a

# Rebuild
docker-compose build --no-cache backend
```

**Permission Issues** (non-root user):
```bash
# Check user in running container
docker exec -it backend whoami  # Should output: appuser

# Check file permissions
docker exec -it backend ls -la
```

## Best Practices

1. **Always Run Tests Before Commit**:
   ```bash
   pytest tests/ -v && git commit
   ```

2. **Use Multi-Stage Builds**: Keeps production images small

3. **Non-Root User**: All containers run as non-root for security

4. **Separate Dev/Prod Dependencies**: `requirements.txt` vs `requirements-dev.txt`

5. **Version Pin Dependencies**: Exact versions in production, `~=` in dev

6. **Health Checks**: All services expose `/health` endpoint

7. **Graceful Shutdown**: Handle SIGTERM for clean container stops

## Future Enhancements

- ❌ AWS ECS/EKS deployment (currently Docker Compose only)
- ❌ Kubernetes manifests
- ❌ Prometheus + Grafana monitoring
- ❌ Blue/green deployments
- ❌ Canary releases
- ❌ Auto-scaling based on load

## Conclusion

The CI/CD pipeline ensures:

- ✅ **Quality**: 500+ tests across all services
- ✅ **Security**: Non-root containers, vulnerability scanning
- ✅ **Reproducibility**: Docker images with exact versions
- ✅ **Independence**: Each service can be deployed separately
- ✅ **Efficiency**: Parallel CI jobs, caching, multi-stage builds

All changes to `master` branch are automatically tested, built, and ready for deployment.
