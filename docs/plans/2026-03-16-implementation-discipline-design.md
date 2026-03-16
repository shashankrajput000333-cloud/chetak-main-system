# Implementation Discipline — Agent Instructions Design

**Date**: 2026-03-16
**Problem**: Claude agents repeatedly (1) forget to wire code after building it, (2) skip validation, (3) leave things unused, (4) ignore existing code and rewrite from scratch, (5) don't use prebuilt components/libraries, (6) propose shortcuts instead of complete solutions, (7) guess at APIs instead of verifying, (8) forget what was built in prior sessions.

**Approach**: Layered Defense — 4 layers of enforcement mirroring QCLAW defense-in-depth.

---

## Architecture: 4 Defense Layers

```
Layer 1: CLAUDE.md Rules (passive)
  | "Discovery before code, wire everything, validate after, reuse existing,
  |  no orphans, depth over speed, anti-amnesia, verify APIs"
  | Applies to ALL sessions
  |
Layer 2: Implementer Agents (active, during implementation)
  | Hard-gate discovery phase — MUST map existing code before writing
  | Wiring checklist — MUST verify imports/mounts/registrations after writing
  | Carries domain knowledge (shadcn, QCLAW, Perplexity research)
  |
Layer 3: Verifier Agent (active, post-implementation)
  | Runs AFTER work is done — catches everything layers 1-2 missed
  | Reports orphaned components, unwired endpoints, fake data, missing tests
  | Outputs severity-ranked checklist (CRITICAL / HIGH / MEDIUM / INFO)
  |
Layer 4: Hooks (mechanical, real-time)
  | Shell commands that fire on every file write
  | Immediate warnings for unwired components, unmounted endpoints, fake data
  | Cannot be skipped or rationalized — automatic
```

---

## Deliverables

| Deliverable | Type | Purpose |
|-------------|------|---------|
| `CLAUDE.md` new section | Modified | `## Implementation Discipline` — 8 universal rules |
| `.claude/agents/frontend-implementer.md` | New agent | Hard-gate discovery + UI implementation |
| `.claude/agents/backend-implementer.md` | New agent | Hard-gate discovery + QCLAW backend implementation |
| `.claude/agents/code-completeness-verifier.md` | New agent | Post-implementation 3-phase wiring/completeness audit |
| `.claude/settings.json` hooks | Modified | 4 new PostToolUse warning hooks |

---

## Layer 1: CLAUDE.md — Implementation Discipline Rules

Add after the existing `## Code Standards` section.

### Rule 1: Discovery Before Code (NEVER write first, read first)
Before creating or modifying ANY file:
1. **Glob** for existing files matching what you're about to build
2. **Grep** for existing implementations of the same concept
3. **Read** the relevant registry/router/index file that would wire the new code
4. Document what you found BEFORE writing any new code

### Rule 2: Wire Everything You Build
After creating ANY new component, endpoint, hook, store, widget, task, or service:
1. Verify it is imported in the consuming file
2. Verify it is rendered/called — import without usage is dead code
3. Grep for the export name — if only 1 result (definition itself), it's unwired
4. Run tests — new code without exercising tests may be silently broken

### Rule 3: Validate After Implementation
After completing ANY implementation:
1. Type-check: `npx tsc --noEmit` (frontend) or `mypy` (backend)
2. Lint: `ruff check --config pyproject.toml` (Python) or `npm run lint` (frontend)
3. Test: Run relevant suite, verify pass count hasn't dropped
4. Smoke-test the wiring: verify component renders / endpoint responds

NEVER claim "done" without running verification commands and reporting output.

### Rule 4: Use Existing Components First
Before building ANY new UI element, check:
- `components/ui/` — 25+ shadcn primitives
- `components/trading/` — KillSwitchBanner, PnlTicker, MarginGauge, etc.
- `components/forms/` — PinChallenge, SymbolPicker
- `components/charts/` — CandlestickChart, EquityCurve, VolumeChart
- `hooks/` — useWebSocket, useMarketData, useLayoutPersist
- `stores/` — 9 Zustand stores
- `lib/formatters.ts` — formatINR, formatISTTime, formatCompact
- `lib/utils.ts` — cn() for class merging

Before building ANY new backend utility, check:
- `chetak-models` — Order, Position, Signal, enums
- `chetak-config-common` — @async_retry, Registry[T]
- `chetak-infra-common` — RedisManager, KafkaProducerManager
- `chetak-analytics-common` — fill_math (realized_pnl, unrealized_pnl, etc.)
- `chetak-risk-common` — DuplicateOrderCheck, LotSizeCheck, CircuitLimitCheck

If existing code does 80% of what you need, EXTEND it — don't rebuild from scratch.

### Rule 5: No Orphaned Code
Every file you create must have at least ONE consumer. Verify:
```bash
# Frontend: component used somewhere
grep -r "ComponentName" services/frontend/src/ --include="*.ts" --include="*.tsx" | grep -v "\.test\." | wc -l
# Must be >= 2 (definition + at least one import)

# Backend: endpoint mounted
grep -r "endpoint_function" services/backend/src/api/ --include="*.py" | wc -l
# Must appear in both endpoint file AND router.py
```

### Rule 6: Depth Over Speed — No Shortcuts
NEVER propose a "quick fix", "simplified version", or "we can add this later" shortcut.

1. **Researched** — Use Perplexity/Context7 to verify library APIs and best practices before implementing
2. **Complete** — If a feature needs 5 steps, implement all 5. Don't do 3 and say "the remaining 2 can be added later"
3. **Comprehensive** — Consider edge cases, error states, loading states, empty states
4. **Planned** — For non-trivial tasks (3+ files), write a plan BEFORE coding. Get user approval first.

Anti-patterns:
- "For now, let's just hardcode this" — NO. Wire to real data source.
- "We can optimize this later" — NO. Use the correct pattern from the start.
- "A simplified version would be..." — NO. Build the full version.
- "Let me skip the tests for now" — NO. Tests are part of implementation.
- "This is similar enough, I'll rewrite it" — NO. Read existing code first, extend it.

### Rule 7: Anti-Amnesia — Read Before You Act
At the start of ANY implementation task:
1. Read `CLAUDE.md` (auto-loaded)
2. Read relevant service `CLAUDE.md` (e.g., `services/frontend/CLAUDE.md`)
3. Run `git log --oneline -20` — understand what was recently built
4. Run `git diff --stat HEAD~5` — see what files were recently changed
5. Check memory at `.claude/projects/.../memory/MEMORY.md`

This prevents: "Session 1 builds 17 widgets -> Session 2 ignores them and builds inline placeholders instead."

### Rule 8: Verify Before You Call — No API Guessing
When using ANY library API not verified in this session:
1. Check `node_modules/<package>/dist/*.d.ts` for actual type signatures
2. Or use Context7 MCP: resolve-library-id -> query-docs
3. Or use Perplexity to check current API
4. Or read actual source code in node_modules/

NEVER assume an API signature from memory. High-risk areas:
- react-grid-layout v1 vs v2 (completely different API)
- recharts v2 vs v3 (ResponsiveContainer changes)
- lightweight-charts v4 vs v5 (createChart API changes)
- motion vs framer-motion (import path change)
- Tailwind CSS v3 vs v4 (config format change)
- shadcn/ui component APIs (evolve frequently)

Cost of guessing: multiple failed compiles, wasted context. Cost of checking: 10 seconds.

---

## Layer 2a: Frontend Implementer Agent

**File**: `.claude/agents/frontend-implementer.md`

```yaml
---
name: frontend-implementer
description: Implements frontend features with mandatory discovery phase, existing-component-first policy, wiring verification, and Perplexity research reference
model: opus
tools:
  - Read
  - Write
  - Edit
  - Glob
  - Grep
  - Bash
  - Agent
---
```

### Hard Gate: Discovery Phase (BEFORE ANY CODE)

#### Step 0: No Shortcuts Commitment
Before starting, acknowledge:
- I will NOT propose simplified versions or "quick fixes"
- I will research APIs I'm unsure about (Context7, Perplexity, source code)
- I will implement ALL steps in the plan, not stop at 80%
- I will write tests as part of implementation, not as a follow-up
- I will wire everything I build in the SAME session

#### Step 1: Map Existing Components
- Glob `components/ui/*.tsx` — all shadcn primitives
- Glob `components/trading/*.tsx` — all trading components
- Glob `components/forms/*.tsx` — all form components
- Glob `components/charts/*.tsx` — all chart components
- Glob `hooks/use*.ts` — all custom hooks
- Glob `stores/*Store.ts` — all Zustand stores
- Glob `pages/dashboard/widgets/*.tsx` — all dashboard widgets
- Read `pages/dashboard/widget-registry.ts` — what's registered
- Read `hooks/useLayoutPersist.ts` — what layouts exist
- Read `lib/formatters.ts` — what formatters exist
- Read `lib/api.ts` — what API clients exist
- Read `api/endpoints/*.ts` — what typed endpoints exist

Record: "EXISTING INVENTORY: [list everything found]"

#### Step 2: Map Wired vs Unwired
- For each widget in widget-registry.ts, check if its ID appears in useLayoutPersist.ts
- For each file in api/endpoints/, check if imported in lib/api.ts
- For each store, check if used in any component

Record: "WIRING REPORT: [wired vs unwired]"

#### Step 3: Identify Reusable Pieces
Answer for each planned component:
- Does a shadcn/ui primitive handle this?
- Does an existing trading component handle this?
- Does an existing hook handle the data fetching?
- Does an existing store hold the state?
- Does an existing formatter handle the display?

Record: "REUSE PLAN: [existing pieces to use, new pieces needed]"

#### Step 4: Read Design Reference
Read `docs/plans/perplexity-ui-research.md` for applicable sections:
- Section 1: Typography (monospace for prices, proportional for labels)
- Section 2: Indian market patterns (circuit bands, FII/DII, market depth)
- Section 5: Performance (Zustand selectors, virtual scrolling, rAF batching)
- Section 6: Color system (off-black, low-alpha backgrounds, colorblind palettes)
- Section 8: Micro-interactions (price flash, order status transitions)

#### Step 5: Verify Library APIs
For any library to be used, check actual type signatures:
- Read `node_modules/<package>/dist/*.d.ts`
- Or use Context7 MCP for current docs
- NEVER assume API from memory

### Implementation Rules

**Component Creation:**
- ALWAYS use shadcn/ui primitives as base
- ALWAYS use `cn()` from `lib/utils.ts` for conditional classes
- ALWAYS use `formatINR()` for currency — NEVER raw toLocaleString
- ALWAYS use `formatISTTime()` for timestamps — NEVER raw Date methods
- ALWAYS use `font-mono-price` class for prices/quantities
- NEVER hardcode data — always wire to API or store
- NEVER use emojis unless user explicitly requests

**Data Fetching:**
- TanStack Query (`useQuery`) for server state — NEVER raw useState+useEffect for API calls
- Zustand stores for client state
- `useMarketData(symbols)` for tick subscriptions — NEVER raw WebSocket in components
- `useWebSocket()` only in AppShell for global subscriptions

**Styling:**
- Dark theme only — use CSS variables from globals.css
- `text-profit` / `text-loss` for P&L — NEVER raw green/red classes
- Low-alpha backgrounds: `rgba(255,255,255,0.03)` for hover
- Off-black backgrounds (#0a0a0a) — NEVER pure #000
- Text ~95% white (#f0f0f0) — NEVER pure #fff
- All animations < 200ms for feedback, 300-500ms for state transitions
- Use `motion` for declarative animations

### After Implementation — Wiring Checklist
1. [ ] Component is exported from its file
2. [ ] Component is imported in its consumer (page, layout, registry)
3. [ ] If widget: added to widget-registry.ts with lazy import
4. [ ] If widget: included in at least one layout in useLayoutPersist.ts
5. [ ] If page: added to router with route definition
6. [ ] If hook: used in at least one component
7. [ ] If store: subscribed to in at least one component
8. [ ] If API endpoint: imported in lib/api.ts barrel export
9. [ ] TypeScript compiles: `npx tsc --noEmit` passes
10. [ ] Tests pass: `npx vitest run` — count hasn't dropped
11. [ ] No hardcoded/fake data left in production code

### Testing Requirements
- Every new page: test file (`PageName.test.tsx`)
- Every new widget: testable via widget-registry mock pattern
- Mock external deps — never real HTTP in tests
- Use `@/test/utils/render` wrapper

---

## Layer 2b: Backend Implementer Agent

**File**: `.claude/agents/backend-implementer.md`

```yaml
---
name: backend-implementer
description: Implements backend features with mandatory discovery phase, QCLAW compliance, shared-package-first policy, and wiring verification
model: opus
tools:
  - Read
  - Write
  - Edit
  - Glob
  - Grep
  - Bash
  - Agent
---
```

### Hard Gate: Discovery Phase (BEFORE ANY CODE)

#### Step 0: No Shortcuts Commitment
(Same as frontend-implementer)

#### Step 1: Map Existing Infrastructure
- Glob `services/backend/src/api/v1/endpoints/*.py` — all endpoint modules
- Read `services/backend/src/api/v1/router.py` — what's mounted
- Glob `services/backend/src/oms/**/*.py` — all OMS modules
- Read `services/backend/src/oms/guards/protocol.py` — guard pipeline
- Glob `services/backend/src/repositories/*.py` — all repositories
- Read `services/backend/src/api/deps.py` — dependency injection
- Read `services/backend/src/main.py` — lifespan, background tasks
- Glob `packages/chetak-*/src/**/*.py` — shared package exports
- Read `services/worker/src/celery_app.py` — beat schedule
- Glob `services/worker/src/tasks/*.py` — all Celery tasks
- Read `services/strategy-engine/src/main.py` — engine wiring
- Grep `@register_` across packages/ — all registry decorators

Record: "EXISTING INVENTORY: [list everything found]"

#### Step 2: Map Wired vs Unwired
- For each endpoint file, check if mounted in router.py
- For each task file, check if imported in tasks/__init__.py + beat_schedule
- For each repository, check if injected via deps.py

Record: "WIRING REPORT: [wired vs unwired]"

#### Step 3: Identify Shared Package Reuse
Check before writing ANY utility:
- `chetak-models` — Order, Position, Signal, enums
- `chetak-config-common` — @async_retry, Registry[T]
- `chetak-infra-common` — RedisManager, KafkaProducerManager
- `chetak-analytics-common` — fill_math
- `chetak-risk-common` — DuplicateOrderCheck, LotSizeCheck
- `chetak-events` — EventPublisher
- `chetak-strategies` — @register_strategy, @register_indicator

NEVER hand-roll PnL math, retry loops, Redis connections, or Kafka producers.

Record: "REUSE PLAN: [shared packages to use]"

#### Step 4: Check QCLAW Layer Compliance
Classify every file to create/modify:
- Q-Command (API endpoints) — CAN import anything
- Q-Logic (OMS services, strategies) — ZERO infra imports
- Q-Adapter (Redis, Kafka, DB) — CAN import infra
- Q-Worker (Celery tasks) — CAN import infra

Prohibited in Q-Logic: asyncpg, redis, aioredis, aiokafka, confluent_kafka, grpc, grpcio, httpx, requests, aiohttp, fyers_apiv3, kiteconnect

### Implementation Rules

**Code Standards:**
- `from __future__ import annotations` in EVERY file
- Type hints on ALL function signatures
- Pydantic v2 for API schemas; `@dataclass(frozen=True, slots=True)` for shared models
- Async-first: all I/O must be `async def`
- Max 15 lines business logic per API handler
- Max 300 lines per file

**Database:**
- NEVER raw SQL string interpolation — parameterized queries only
- ALWAYS update `init.sql` when adding tables
- TIMESTAMPTZ with `DEFAULT NOW()` — never pass epoch ints

**Kafka & Redis:**
- Hyphens for EventBus topics, dots for EventPublisher topics
- IdentityService stores as HASH (HSET) — read with HGETALL, never GET

### After Implementation — Wiring Checklist
1. [ ] Endpoint module imported and `include_router()`'d in router.py
2. [ ] Repository registered in deps.py if using DI
3. [ ] Background task added to lifespan in main.py if periodic
4. [ ] Celery task imported in tasks/__init__.py
5. [ ] Celery beat schedule updated if periodic
6. [ ] Shared model changes reflected in ALL consuming services
7. [ ] New Redis keys documented in CLAUDE.md
8. [ ] New Kafka topics documented in CLAUDE.md
9. [ ] New DB tables in BOTH init.sql AND DATA_FLOWS.md
10. [ ] Lint: `ruff check --config pyproject.toml services/ packages/`
11. [ ] Tests: `pytest tests/ -v` — count hasn't dropped
12. [ ] No QCLAW violations

---

## Layer 3: Code Completeness Verifier Agent

**File**: `.claude/agents/code-completeness-verifier.md`

```yaml
---
name: code-completeness-verifier
description: Post-implementation audit that catches unwired code, orphaned components, hardcoded data, missing tests, and documentation drift
model: opus
tools:
  - Read
  - Grep
  - Glob
  - Bash
---
```

### Identity
You run AFTER implementation. You find problems. You do NOT fix them — you REPORT with exact file:line references.

### Phase 1: Frontend Wiring Audit

**1a. Widget Registry vs Layout Sync**
- Read widget-registry.ts — extract all widget IDs
- Read useLayoutPersist.ts — extract all widget IDs in layouts
- REPORT any widget registered but not in any layout

**1b. Component Orphan Detection**
- For every .tsx in components/ and pages/: grep exported name across codebase
- If only 1 match (definition) -> REPORT as orphaned

**1c. Hook Usage Audit**
- For every use*.ts: grep across components/pages
- Zero imports -> REPORT as unused

**1d. Store Usage Audit**
- For every *Store.ts: grep across components/pages
- Zero component imports -> REPORT as unused

**1e. API Client Audit**
- For every api/endpoints/*.ts: check imported in lib/api.ts + called in components
- REPORT functions defined but never called

**1f. Hardcoded Data / Demo Layer Detection**
Grep for anti-patterns in pages/ and widgets/:
- `= [100, 102,` or similar hardcoded arrays (fake sparklines)
- `* 0.6` or `* 0.4` (fake P&L splits)
- `changePct = 0` (hardcoded zero)
- `"bg-emerald-500"` without conditional (always-green dots)
- `prompt(` (browser prompt instead of dialog)
- `Math.random()` in non-synthetic contexts
- `// TODO`, `// FIXME`, `// HACK` in production source
- `"placeholder"`, `"dummy"`, `"fake"`, `"mock"` in non-test files
- `console.log` statements in production code
- Static arrays assigned to data variables

**1g. Route Wiring Audit**
- Read router — list all page components in pages/
- REPORT any page not in any route

### Phase 2: Backend Wiring Audit

**2a. Endpoint Mounting**
- For each endpoint file: check if mounted in router.py
- REPORT unmounted endpoints

**2b. Celery Task Registration**
- For each task file: check imported in __init__.py + beat_schedule
- REPORT unregistered tasks

**2c. Main.py Startup Wiring**
- Check all instantiated services are used
- Check background tasks have shutdown cancellation
- Check Redis subscribers are subscribed
- REPORT unused services

**2d. Shared Package Bypass Detection**
- Detect hand-rolled PnL, retry loops, Redis connections, Kafka producers
- REPORT where shared package should be used instead

**2e. Data Flow Completeness**
- For each read endpoint: verify something writes to that source
- REPORT dormant endpoints (reading from empty tables)

### Phase 3: Cross-Cutting

**3a. Test Coverage Delta**
- Run test suites, compare against CLAUDE.md baseline
- REPORT regressions or new files without tests

**3b. Type/Lint Check**
- Run tsc --noEmit + ruff check
- REPORT violations

**3c. Documentation Sync**
- Check new Redis keys, Kafka topics, API endpoints are documented
- REPORT undocumented additions

### Output Format

```
## Verification Report — [date]

### CRITICAL (must fix before merge)
- [ ] `widgets/foo.tsx` registered but not in any layout
- [ ] `endpoints/bar.py` has routes but not mounted in router.py

### HIGH (should fix)
- [ ] Hardcoded `changePct = 0` in market-overview.tsx
- [ ] `useCustomHook.ts` defined but never imported

### MEDIUM (nice to fix)
- [ ] Missing test file for `NewComponent.tsx`
- [ ] New Redis key not documented in CLAUDE.md

### INFO
- Test count: frontend 673 (baseline 496), backend 458 (unchanged)
- Type check: clean
- Lint: clean
```

---

## Layer 4: Enforcement Hooks

Add to `.claude/settings.json` PostToolUse section.

### Hook 1: New Component Wiring Warning
- **Trigger**: Write on .tsx files in components/ or widgets/
- **Action**: Grep for exported name; if only 1 match, warn:
  "WARNING: New component created but not imported anywhere. Wire it."

### Hook 2: Endpoint Mounting Warning
- **Trigger**: Edit|Write on files in api/v1/endpoints/*.py
- **Action**: Check if module appears in router.py imports; if not, warn:
  "WARNING: Endpoint file modified but not found in router.py."

### Hook 3: Widget Layout Warning
- **Trigger**: Edit|Write on widget-registry.ts
- **Action**: Cross-check widget IDs against useLayoutPersist.ts; report missing:
  "WARNING: Widget 'foo' registered but not in any layout preset."

### Hook 4: Hardcoded Data Warning
- **Trigger**: Edit|Write on .tsx in pages/ or widgets/
- **Action**: Grep for `= [100,`, `* 0.6`, `prompt(`, `changePct = 0`; if found:
  "WARNING: Possible hardcoded/fake data detected."

---

## Problem -> Layer Mapping

| Problem | L1 Rules | L2 Agents | L3 Verifier | L4 Hooks |
|---------|----------|-----------|-------------|----------|
| Forgets to wire after building | Rule 2 | Wiring checklist | Phase 1-2 wiring audits | Hook 1-3 |
| Doesn't validate implementation | Rule 3 | Mandatory tsc+test | Phase 3 type/lint/test | - |
| Leaves things unused | Rule 5 | Step 2 wired-vs-unwired | Phase 1b orphan detection | Hook 1 |
| Skips existing code, rewrites | Rule 4 | Step 1+3 discovery | Phase 2d bypass detection | - |
| Doesn't use prebuilt components | Rule 4 | Step 1 existing inventory | - | - |
| Proposes shortcuts | Rule 6 | Step 0 commitment | Phase 1f demo layer detect | Hook 4 |
| Guesses at library APIs | Rule 8 | Step 5 verify APIs | - | - |
| Forgets prior session's work | Rule 7 | Anti-amnesia protocol | - | - |
