> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Configuration Guide

## Overview

Pydantic-based configuration system supporting environment variables with strict type validation and production guards.

## Configuration Architecture

All services use Pydantic Settings for type-safe configuration. NO YAML or JSON files are used - everything is environment variables.

## Configuration Sources

Priority order:
1. **Environment Variables** (only source)
2. **`.env` file** (for local development)
3. **Docker Compose Defaults** (for containerized local development)
4. **Pydantic Defaults** (fallback values)

## Configuration Classes

### Backend (`services/backend/src/core/config.py`)
```python
class BackendConfig(BaseSettings):
    # Environment variable prefix: BACKEND_*
    JWT_SECRET: str
    TRADING_PIN: str
    DATABASE_URL: str
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 5  # OMS Redis DB

    @model_validator(mode="after")
    def validate_production(self):
        # Prevent default secrets in production
        if JWT_SECRET == "change-me":
            raise ValueError("JWT_SECRET must be changed in production")
        if TRADING_PIN == "1234":
            raise ValueError("TRADING_PIN must be changed in production")
        return self
```

### Feed Processor (`services/feed-processor/src/config.py`)
```python
class FeedConfig(BaseSettings):
    # Environment variable prefix: FEED_*
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 1  # Feed Redis DB
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
```

### Strategy Engine (`services/strategy-engine/src/config.py`)
```python
class EngineConfig(BaseSettings):
    # Environment variable prefix: ENGINE_*
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 2  # Sessions/Engine Redis DB
```

### Worker (`services/worker/src/config.py`)
```python
class WorkerConfig(BaseSettings):
    # Environment variable prefix: WORKER_*
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"
    DATABASE_URL: str
```

### Simulation (`services/simulation/src/config.py`)
```python
class SimConfig(BaseSettings):
    # Environment variable prefix: SIM_*
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 3  # Cache/Sim Redis DB
```

## Environment Variables

### Global Variables (CHETAK_* prefix)
```bash
# Common across all services
CHETAK_ENV=development  # development, staging, production
CHETAK_LOG_LEVEL=INFO
```

### Backend Variables (BACKEND_* prefix)
```bash
# Authentication
BACKEND_JWT_SECRET=your-secret-here  # MUST change in production
BACKEND_TRADING_PIN=your-pin-here    # MUST change in production
BACKEND_ADMIN_USERNAME=admin

# Database
BACKEND_DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/chetak

# Redis
BACKEND_REDIS_HOST=localhost
BACKEND_REDIS_PORT=6379
BACKEND_REDIS_DB=5  # OMS Redis DB

# API
BACKEND_API_HOST=0.0.0.0
BACKEND_API_PORT=8000
```

### Feed Processor Variables (FEED_* prefix)
```bash
FEED_REDIS_HOST=localhost
FEED_REDIS_PORT=6379
FEED_REDIS_DB=1  # Feed Redis DB
FEED_KAFKA_BOOTSTRAP_SERVERS=localhost:9092
```

### Strategy Engine Variables (ENGINE_* prefix)
```bash
ENGINE_REDIS_HOST=localhost
ENGINE_REDIS_PORT=6379
ENGINE_REDIS_DB=2  # Sessions/Engine Redis DB
```

### Worker Variables (WORKER_* prefix)
```bash
WORKER_CELERY_BROKER_URL=redis://localhost:6379/0
WORKER_CELERY_RESULT_BACKEND=redis://localhost:6379/0
WORKER_DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/chetak
```

### Simulation Variables (SIM_* prefix)
```bash
SIM_REDIS_HOST=localhost
SIM_REDIS_PORT=6379
SIM_REDIS_DB=3  # Cache/Sim Redis DB
```

## Redis DB Allocation

Strict allocation per service:
- **DB 0**: Celery/Worker (broker and result backend)
- **DB 1**: Feed/Ticks (market data)
- **DB 2**: Sessions/Engine (strategy engine state)
- **DB 3**: Cache/Sim (simulation and caching)
- **DB 4**: ML (machine learning features)
- **DB 5**: OMS (order management system) + **CQRS projections** (QCLAW v2.0)

## QCLAW v2.0 Configuration

### Event Sourcing Variables
```bash
# Kafka Event Sourcing (used by backend and workers)
KAFKA_BOOTSTRAP_SERVERS=localhost:9092
EVENTS_TOPIC_ORDERS=chetak.events.orders       # OrderPlacedEvent, OrderFilledEvent
EVENTS_TOPIC_POSITIONS=chetak.events.positions  # PositionOpenedEvent, PositionClosedEvent
EVENTS_TOPIC_TRADES=chetak.events.trades        # TradeExecutedEvent
EVENT_SERIALIZER=orjson                        # High-performance serialization
```

### SEBI Compliance Variables
```bash
# Algo Registry (worker-compliance)
SEBI_ALGO_REGISTRY_ENABLED=true
SEBI_OTR_THRESHOLD=50                         # Max Order-to-Trade ratio
SEBI_OTR_WINDOW_SECONDS=300                   # 5-minute rolling window
SEBI_REPORTING_INTERVAL=3600                  # Hourly compliance reports
```

### Worker Variables (QCLAW additions)
```bash
# Projection Worker
PROJECTION_CONSUMER_GROUP=chetak-projections
PROJECTION_REDIS_DB=5                         # CQRS read model
PROJECTION_BATCH_SIZE=100

# Compliance Worker
COMPLIANCE_CONSUMER_GROUP=chetak-compliance
COMPLIANCE_ALERT_CHANNEL=telegram             # telegram, email, slack
```

## Production Guards

All services implement `@model_validator` to prevent insecure defaults:

```python
@model_validator(mode="after")
def validate_production(self):
    if self.JWT_SECRET == "change-me":
        raise ValueError("JWT_SECRET must be changed in production")
    if self.TRADING_PIN == "1234":
        raise ValueError("TRADING_PIN must be changed in production")
    return self
```

## Local Development

### Using `.env` file
```bash
# Create .env in project root
cp .env.example .env

# Edit with your values
BACKEND_JWT_SECRET=dev-secret-12345
BACKEND_TRADING_PIN=1234
BACKEND_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/chetak
```

### Using Docker Compose
```yaml
# infrastructure/docker/docker-compose.yml
services:
  backend:
    environment:
      - BACKEND_JWT_SECRET=${BACKEND_JWT_SECRET:-change-me}
      - BACKEND_TRADING_PIN=${BACKEND_TRADING_PIN:-1234}
      - BACKEND_DATABASE_URL=postgresql+asyncpg://postgres:postgres@postgres:5432/chetak
      - BACKEND_REDIS_HOST=redis
      - BACKEND_REDIS_DB=5
```

## Environment Detection

Services automatically detect environment:
- **Local**: Development machine
- **Docker**: Docker container
- **AWS**: AWS ECS/EKS

## Configuration Sections

### Authentication
- JWT secret (HS256)
- Trading PIN (bcrypt hashed)
- Admin username
- Token expiry settings

### Database
- Connection URL (asyncpg format)
- Pool size
- Max overflow
- SSL mode (production)

### Redis
- Host and port
- DB number (service-specific)
- Cache TTL

### Trading
- Default quantity
- Max position size
- Daily loss limits
- Position limits

### AWS
- Region
- Access keys
- S3 bucket
- ECS cluster/service names

### Telegram
- Bot token
- Chat ID
- Notification settings

## Best Practices

1. **Never commit secrets**: Use `.env` (gitignored) or AWS Secrets Manager
2. **Use environment variables**: No config files for sensitive data
3. **Environment-specific**: Different .env files for dev/staging/prod
4. **Validate config**: Pydantic validates on startup
5. **Production guards**: @model_validator prevents insecure defaults
6. **Type safety**: All config values are typed
7. **Redis DB allocation**: Strictly follow DB 0-5 allocation

## Examples

### Local Development
```bash
# .env file
BACKEND_JWT_SECRET=dev-secret-12345
BACKEND_TRADING_PIN=1234
BACKEND_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/chetak
BACKEND_REDIS_HOST=localhost
BACKEND_REDIS_DB=5
```

### Docker Compose
```bash
# Docker uses defaults or .env
docker-compose -f infrastructure/docker/docker-compose.yml up -d
```

### Production (AWS ECS)
```bash
# Use AWS Secrets Manager or Parameter Store
# Set environment variables in ECS task definition
BACKEND_JWT_SECRET=<from-secrets-manager>
BACKEND_TRADING_PIN=<from-secrets-manager>
BACKEND_DATABASE_URL=<rds-endpoint>
BACKEND_REDIS_HOST=<elasticache-endpoint>
```

## Validation

On startup, each service:
1. Loads environment variables
2. Validates types via Pydantic
3. Runs @model_validator checks
4. Fails fast if invalid configuration
5. Logs configuration (secrets redacted)

## Migration from YAML/JSON

This system previously used YAML/JSON config files. All configuration has been migrated to environment variables with Pydantic Settings. No config files exist.

---

**Note**: No `config.yaml` or `config.json` files exist in this project. Everything is environment variables + Pydantic Settings.
