---
name: platform-audit
description: Run a comprehensive 8-phase audit across code, docs, architecture, agent config, and implementation depth — then harden all findings
user-invocable: true
---

# Platform Audit & Hardening

Systematic audit of the Chetak Trading Platform across 8 phases. Run periodically (weekly recommended) or after major changes.

## Phase 1: Documentation vs Code Sync

Check that architecture docs match actual code structure.

### Steps

1. **Scan architecture docs for claims**:
```
Grep for these patterns in docs/design/:
- "EventPublisher" — verify the import/class actually exists in the referenced service
- "source of truth is Kafka" — verify the OMS write path actually goes through Kafka
- "no direct DB writes" — check if services write to DB directly
- Module layout claims — compare with actual `ls` output
- Method counts on ABCs — compare with actual class definitions
```

2. **Cross-check IMPLEMENTATION_STATUS.md**:
```
For each row marked "DONE":
- Verify the file/class exists
- Verify it has tests
- Verify it's actually wired into the service startup
```

3. **Check Kafka topic names**:
```
Compare topic names in:
- Code (grep for Kafka topic strings in services/)
- Docs (docs/design/ references)
- Docker config (infrastructure/docker/docker-compose.yml herald-init section)
Report any mismatches.
```

4. **Check README.md**:
```
- Verify all referenced files/commands exist
- Verify pod numbering matches CLAUDE.md
- Check for stale .env.example references
```

## Phase 2: Architecture Review (Quant/HFT Focus)

Critical checks for a live trading system.

### CRITICAL (Money-Loss Prevention)

1. **Order field round-trip**: Compare fields published by `OrderPublisher` (strategy-engine) with fields deserialized by `RedisOrderSubscriber` (backend). All fields must survive the round-trip, especially `algo_id` (SEBI), `stop_loss`, `target`, `trailing_stop_pct`.

2. **Fill delivery guarantees**: Check fill queue in `order_publisher.py`:
   - Queue size (should be >= 10,000)
   - Uses `put()` with timeout (not `put_nowait()`)
   - Backpressure counter exists
   - ERROR-level logging on fill loss

3. **Redis connection failure handling**: Verify `publish_order()` handles `self._redis is None` gracefully (returns failure, doesn't raise unhandled exception).

4. **Decimal arithmetic**: Verify all money fields (`avg_entry_price`, `unrealized_pnl`, `realized_pnl`, `fill_price`) use `Decimal`, not `float`.

5. **Kill switch squareoff**: Verify `halt_engine()` triggers position squareoff (not just sets a flag).

### HIGH (Architecture Gaps)

6. **Position recovery**: Verify engine recovers positions from Redis snapshots on restart.
7. **Order ack processing**: Verify engine subscribes to `orders:ack` (not just `orders:fill`).
8. **Tick validation**: Verify feed processor validates ticks (price > 0, volume >= 0, timestamp sanity, bid <= ask, price deviation).
9. **Duplicate detection**: Verify `_recent_keys` uses TTL-based expiry (not unbounded set).
10. **OMS heartbeat**: Verify engine monitors OMS availability.
11. **Zero-subscriber optimization**: Verify `broadcast_tick()` short-circuits when no subscribers.
12. **Rate limiting**: Verify order rate limiter exists (per-strategy + aggregate).

## Phase 3: Agent/Skills/Hooks Configuration

### Steps

1. **Validate agent key file paths**:
```
For each .claude/agents/*.md:
- Extract all file paths from "Key Files" section
- Glob each path — flag any that don't resolve
```

2. **Validate skill references**:
```
For each .claude/skills/*/SKILL.md:
- Check class names match actual exports
- Check command examples are valid
```

3. **Check hook health**:
```
For each hook in .claude/settings.json:
- Verify the command runs without error on current OS
- Check grep patterns match current project structure
```

4. **Check deny rules cover dangerous operations**:
```
Required deny rules:
- rm -rf
- docker system prune
- docker compose down -v
- git clean -f
- git push --force
- git reset --hard
```

5. **Clean settings.local.json**: Remove session artifacts (shell loop fragments, /tmp paths, hook testing commands).

## Phase 4: QCLAW Layering

Verify zero infrastructure imports in Logic layer.

```
Grep for these imports in:
- services/backend/src/oms/ (exclude adapters/ and repositories/)
- packages/chetak-strategies/

Prohibited imports:
asyncpg, redis, aioredis, aiokafka, confluent_kafka, grpc, grpcio,
httpx, requests, aiohttp, fyers_apiv3, kiteconnect
```

## Phase 5: Implementation Depth Verification

**WHY THIS PHASE EXISTS**: Three previous audits missed hollow implementations — methods with proper structure, docstrings, and call sites whose bodies were just `logger.info()`. This phase catches "looks complete but does nothing" code.

### Steps

1. **Lifecycle method substance audit**:
```
Read each method body in these lifecycle-critical files:
- services/strategy-engine/src/lifecycle/daily_orchestrator.py
- services/strategy-engine/src/lifecycle/health_monitor.py
- services/strategy-engine/src/engine.py (startup/shutdown/recovery)
- services/backend/src/oms/gateway.py (lifecycle hooks)

For each method with a multi-line docstring:
- Extract action verbs from docstring (load, warm, subscribe, flush, publish, trigger, update, refresh, connect)
- Count substantive statements in body (exclude: logger.*, pass, return None, comments, trivial assignments)
- If claimed actions > 2x actual substantive statements → flag as HOLLOW
```

2. **Boot vs Runtime parity**:
```
Compare main.py:_run() boot sequence with daily_orchestrator phase handlers:
- Boot does DB strategy load → Does any phase handler reload strategies? (should: pre_market)
- Boot does risk policy load → Does any phase handler refresh policies? (should: pre_market)
- Boot does indicator warmup → Does any phase handler re-warm? (should: pre_market)
- Boot subscribes tick consumer → Does pre_open re-subscribe for symbol changes?
If boot does X but no runtime path re-does X → flag as MISSING_RUNTIME_EQUIVALENT
```

3. **Kafka publish verification**:
```
For any method claiming "publish to Kafka" in its docstring:
- Verify it actually calls KafkaProducerManager.publish() or fire_and_forget()
- logger.info({"event": ...}) is NOT a Kafka publish — it's a log
```

4. **NotImplementedError stub scan**:
```
Grep for 'raise NotImplementedError' across all services.
For each hit, verify it's either:
(a) An ABC method intended to be overridden, OR
(b) A documented known gap in MEMORY.md/IMPLEMENTATION_STATUS.md
Flag any undocumented NotImplementedError in non-ABC classes.
```

### Severity Classification

- **CRITICAL**: Hollow method in money/order path
- **HIGH**: Hollow method in daily lifecycle (strategy reload, risk refresh, EOD, recovery)
- **MEDIUM**: Hollow method in observability (Kafka audit events, report generation)
- **LOW**: Hollow method in non-critical paths (overnight maintenance)

## Phase 6: Test Coverage Verification

```bash
# Run all test suites and capture counts
cd services/backend && pytest tests/ -v --tb=short 2>&1 | tail -5
cd services/strategy-engine && pytest tests/ -v --tb=short 2>&1 | tail -5
cd services/feed-processor && pytest tests/ -v --tb=short 2>&1 | tail -5
cd services/simulation && pytest tests/ -v --tb=short 2>&1 | tail -5
cd packages/chetak-risk-common && pytest tests/ -v --tb=short 2>&1 | tail -5
cd services/frontend && npm test -- --run 2>&1 | tail -5
```

Compare counts against MEMORY.md baselines. Flag any regressions.

## Phase 7: Context & Memory Sync

1. **CLAUDE.md**: Verify all file patterns, pod references, and gotchas are current
2. **MEMORY.md**: Verify architecture notes match actual code
3. **Progress docs**: Create `docs/progress/YYYY-MM-DD-NN.md` for this audit session

## Phase 8: Report & Remediate

### Output Format

```markdown
# Platform Audit Report — YYYY-MM-DD

## Summary
- Docs vs Code: X anomalies (Y CRITICAL, Z HIGH)
- Architecture: X findings (Y CRITICAL, Z HIGH)
- Agent/Config: X stale, Y missing
- QCLAW violations: X
- Implementation depth: X hollow methods (Y CRITICAL, Z HIGH)
- Test regressions: X

## CRITICAL Findings (fix immediately)
1. [file:line] Description — Fix: ...

## HIGH Findings (fix this session)
1. [file:line] Description — Fix: ...

## MEDIUM Findings (fix next session)
1. [file:line] Description — Fix: ...

## Actions Taken
- [x] Fixed ...
- [ ] Deferred ...
```

After fixing, run all tests again to verify zero regressions.
