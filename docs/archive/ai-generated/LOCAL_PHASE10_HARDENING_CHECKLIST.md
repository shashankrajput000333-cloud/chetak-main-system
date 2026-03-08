> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Local Phase 10 Hardening Checklist

Scope: local-first hardening only. CI/CD pipeline setup is intentionally deferred.

## 1) Secrets and Config Hardening

- [x] Compose defaults no longer use fixed plaintext dev secrets for core services.
- [x] Backend docker env keys aligned to `BACKEND_*` config prefix.
- [x] Feed docker env keys aligned to `FEED_*` config prefix.
- [x] Worker docker env keys aligned to `WORKER_*` config prefix.
- [x] `.env.example` aligned to backend settings (`BACKEND_*`) and safer local placeholders.
- [x] Backend startup now rejects default JWT secret and default trading PIN in production mode.

Files:
- `infrastructure/docker/docker-compose.yml`
- `.env.example`
- `services/backend/src/core/config.py`

## 2) Frontend Smoke

- [x] Local production build passes:
  - Command: `cd services/frontend && npm run build`
  - Result: PASS (vite build succeeded)

## 3) Docker Runtime Smoke (Local)

Preflight:
- [x] `docker --version`
- [x] `docker compose version`
- [x] `docker compose -f infrastructure/docker/docker-compose.yml config`

Runtime result (after engine start):
- [x] `docker compose -f infrastructure/docker/docker-compose.yml up -d timescaledb redis kafka kafka-init`
- [x] `docker compose -f infrastructure/docker/docker-compose.yml ps` (all infra services healthy)
- [x] `docker compose -f infrastructure/docker/docker-compose.yml down` (clean shutdown)

Fix applied during smoke:
- [x] `kafka-init` command formatting fixed in compose (multiline argument splitting caused exit 127; now exits 0 and creates topics).

## 4) Local Load and Failure Injection

Load probe script:
- `python scripts/local_load_probe.py --url http://localhost:8000/health --requests 300 --concurrency 25`

Failure injection script:
- `powershell -ExecutionPolicy Bypass -File scripts/local_failure_injection.ps1 -Service backend`

Expected usage:
- Run load probe before and after failure injection.
- Compare success rate and p95 latency.

## 5) Reproducible Local Verification Sequence

Run these steps in order from the repository root to verify the full local stack.

### Step 1 -- Frontend build

```powershell
cd services/frontend
npm run build          # expect: "vite build" exits 0
cd ../..
```

### Step 2 -- Docker Compose config validation

```powershell
docker compose -f infrastructure/docker/docker-compose.yml config --quiet
# expect: exits 0, no output (YAML is valid)
```

### Step 3 -- Infrastructure smoke (start / verify / stop)

```powershell
docker compose -f infrastructure/docker/docker-compose.yml up -d timescaledb redis kafka kafka-init
# wait ~15 s for healthchecks
docker compose -f infrastructure/docker/docker-compose.yml ps
# expect: timescaledb, redis, kafka = healthy; kafka-init = exited (0)
docker compose -f infrastructure/docker/docker-compose.yml down
```

### Step 4 -- (Optional) Load probe

Requires the backend to be running (either locally or in Docker).

```powershell
python scripts/local_load_probe.py --url http://localhost:8000/health --requests 300 --concurrency 25
# expect: success rate >= 99%, p95 latency < 200 ms
```

### Step 5 -- (Optional) Failure injection

Requires the full stack to be running in Docker.

```powershell
powershell -ExecutionPolicy Bypass -File scripts/local_failure_injection.ps1 -Service backend
# expect: service restarts and returns to healthy within ~10 s
```

## 6) Exit Criteria (Local Phase 10)

- [x] Frontend build remains green.
- [x] Docker runtime smoke passes after engine is started.
- [ ] Load probe success rate is 99%+ on `/health`.
- [ ] Failure injection demonstrates service recovery on restart.
