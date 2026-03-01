# Local Docker Live Trading Readiness — Design

**Date:** 2026-03-01
**Status:** Approved
**Goal:** Get Chetak running locally on Docker with paper mode, verify all subsystems end-to-end with real Fyers ticks, forward-test for a few days, then transition to live orders.

## Context

M3 hardening is complete (FundsCache, daily P&L publisher, DailyLossGuard, proactive token refresh, per-strategy halt API, killswitch:strategy listener). The platform is functionally ready for live trading. This plan bridges the gap between "code complete" and "operationally ready."

## Architecture: Three-Phase Approach

```
Phase 1: Stack Verification (market closed, ~1 hour)
  ├── Docker build + boot + health checks
  ├── Fyers credential setup + auto-login test
  ├── Strategy deployment from backtest results
  ├── Grafana dashboard provisioning
  └── Pre-live readiness script

Phase 2: Paper Forward-Test (market hours, 2-5 days)
  ├── ENGINE_PAPER_MODE=true + real Fyers ticks
  ├── Monitor: tick flow → strategy signals → paper fills → PnL
  ├── Daily review: performance, risk events, system health
  └── Telegram alerts for risk breaches, kill switch, daily summary

Phase 3: Live Transition (after forward-test proves stable)
  ├── Flip ENGINE_PAPER_MODE=false
  ├── First order: smallest position, one strategy, one symbol
  ├── Verify full round-trip: order → broker → fill → position
  └── Scale up: enable more strategies gradually
```

## Current State

| Subsystem | Status | Notes |
|-----------|--------|-------|
| Docker 15-container stack | Ready | `docker-verify.sh` does 7-stage validation |
| Paper mode fills | Ready | `ENGINE_PAPER_MODE=true`, 5 bps slippage |
| Fyers TOTP auto-login | Ready | Scout auto-generates tokens, IdentityService shares |
| OMS 11-step guard chain | Ready | Kill switch → DailyLossGuard → MarginSimulator |
| 8 seeded strategies | Ready | Bootstrap seeds to DB |
| PnL tracking | Ready | PerformanceStore + `engine:daily_pnl` Redis key |
| Frontend 18 pages | Ready | PnL, positions, trade journal, ML dashboard |
| Telegram bot | Ready | `/pnl`, `/positions`, `/kill`, `/status` |
| Prometheus + 24 alerts | Ready | Scraping 9 services |
| Grafana dashboards | NOT ready | No JSON provisioned |
| Pre-live verification | NOT ready | No automated readiness script |
| Strategy deployment | NOT ready | Manual only, no helper |

## Tasks

### Task 1: Grafana Trading Dashboard JSON
Provisioned JSON dashboard with panels for: tick throughput, strategy signals, order flow, daily P&L, position exposure, kill switch, OTR, system resources. Auto-loads on `docker compose up`.

### Task 2: Pre-Live Readiness Script
`scripts/pre-live-check.sh` — Checks all 15 containers healthy, Fyers token in Redis, strategies loaded, OMS heartbeat alive, daily loss limit configured, kill switch not active, tick flow status. Pass/fail checklist.

### Task 3: Strategy Deployment Helper
`scripts/deploy-strategy.sh` — CLI to deploy backtested strategies via forge API. Takes strategy type, symbols, risk budget. Safe defaults (max_position_size capped, is_active=false).

### Task 4: Docker Compose Live Profile
`--profile live-trading` that sets `ENGINE_PAPER_MODE=false`. Default stays paper. Prevents accidental live trading.

### Task 5: Forward-Test Runbook
`docs/plans/forward-test-runbook.md` — Daily operational checklist for pre-market, market hours, post-market verification.

## Out of Scope
- Real order placement (Phase 3, after forward-test)
- AWS/production deployment (local only)
- Redis Streams migration (C-08)
- Real SPAN margin data
- New strategy development
