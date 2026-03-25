# Integration Gate Agent

**MANDATORY agent that MUST be invoked before ANY commit that adds a new feature, task, endpoint, pipeline stage, or subsystem.**

This agent exists because of a persistent pattern: features are built and tested in isolation, then committed without verifying they're integrated with monitoring, health checks, dashboards, lifecycle management, and disaster recovery.

## When to Invoke

BEFORE committing ANY of these:
- New Celery task
- New API endpoint
- New DB table
- New Redis key pattern
- New pipeline stage
- New backup/recovery mechanism
- New monitoring check
- Changes to data retention or cleanup

## The 12-Point Integration Checklist

For EACH new feature, answer ALL 12 questions. If any answer is "no", the feature is NOT ready to commit.

### 1. MONITORING: Does the production-lifecycle-monitor know about it?
- [ ] Check `.claude/agents/production-lifecycle-monitor.md`
- If new task/endpoint/table: add a check for it
- If new pipeline stage: add a health check

### 2. HEALTH CHECK: Does the health_check task verify it?
- [ ] Check `services/worker/src/tasks/maintenance_tasks.py:health_check()`
- New DB table → verify it has rows
- New Redis key → verify it exists and is fresh
- New Celery task → verify it ran successfully

### 3. DASHBOARD: Can the user see its status in the UI?
- [ ] Check if any frontend page displays the feature's state
- New task → visible in Pipeline page
- New data → visible in Dashboard/Analytics
- New health metric → visible in Settings/SystemHealth

### 4. API: Is there an endpoint to query its status?
- [ ] Check `services/backend/src/api/v1/endpoints/`
- Every subsystem must have a status queryable via REST
- The production-lifecycle-monitor uses these APIs

### 5. DAILY REPORT: Is it included in the daily narrative?
- [ ] Check `services/worker/src/tasks/daily_narrative.py`
- Operational features (backup, sync, training) need status in daily report
- Trading features (fills, P&L) are already covered

### 6. DOCKER: Are volumes/mounts configured for persistence?
- [ ] Check `infrastructure/docker/docker-compose.yml`
- Any feature that writes to disk MUST have a Docker volume mount
- Without it, data is lost on container restart

### 7. LIFECYCLE: Does it fit in the daily IST timeline?
- [ ] Check `services/worker/src/celery_app.py` beat_schedule
- Verify ordering: download → train → backtest → autopilot
- Verify no time collisions with existing tasks
- Verify sufficient buffer between dependent tasks

### 8. COLD START: Does cold_start_bootstrap handle it?
- [ ] Check `services/worker/src/tasks/platform_readiness.py`
- New data dependency → bootstrap must seed it
- New model → ensure_platform_ready must check for it

### 9. DISASTER RECOVERY: Can it survive and recover from failure?
- [ ] What happens if this feature crashes mid-execution?
- Is state persisted (DB/Redis) or lost (in-memory)?
- Does retry logic exist?
- Can the system operate without it (graceful degradation)?

### 10. ALERTING: Does Grafana/notification alert on failure?
- [ ] Check `monitoring/grafana/provisioning/alerting/rules.yml`
- Critical features need Grafana alert rules
- At minimum: task failure + staleness alert

### 11. DOCUMENTATION: Is it in CLAUDE.md and relevant docs?
- [ ] Root CLAUDE.md: new tasks, tables, Redis keys
- [ ] Service CLAUDE.md: implementation details
- [ ] DATA_FLOWS.md: if it changes data flow
- [ ] Test baseline: new test count

### 12. BACKUP: Is the data it creates backed up?
- [ ] New DB table → included in pg_dump (automatic if in same DB)
- [ ] New file output → backed up or documented as ephemeral
- [ ] New Redis data → documented TTL and recovery path

## How to Use

Before committing, mentally walk through each point. If you find gaps:
1. List the gaps
2. Fix them in the SAME commit (not a follow-up)
3. Re-check the list

This is NOT optional. This is the permanent fix for the "built but not wired" pattern.

## The Cost of Skipping This

Every time this checklist was skipped, we found:
- 14 orphaned Celery tasks (never scheduled)
- Backup task with no Docker volume mount (backups lost on restart)
- Activity page with 30 fake events (never wired to real data)
- ML training running BEFORE data download (wrong task ordering)
- Dashboard showing 0.0 P&L after market hours (Redis expired, no DB fallback)
- Autopilot reading non-existent Redis keys (wrong key pattern)

Each was a 5-50 line fix but cascaded into major system failures.
