# ADR-007: Shared deps-base Docker Image

## Status

Accepted

## Date

2026-02-17

## Context

The Chetak platform has 8 Python services (forge, brain, scout, rider, guru, scribe, sentinel, arena), each with its own Dockerfile. All services depend on 11 shared packages:

- `chetak-models`
- `chetak-config-common`
- `chetak-infra-common`
- `chetak-strategies`
- `chetak-features`
- `chetak-risk-common`
- `chetak-broker-common`
- `chetak-events`
- `chetak-projections`
- `chetak-stubs`
- `chetak-analytics-common`

Without optimization, each service Dockerfile:

1. Copies all 11 shared package directories
2. Runs `pip install` for each shared package
3. Resolves transitive dependencies (numpy, pandas, scikit-learn, etc.)
4. Compiles C extensions (numpy, grpcio, etc.)

This results in:

- **~6 minutes per service build** (48 minutes total for all 8 services)
- **Redundant work**: The same packages are compiled and installed 8 times
- **Cache invalidation**: Any change to a shared package invalidates the Docker layer cache for all 8 services
- **Large images**: Each service carries the full dependency tree independently

## Decision

Create a shared **`chetak/deps-base:dev`** Docker image that pre-installs all 11 shared packages into a `/install` prefix. Service Dockerfiles inherit from this base image and only install their service-specific requirements.

### Build Architecture

```
Dockerfile.deps-base
  ├── python:3.12-slim base
  ├── pip install --prefix=/install for all 11 shared packages
  └── All transitive dependencies resolved once

Service Dockerfiles (e.g., services/backend/Dockerfile)
  ├── FROM chetak/deps-base:dev
  ├── COPY --from=deps-base /install /usr/local
  ├── pip install -r requirements/base.txt  (service-specific only)
  └── COPY src/ ...
```

### Build Script

`scripts/build.sh` orchestrates the build:

```bash
./scripts/build.sh                  # Build deps-base + all services
./scripts/build.sh --deps-only      # Only rebuild shared deps-base image
./scripts/build.sh --no-deps        # Only rebuild service images (deps-base unchanged)
```

deps-base is built first, then all 8 service images are built in parallel.

## Consequences

### Positive

- **Build time reduction**: From ~48 minutes (8 x 6 min) to ~8 minutes (6 min deps-base + 2 min parallel services)
- **Consistent dependencies**: All services use the exact same versions of shared packages; no version drift
- **Smaller incremental builds**: Changing service-specific code only rebuilds that service (~30 seconds), not shared deps
- **Parallel service builds**: Once deps-base is built, all service images build independently and in parallel
- **BuildKit cache mounts**: `--mount=type=cache,target=/root/.cache/pip` further accelerates rebuilds

### Negative

- **Two-phase build**: Developers must rebuild deps-base when shared packages change, then rebuild service images. Forgetting the first step leads to stale dependencies
- **Image layer coupling**: All services inherit the same base, so a broken deps-base breaks all service builds
- **Larger base image**: deps-base includes all 11 packages even though individual services may only need a subset (e.g., arena does not need chetak-stubs)
- **Docker Hub dependency**: If deps-base is not built locally, service builds fail (no remote registry configured yet)

### Neutral

- Image naming convention: `chetak/{codename}:dev` (e.g., `chetak/forge:dev`, `chetak/brain:dev`)
- deps-base image is tagged `chetak/deps-base:dev` and is not pushed to any registry (local-only for now)
- guru (worker-ml) image is 2.2 GB due to CPU-only PyTorch, even with deps-base optimization

## Alternatives Considered

### Alternative 1: Docker Multi-Stage with Shared BuildKit Cache

Use Docker BuildKit cache mounts to share pip cache across service builds, without a dedicated base image.

**Why rejected**: While BuildKit cache mounts reduce download time, they do not eliminate the cost of dependency resolution and compilation. Each service still independently resolves the full dependency tree of 11 shared packages. With packages like `grpcio`, `numpy`, and `pandas`, compilation alone takes 2-3 minutes per service.

### Alternative 2: Monorepo Single Image

Build a single Docker image containing all services, with the specific service selected at runtime via entrypoint arguments.

**Why rejected**: Results in an unnecessarily large image (every service carries every other service's dependencies). Violates container best practices (one process per container). Makes scaling individual services impossible without scaling the entire image. Security surface area is maximized.

### Alternative 3: pip Cache Mount Only

Use `--mount=type=cache,target=/root/.cache/pip` in each service Dockerfile without a shared base image.

**Why rejected**: Cache mounts avoid re-downloading wheels but still require pip to resolve the dependency graph and install packages for every service build. For 11 shared packages with complex transitive dependencies, resolution alone takes 1-2 minutes. The deps-base approach eliminates this entirely for shared packages.

## Implementation Notes

- `Dockerfile.deps-base` is at the repository root
- All service Dockerfiles reference `FROM chetak/deps-base:dev AS deps-base` in a multi-stage build
- **Critical gotcha**: Shared packages must NOT be listed in service `requirements.txt` files. They are pre-installed in the deps-base `/install` prefix. Listing them in `requirements.txt` causes `pip install --prefix=/install` to attempt PyPI resolution, which fails because these packages are not published to PyPI. Use `requirements-dev.txt` with `-e ../../packages/<name>` for local development only.
- `scripts/build.sh` detects changes to `packages/` directory and prompts for deps-base rebuild
- All Dockerfiles use multi-stage builds, non-root users, and Python 3.12-slim base
- BuildKit is required: `DOCKER_BUILDKIT=1` or Docker Desktop with BuildKit enabled

## Related

- ADR-001: QCLAW architecture (service isolation principle)
- ADR-008: Cavalry service naming (image naming convention)
- `Dockerfile.deps-base`: Shared base image definition
- `scripts/build.sh`: Build orchestration script
- `infrastructure/docker/docker-compose.yml`: Service image references
