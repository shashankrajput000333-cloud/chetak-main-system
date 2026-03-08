> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Docker Build & Deployment Guide

## Overview

This project uses **Docker BuildKit** with cache mounts and proper service orchestration following production best practices.

**Key Features:**
- **Unified build** - Backend image is built ONCE and shared by 4 services
- **Fixed image tags** for development (`chetak/backend:dev`) - overwrites to save disk space
- **Versioned tags** for production (`chetak/backend:1.0.0`) - preserves release history
- **Proper startup order** - Services start in dependency order with health checks
- **Hot reload mode** - no rebuild needed for code changes

## Service Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│  LAYER 1: Infrastructure                                                │
│    postgres (TimescaleDB) ←── healthcheck: pg_isready                   │
│    redis                  ←── healthcheck: redis-cli ping               │
│                                                                         │
│  LAYER 2: Backend API (waits for Layer 1 healthy)                       │
│    backend ←── healthcheck: curl /health                                │
│                                                                         │
│  LAYER 3: Workers (waits for backend healthy)                           │
│    celery-worker ←── healthcheck: celery inspect ping                   │
│    celery-beat                                                          │
│                                                                         │
│  LAYER 4: Monitoring (waits for workers)                                │
│    flower, prometheus, loki, alertmanager                               │
│                                                                         │
│  LAYER 5: Frontend & Dashboards (waits for backend)                     │
│    frontend, grafana, promtail                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

**Image Sharing:** The `chetak/backend:dev` image is shared by:
- backend (API server)
- celery-worker (background tasks)
- celery-beat (scheduler)
- flower (monitoring)

## Build Time Comparison

| Scenario | Without Cache | With Cache |
|----------|--------------|------------|
| Backend (first build) | 5-10 min | 5-10 min |
| Backend (rebuild) | 5-10 min | 30s - 2 min |
| Frontend (first build) | 3-5 min | 3-5 min |
| Frontend (rebuild) | 3-5 min | 20s - 1 min |
| Hot reload mode | N/A | 0s (no rebuild!) |

## Image Naming Strategy

| Mode | Backend Image | Frontend Image | Disk Usage |
|------|--------------|----------------|------------|
| Development | `chetak/backend:dev` | `chetak/frontend:dev` | Low (overwrites) |
| Production | `chetak/backend:1.0.0` | `chetak/frontend:1.0.0` | Higher (versions kept) |

## Quick Start

### Build & Start (Recommended)

```powershell
# Build all images
.\build-docker.ps1

# Start all services (proper order automatic)
.\start-docker.ps1

# Or build and start in one command
.\start-docker.ps1 -Build
```

### Development (Default)

```powershell
# Build dev images (fixed 'dev' tag, overwrites old images)
.\build-docker.ps1

# Start all services
.\start-docker.ps1

# Start minimal for quick testing
.\start-docker.ps1 -Minimal
```

### Hot Reload Mode

```powershell
# Build hot reload images (only needed once)
.\build-docker.ps1 -HotReload

# Start with hot reload
docker-compose -f docker-compose.dev.yml up -d

# Edit code - changes apply instantly!
```

### Production

```powershell
# Build with version tag
.\build-docker.ps1 -Prod -Version "1.0.0"

# Set required environment variables
$env:POSTGRES_PASSWORD = "your-secure-password"
$env:SECRET_KEY = "your-secret-key"

# Start production (core services)
.\start-docker.ps1 -Prod

# Start production with monitoring
docker-compose -f docker-compose.prod.yml --profile monitoring up -d
```

### Control Commands

```powershell
# View service status
.\start-docker.ps1 -Status

# Stop all services
.\start-docker.ps1 -Stop

# Restart all services
.\start-docker.ps1 -Restart

# Follow logs
.\start-docker.ps1 -Logs
```

### Build Options

```powershell
# Build in parallel (faster)
.\build-docker.ps1 -Parallel

# Build specific service
.\build-docker.ps1 -Backend    # Backend (shared by 4 services)
.\build-docker.ps1 -Frontend   # Frontend only

# Force rebuild without cache
.\build-docker.ps1 -NoCache

# Clean dangling images after build
.\build-docker.ps1 -CleanImages

# Show all options
.\build-docker.ps1 -Help
```

### Direct Docker Compose

```powershell
# Enable BuildKit (required for cache mounts)
$env:DOCKER_BUILDKIT = "1"
$env:COMPOSE_DOCKER_CLI_BUILD = "1"

# Build with cache
docker-compose build

# Build specific service
docker-compose build backend

# Build and start
docker-compose up -d --build
```

## How Caching Works

### Backend (Python)

1. **APT cache mount**: System packages are cached in `/var/cache/apt`
2. **Pip cache mount**: Python packages are cached in `/root/.cache/pip`
3. **Multi-stage build**: Only runtime dependencies are in final image

```dockerfile
# Pip cache mount - reuses downloaded packages
RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    pip install -r requirements.txt
```

### Frontend (Node.js)

1. **NPM cache mount**: Node packages are cached in `/root/.npm`
2. **Vite cache mount**: Build cache in `/app/.vite`
3. **Multi-stage build**: Only built assets are in final image

```dockerfile
# NPM cache mount - reuses downloaded packages
RUN --mount=type=cache,target=/root/.npm,sharing=locked \
    npm ci --prefer-offline
```

## Cache Locations

| Cache Type | Location |
|------------|----------|
| BuildKit cache (Windows) | `%TEMP%\.buildx-cache\` |
| BuildKit cache (Linux) | `/tmp/.buildx-cache/` |
| Pip packages | Container: `/root/.cache/pip` |
| NPM packages | Container: `/root/.npm` |
| Vite build | Container: `/app/.vite` |

## When to Clear Cache

Clear the cache when:

1. **Build fails with mysterious errors**
   ```powershell
   .\build-docker.ps1 -CleanCache
   ```

2. **Dependencies won't update**
   ```powershell
   .\build-docker.ps1 -NoCache
   ```

3. **Disk space is low**
   ```powershell
   docker builder prune -a
   ```

## Best Practices

### For Developers

1. **Always use `.\build-docker.ps1`** instead of raw docker commands
2. **Use `-Backend` or `-Frontend`** when only one service changed
3. **Report build times** in PR descriptions for performance tracking

### For CI/CD

```yaml
# GitHub Actions example
- name: Build Docker images
  env:
    DOCKER_BUILDKIT: 1
    COMPOSE_DOCKER_CLI_BUILD: 1
  run: |
    docker-compose build --parallel
```

### For Agents

- **ALWAYS** use cached builds by default
- **ONLY** use `-NoCache` when explicitly needed
- **REPORT** build times in task completion notes

## Troubleshooting

### Build is slow despite cache

1. Check if `DOCKER_BUILDKIT=1` is set
2. Verify cache directory exists
3. Check Docker daemon logs

```powershell
# Verify BuildKit is enabled
docker info | Select-String "BuildKit"
```

### Cache not being used

1. Ensure Dockerfile has `# syntax=docker/dockerfile:1.4` header
2. Check cache mount paths match
3. Try cleaning and rebuilding

```powershell
.\build-docker.ps1 -CleanCache
.\build-docker.ps1
```

### Out of disk space

```powershell
# Remove all build cache
docker builder prune -a -f

# Remove unused images
docker image prune -a -f

# Remove all unused Docker resources
docker system prune -a -f
```

## Technical Details

### Dockerfile Syntax

Both Dockerfiles use the extended syntax:
```dockerfile
# syntax=docker/dockerfile:1.4
```

This enables:
- `--mount=type=cache` for persistent caches
- `--mount=type=bind` for temporary mounts
- Improved build performance

### Cache Sharing

Cache mounts use `sharing=locked` to prevent concurrent access issues:
```dockerfile
RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    pip install -r requirements.txt
```

### docker-compose.yml Cache Config

```yaml
build:
  context: ./backend
  dockerfile: Dockerfile
  cache_from:
    - type=local,src=/tmp/.buildx-cache/backend
  cache_to:
    - type=local,dest=/tmp/.buildx-cache/backend,mode=max
```

## References

- [Docker BuildKit](https://docs.docker.com/build/buildkit/)
- [Dockerfile syntax](https://docs.docker.com/engine/reference/builder/)
- [Docker Compose build options](https://docs.docker.com/compose/compose-file/build/)
