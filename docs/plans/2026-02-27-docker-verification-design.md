# Docker Full-Stack Verification — Design

## Goal

Catch Docker build/boot bugs before they hit production. Static audit found 2 HIGH issues (service startup races), 1 HIGH dependency version split, and several MEDIUM/LOW consistency problems.

## Context

After the platform hardening PR (#24, 12 fixes, 37 new tests), Docker images are stale. A static audit of all Dockerfiles, docker-compose.yml, requirements.txt, build.sh, and bootstrap.sh surfaced issues that would cause intermittent failures on cold stack boots.

## Audit Findings

| Priority | ID | Issue | Impact |
|----------|-----|-------|--------|
| **HIGH** | DC-1 | `rider` missing `forge-init` dependency in docker-compose.yml | Celery tasks hit non-existent DB tables on first boot |
| **HIGH** | DC-2 | `guru` missing `forge-init` dependency in docker-compose.yml | ML training tasks fail on missing tables |
| **HIGH** | R-1 | `prometheus-client` version split: forge `0.24.1` vs all others `0.21.0` | Potential metric exposition incompatibility; confusing debugging |
| MEDIUM | R-2 | `orjson` version split: forge/worker `3.11.7` vs brain/scout/arena `3.10.0` | No wire issue, but inconsistent behavior |
| MEDIUM | R-5 | `lz4` version split: scout `4.3.0` vs worker `4.3.3` | No wire issue |
| LOW | CL-2 | Double "10" label in `daily_orchestrator.py` comments | Cosmetic |
| LOW | CL-5 | `_cancel_listener_task` not declared in `gateway.py.__init__` | Fragile attribute access |

## Fix Plan

**Phase A — Config fixes (no Docker needed):**
1. Add `forge-init: condition: service_completed_successfully` to rider and guru in docker-compose.yml
2. Align `prometheus-client` to `0.21.0` across all services
3. Align `orjson` to `3.11.7` across all services
4. Align `lz4` to `4.3.3` across all services
5. Fix comment numbering in daily_orchestrator.py
6. Declare `_cancel_listener_task` in gateway.py.__init__

**Phase B — Build, boot, verify (requires Docker):**
7. Rebuild images with `scripts/build.sh`
8. Boot stack, verify 15 containers healthy
9. Run bootstrap + smoke test
10. Check logs for startup errors

**Phase C — Document:**
11. Update CLAUDE.md if test counts changed
12. Commit and PR

## Non-Goals

- No new automated verification scripts
- No e2e flow testing (tick->signal->order->fill)
- No health check additions for rider/guru/messenger
- No broker SDK testing
