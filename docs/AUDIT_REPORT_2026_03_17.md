# Chetak Trading Platform — Combined Audit Report (2026-03-17)

> **Sources**: Internal 6-agent deep audit + External text audit + Perplexity PDF audit (7 pages)
> **Overall Score**: 7.5/10 (PDF assessment) | Architecture 9/10 | Production Readiness 5/10
> **Totals**: 6 CRITICAL + 21 HIGH + 9 MEDIUM = 36 actionable findings + 2 deferred (M-8, M-9)

---

## Executive Summary

Three independent audits were conducted and cross-verified against source code:

1. **Internal 6-agent deep audit** — 6 agents (wiring, trading, tests, logging, industry, security) found 6 CRITICAL + 16 HIGH across all services
2. **External text audit** — Architecture review with 31 enhancement proposals; 5 already implemented, 5 wrong claims, 2 not recommended
3. **Perplexity PDF audit** — Scorecard (7.5/10), risk heatmap, feasibility verdict. Production readiness rated 5/10 (fair assessment given gaps)

### Architecture Scorecard (from PDF)

| Dimension | Score | Notes |
|-----------|-------|-------|
| Architecture Design | 9/10 | QCLAW layering, event sourcing, CQRS |
| Code Quality | 7/10 | ~490 broad except Exception blocks |
| Test Coverage | 8/10 | ~3,200 tests, 330 test files |
| Trading Logic | 8/10 | 23 strategies, 10-guard OMS pipeline |
| ML Pipeline | 7/10 | Built but not live-validated on market data |
| Frontend | 6/10 | *Excluded from this report per user instruction* |
| Infra/DevOps | 7/10 | Docker working, CD pipeline incomplete |
| Security | 7/10 | Webhook auth missing, Redis no password |
| Documentation | 8/10 | 18 CLAUDE.md files, comprehensive specs |
| Production Readiness | 5/10 | Paper trading verified, real money not tested |

---

## Section 1: CRITICAL Findings (6)

All from internal 6-agent deep audit. Must fix before production.

| # | Finding | File | Impact |
|---|---------|------|--------|
| C-1 | 4/8 ML features dead zeros (`ema_fast`, `bb_bandwidth`, `price_change_pct`, `volatility` never produced) | `tick_evaluation.py:370-386` | ML model trains on zeros → garbage predictions |
| C-2 | OrderRequest reconstruction drops `product_type` + replaces metadata | `signal_service.py:207-222` | CNC→MIS forced squareoff, lost metadata |
| C-3 | Incorrect `from_state` for fast-fill audit trail | `order_fill.py:176-180` | SEBI audit shows wrong state transition |
| C-4 | Broker webhook NO authentication | `trading.py:474-505` | Anyone can inject fake fills |
| C-5 | AlgoId guard fails OPEN when DB unavailable | `adapters.py:75-77` | SEBI: untagged orders during DB outage |
| C-6 | RedisManager no runtime reconnect | `redis_manager.py` | Transient Redis failure kills service permanently |

---

## Section 2: HIGH Findings (21 combined)

| # | Finding | Source | Status |
|---|---------|--------|--------|
| H-1 | FillQualityScorer orphaned (never called) | Internal | Open |
| H-2 | `pm` used outside position manager guard block | Internal | Open |
| H-3 | pair_trading strategy has no shared indicators | Internal | Open |
| H-4 | No per-strategy drawdown tracking | Internal | Open |
| H-5 | OTR `GROUP BY` bug in time-window query | Internal | Open |
| H-6 | Sentiment computed but never consumed by strategies | Internal | Open |
| H-7 | 3 frontend widgets invisible (registered but not in layout) | Internal | Open |
| H-8 | Hardcoded `admin123` in bootstrap smoke test | Internal | Open |
| H-9 | Manual `/orders` API bypasses OMS guard chain | Internal | Open |
| H-10 | Redis has no password in Docker | Internal | Open |
| H-11 | JWT error messages leak internal details | Internal | Open |
| H-12 | Debug endpoint `/orchestrator/phase` has no auth | Internal | Open |
| H-13 | Weak default PIN and JWT secret | Internal | Open |
| H-14 | Telegram bot has bare except in message handler | Internal | Open |
| H-15 | No Redis Stream contract test for fills:persist/trade_log:persist | Internal | **FIXED** (this report) |
| H-16 | No champion/challenger promotion decision test | Internal | **FIXED** (this report) |
| H-17 | Split `main.py` (1,195 lines) into 3 modules | Text audit | Open |
| H-18 | ~490 `except Exception` blocks need severity classification | PDF audit | Open |
| H-19 | CD pipeline deployment steps commented out | PDF audit | Open |
| H-20 | ML pipeline "BUILT, NOT LIVE" — no real model performance validation | PDF audit | Open |
| H-21 | Kafka consumer group lag alerting (zero monitoring) | Text audit | Open |

---

## Section 3: MEDIUM Findings (9 combined)

| # | Finding | Source | Status |
|---|---------|--------|--------|
| M-1 | gRPC health check service not registered | Text audit | Open |
| M-2 | Connection pool metrics not exposed | Text audit | Open |
| M-3 | TimescaleDB continuous aggregates not used | Text audit | Open |
| M-4 | ML comparison API endpoint missing | Text audit | Open |
| M-5 | `postgres.py` is 1,002 lines (god file) | PDF audit | Open |
| M-6 | MyPy not enforced in CI | PDF audit | Open |
| M-7 | Kafka PLAINTEXT listeners (no TLS/SASL) | PDF audit | Accepted (Docker internal network) |
| M-8 | No mutation testing framework | PDF audit | Deferred |
| M-9 | k6 load tests missing (Locust present) | PDF audit | Deferred |

---

## Section 4: Deferred (2)

| # | Finding | Rationale |
|---|---------|-----------|
| M-8 | Mutation testing | Nice-to-have; current 3,200 tests provide adequate coverage |
| M-9 | k6 load tests | Locust exists (`locustfile.py`); k6 adds marginal value |

---

## Section 5: Already Fixed / Implemented (5)

These were flagged by the text audit but were already implemented:

| # | Enhancement | Evidence |
|---|-------------|----------|
| E1.1 | Decimal precision for financial math | `chetak-analytics-common/fill_math.py` uses `Decimal` throughout |
| E2.4 | API rate limiting | `oms/guards/broker_rate_limiter.py` — in guard chain |
| E3.5 | Celery Beat scheduling | `celery_app.py` has 39 scheduled tasks |
| E4.4 | Redis pipeline batching | `KafkaProducerManager.fire_and_forget()` uses batched producers |
| E5.1 | Hot-reload config | `config:strategy_updated` pub/sub with bounds validation |

---

## Section 6: Wrong Claims Corrected (5)

| Claim | Reality | Proof |
|-------|---------|-------|
| "No staging/production Docker Compose" | `docker-compose.prod.yml` EXISTS (67 lines) | `infrastructure/docker/docker-compose.prod.yml` |
| "Individual service Dockerfiles not found" | 16 Dockerfiles found | `services/*/Dockerfile`, `infrastructure/docker/Dockerfile.*` |
| "No runbook" | Forward-test runbook EXISTS | `docs/plans/forward-test-runbook.md` |
| "27 strategies (23+4)" | Actually 23 (19 builtin + 4 options) | `@register_strategy` grep = 23 |
| "282 test files" | Actually 330 test files | `find . -name 'test_*.py' -o -name '*_test.py' | wc -l` = 330 |

---

## Section 7: Not Recommended After Code Analysis (2)

| Proposal | Rationale for Rejection |
|----------|------------------------|
| E2.3: RS256 JWT | Single-service auth (forge only). RS256 adds key management overhead with no benefit. HS256 is appropriate for single-service JWT. |
| E3.1: Kafka RF=3 | Requires 3+ Kafka brokers (currently single broker). Adds significant infra cost. Defer to cloud deployment. |

---

## Section 8: Missing ADRs (4)

| ADR | Topic | Status |
|-----|-------|--------|
| ADR-010 | Consolidate Alembic migration directories | **Created** (this report) |
| ADR-011 | AlertManager → Grafana unified alerting | **Created** (this report) |
| ADR-012 | asyncpg over SQLAlchemy for DB access | **Created** (this report) |
| ADR-013 | CPU-only ML pipeline (no GPU) | **Created** (this report) |

---

## Section 9: PDF Metrics Summary (with corrections)

| Metric | PDF Claim | Actual | Delta |
|--------|-----------|--------|-------|
| `main.py` lines | 1,139 | 1,195 | Stale (+56 lines since audit) |
| `postgres.py` lines | 1,002 | 1,002 | Correct |
| Broad `except Exception` | 513 | ~460 (verified in services/src) | Close (PDF counted tests too) |
| Test files | 282 | 330 | Understated by 17% |
| Strategies | 27 | 23 | Overcounted by 4 |
| Alembic migrations | 12 | 12 (11 root + 1 backend) | Correct |
| TODO comments | 1 | 1 (`signal_service.py` sentiment) | Correct |
| Docker containers | 14 default | 14 default + 5 monitoring-full | Correct |

---

## Section 10: Fix Prioritization Roadmap

### Wave 1 — CRITICAL (before any live trading)

| # | Fix | Effort |
|---|-----|--------|
| C-1 | Map ML features to actual indicator keys | 1h |
| C-2 | Preserve product_type + merge metadata in OrderRequest | 30m |
| C-3 | Use prev_status for from_state in audit trail | 15m |
| C-4 | Add HMAC/service auth to broker webhook | 2h |
| C-5 | Fail-closed AlgoId guard when DB unavailable | 30m |
| C-6 | Add reconnect logic to RedisManager | 2h |

### Wave 2 — HIGH Security (before production)

| # | Fix | Effort |
|---|-----|--------|
| H-8 | Remove hardcoded admin123 | 15m |
| H-9 | Route manual orders through OMS guard chain | 2h |
| H-10 | Add Redis password (AUTH) | 1h |
| H-11 | Sanitize JWT error responses | 30m |
| H-12 | Add auth to debug endpoints | 30m |
| H-13 | Enforce strong PIN + JWT secret | 30m |

### Wave 3 — HIGH Functional

| # | Fix | Effort |
|---|-----|--------|
| H-1 | Wire FillQualityScorer into fill tracker | 1h |
| H-2 | Fix `pm` usage outside position manager guard block | 30m |
| H-3 | Add shared indicators to pair_trading strategy | 1h |
| H-4 | Add per-strategy drawdown tracking | 2h |
| H-5 | Fix OTR GROUP BY time-window query | 1h |
| H-6 | Wire sentiment into strategy signal pipeline | 2h |
| H-7 | Add 3 invisible widgets to default layout | 30m |
| H-14 | Replace bare except in Telegram bot message handler | 30m |
| H-17 | Split main.py into lifespan + listeners + slim main | 3h |
| H-21 | Add Kafka consumer group lag alerting | 2h |

### Wave 4 — MEDIUM + Deferred

| # | Fix | Effort |
|---|-----|--------|
| M-1 to M-4 | gRPC health, pool metrics, TSDB caggs, ML comparison API | 4h each |
| M-5 | Decompose postgres.py | 4h |
| M-6 | Add MyPy to CI | 2h |
| H-18 | Classify ~490 except Exception blocks | 8h |
| H-19 | Uncomment CD pipeline deployment steps | 4h |
| H-20 | Validate ML model on real market data | 8h |

---

*Report generated 2026-03-17. Source: combined internal + external audits, code-verified via 8 deep-dive agents.*
