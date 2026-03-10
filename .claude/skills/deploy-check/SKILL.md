---
name: deploy-check
description: Verify Docker stack health after rebuild — runs docker-verify.sh which checks containers (14 default, 17 monitoring-full, 15 telegram), Kafka topics, bootstrap, API smoke tests, and container logs
user-invocable: true
---

# Deploy Check

Run the automated Docker full-stack verification script.

## Quick Start

```bash
# Full verification (build + boot + verify + report)
bash scripts/docker-verify.sh

# Skip rebuild (faster — assume images exist)
bash scripts/docker-verify.sh --skip-build

# Skip rebuild + skip bootstrap (already seeded)
bash scripts/docker-verify.sh --skip-build --skip-bootstrap

# With monitoring stack
bash scripts/docker-verify.sh --profile monitoring-full

# Clean up after verification
bash scripts/docker-verify.sh --teardown

# Custom password + timeout
bash scripts/docker-verify.sh --password mypass --timeout 300
```

## What It Checks

| Stage | Check | Pass Criteria |
|-------|-------|---------------|
| 1 | Build images | `build.sh` exits 0 |
| 2 | Boot stack | `docker compose up -d` exits 0 |
| 3 | Health wait | All expected containers healthy/running within timeout |
| 4 | Kafka topics | All 11 topics exist in herald |
| 5 | Bootstrap | `bootstrap.sh --skip-market-data` exits 0 |
| 6 | Smoke test | All 31 API endpoints return HTTP 200 |
| 7 | Log check | No CRITICAL/OOM/relation-not-found in container logs |

## Expected Container Counts

- Default profile: 14 containers (10 healthy + 4 running-only) + 2 one-shot
- `--profile monitoring-full`: +3 (chronicle, tracker, tracer) = 17 + 2
- `--profile telegram`: +1 (messenger) = 15 + 2

## CI Integration

```bash
# Run full CI + Docker verification
bash scripts/ci-local.sh --docker
```

## Manual Checks (not automated)

These require human judgment and are not in the script:

- **gRPC health** (requires grpcurl): `grpcurl -plaintext localhost:50051 grpc.health.v1.Health/Check`
- **Broker SDK connections**: Require valid tokens in `.env`
- **E2E pipeline test**: tick -> signal -> order -> fill flow
