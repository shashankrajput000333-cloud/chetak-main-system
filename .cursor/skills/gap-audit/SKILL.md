---
name: gap-audit
description: Performs a systematic gap audit of the Chetak trading platform. Compares current codebase against the enhancement plan and architecture documents to identify what is implemented, what is stubbed, and what is missing. Use when asked to audit, review gaps, check implementation status, or assess completeness of the platform.
---

# Gap Audit Skill

Systematically audit the Chetak codebase to identify gaps between the architecture plan and actual implementation.

## When to Use

- User asks "what's missing", "audit the system", "check implementation status"
- Before starting a new enhancement phase
- After a major implementation session to verify completeness

## Audit Process

### Step 1: Load Reference Documents

Read these files to understand the target state:

1. `docs/design/ARCHITECTURE_HLD_LLD.md` -- full system architecture
2. Scan the plan file in `.cursor/plans/` for the gap inventory and phase definitions
3. `CONTRIBUTING.md` -- extension points and CLAW rules

### Step 2: Scan Each Pod

For each pod, check actual implementation against the documented design:

```
Pod 1: TimescaleDB        -> infrastructure/db/init.sql
Pod 2: Redis              -> docker-compose.yml (check DB allocation)
Pod 3: Kafka              -> infrastructure/kafka/ (check topic creation)
Pod 4: Feed Processor     -> services/feed-processor/src/
Pod 5: Backend/OMS        -> services/backend/src/
Pod 6: Strategy Engine    -> services/strategy-engine/src/
Pod 7: Worker             -> services/worker/src/
Pod 8: Simulation         -> services/simulation/src/
Pod 9: Monitoring         -> infrastructure/grafana/, infrastructure/prometheus/
Pod 10: Frontend          -> services/frontend/src/
```

### Step 3: For Each Module, Classify

Use this classification for every feature/function:

| Status | Meaning | Symbol |
|--------|---------|--------|
| **IMPLEMENTED** | Working code with tests | :white_check_mark: |
| **STUBBED** | Function/class exists but body is `pass`, `TODO`, or placeholder | :construction: |
| **PARTIALLY** | Core logic exists but edge cases, error handling, or integration missing | :warning: |
| **MISSING** | No code at all for a documented feature | :x: |

### Step 4: Check Against Gap Inventory

Cross-reference findings with the plan's gap inventory (GAP-DB-*, GAP-OMS-*, GAP-ENG-*, etc.). For each gap, determine if it has been resolved since the plan was written.

### Step 5: Generate Report

Output format:

```markdown
# Chetak Gap Audit Report -- {date}

## Summary
- Total features audited: N
- Implemented: N (N%)
- Stubbed: N (N%)
- Partially implemented: N (N%)
- Missing: N (N%)

## Pod-by-Pod Status

### Pod 5: Backend/OMS
| Feature | Status | Notes |
|---------|--------|-------|
| Order gateway | :white_check_mark: | Full lifecycle |
| Broker execution | :construction: | Base ABC + registry, no real adapters |
| Risk pipeline | :warning: | 4 checks, missing time-based |
| Fill tracker | :x: | File exists, body is stub |

### Pod 6: Strategy Engine
...

## Gaps Resolved Since Last Audit
- GAP-INFRA-01: Redis DB suffixes -- RESOLVED
- ...

## Recommended Next Actions
1. Highest impact: ...
2. Quick wins: ...
3. Blocked items: ...
```

## Key Patterns to Check

When scanning code, look for these indicators:

- `pass` or `...` as function body = STUBBED
- `# TODO` or `# FIXME` comments = incomplete
- `raise NotImplementedError` = STUBBED
- Empty `__init__.py` with no classes = MISSING
- Import errors in `__init__.py` = broken integration
- No tests in `tests/` for a module = untested (note separately)

## Calibration

Compare your audit against known facts:
- The OpenClaw registries (6 registries) should all show as IMPLEMENTED
- The CLAW Cursor rule should exist at `.cursor/rules/claw-architecture.mdc`
- Redis URLs in docker-compose should all have `/N` suffixes
