# Documentation Refactor & Maintenance Plan

> **Date**: 2026-02-24 | **Scope**: Full documentation system audit, consistency fixes, and automation proposal

---

## 1. Assessment: What the Other Agent Got Right vs. Wrong

### Correct Observations (Confirmed by Deep Audit)

| Claim | Verdict | Evidence |
|-------|---------|----------|
| Service naming drift (arena=frontend in some docs) | **CONFIRMED** | `docs/architecture/system_architecture.md:22` uses `arena` for frontend; should be `visor` |
| ARCHITECTURE_REVIEW.md is stale | **CONFIRMED** | Header explicitly warns about `app/` → `src/` path drift |
| Redis DB inconsistency across docs | **PARTIALLY CONFIRMED** | DB 2 description varies (Sessions/Engine vs Identity service) between ADR-003, CLAUDE.md, DATA_FLOWS.md |
| Status labels inconsistent | **PARTIALLY CONFIRMED** | "ACTIVE" vs "BUILT, NOT LIVE" vs "active write; not yet reading" |
| Diagram portability problem | **CONFIRMED** | Some `file:///C:/Users/shash/...` absolute Windows paths in architecture docs |
| v1/v2 diagrams use outdated names | **CONFIRMED** | ARCHITECTURE_DIAGRAMS.md lists v1/v2 without archival markers |

### Wrong or Outdated Claims

| Claim | Verdict | Reality |
|-------|---------|---------|
| "No single source of truth + doc hierarchy" | **WRONG** | `docs/README.md` exists with "Start Here" section, doc map table, and explicit hierarchy |
| "No ADRs" | **WRONG** | 8 ADRs exist in `docs/adr/` (ADR-001 through ADR-008) + template |
| "Missing interface contracts / API catalog" | **MOSTLY WRONG** | `docs/DATA_FLOWS.md` IS the contract doc — Redis channels (Section 2), Kafka topics (Section 3), gRPC (Section 4), DB schema (Section 6), serialization formats (Section 13). It's comprehensive. |
| "Missing operational runbooks" | **PARTIALLY WRONG** | `docs/workflows/` has 7 how-to guides including `troubleshoot-order.md`, `go-live-checklist.md` |
| "Should adopt ADRs" | **ALREADY DONE** | 8 ADRs with template. Most architectural decisions documented. |
| "docs/README.md doesn't exist" | **WRONG** | 103-line README exists with doc map, naming table, Start Here, and contributing guide |

### What the Other Agent Missed Entirely

1. **18 CLAUDE.md files** — Root + 6 services + 11 packages. This IS the agent documentation system.
2. **`.specs/` directory** — 9 spec files covering PROJECT, ROADMAP, STATE, STACK, ARCHITECTURE, CONVENTIONS, STRUCTURE, TESTING, INTEGRATIONS
3. **`docs/workflows/`** — 7 operational workflow guides already exist
4. **`docs/TECHNICAL_SPEC.md`** — 51K authoritative module reference
5. **`docs/DATA_FLOWS.md`** — 27K comprehensive data flow reference (the "contracts" doc they wanted)
6. **`docs/broker-documentation/`** — 4 broker API reference docs
7. **Existing doc hierarchy in README.md** — "Start Here" with numbered priority reading order

---

## 2. Actual Documentation Inventory

### What We Have (Strong)

| Layer | Files | Purpose | Quality |
|-------|-------|---------|---------|
| **Agent Context** | 18 CLAUDE.md files | Auto-loaded per-directory agent context | 9/10 |
| **Human Entry Point** | docs/README.md | Doc map, naming table, reading order | 8/10 |
| **Authoritative Refs** | TECHNICAL_SPEC.md, DATA_FLOWS.md | Module reference + data flows | 9/10 |
| **Architecture** | 19 files in docs/architecture/ | System flows, subsystem deep-dives | 8/10 |
| **Design** | 25 files in docs/design/ | Per-service architecture + status tracking | 7/10 (some stale) |
| **Decisions** | 8 ADRs in docs/adr/ | Architecture decisions with rationale | 8/10 |
| **Enhancements** | 5 files in docs/enhancements/ | E1-E6 + DDD proposals | 8/10 |
| **Workflows** | 7 files in docs/workflows/ | How-to guides | 7/10 |
| **Project Specs** | 9 files in .specs/ | Vision, roadmap, state, conventions | 7/10 |
| **Broker Docs** | 8 files in docs/broker-documentation/ | Fyers/Zerodha/Upstox/Shoonya | 8/10 |

**Total: ~120+ active documentation files.** The system is comprehensive. The problem is not missing content — it's drift and inconsistency.

### What Needs Fixing (Weak)

| Issue | Severity | Location | Fix Type |
|-------|----------|----------|----------|
| `arena` used as frontend (should be `visor`) | CRITICAL | `docs/architecture/system_architecture.md:22` | Find-and-replace |
| ARCHITECTURE_REVIEW.md stale paths | HIGH | `docs/design/ARCHITECTURE_REVIEW.md` | Archive marker |
| IMPLEMENTATION_BLUEPRINT.md deprecated but no marker | HIGH | `docs/design/IMPLEMENTATION_BLUEPRINT.md` | Archive marker |
| v1/v2 diagrams not marked as archived | MEDIUM | `docs/design/ARCHITECTURE_DIAGRAMS.md` | Add archival header |
| ADR-003 Redis DB 2 description vs CLAUDE.md | MEDIUM | `docs/adr/ADR-003-redis-db-allocation.md` | Add update note |
| Absolute Windows paths in architecture docs | MEDIUM | Multiple files in docs/architecture/ | Regex replace |
| No doc-sync automation rule | MEDIUM | Root CLAUDE.md | Add documentation policy |
| Status labels not standardized | LOW | Multiple files | Convention note |

---

## 3. The Right Approach: Consolidate, Don't Rewrite

**Do NOT create more docs.** We already have 120+ files. Creating a new `docs/contracts/` directory, new runbooks, etc. would add redundancy with DATA_FLOWS.md, workflows/, and CLAUDE.md.

**Instead:**

1. ~~**Fix the 3 naming inconsistencies**~~ DONE (2026-02-24)
2. ~~**Archive 3 stale docs properly**~~ DONE (2026-02-24)
3. ~~**Add standardized status labels**~~ DONE (2026-02-24)
4. ~~**Add doc-sync policy to CLAUDE.md**~~ DONE (2026-02-24)
5. **Create reusable agent task templates** — templates in Section 5 below (ready for use)
6. ~~**Fix absolute paths**~~ DONE (2026-02-24) — 57 occurrences across 4 files

All Phase 1 tasks complete. Templates in Section 5 are ready for reuse.

---

## 4. Task Breakdown — File-by-File Edit Plan

### Task 1: Fix Service Naming (CRITICAL, 30 min)

**File: `docs/architecture/system_architecture.md`**
- Line 22: Change `FE["arena — Frontend Dashboard"]` → `FE["visor — Frontend (React)"]`
- Grep for all `arena` references in this file and fix any that mean "frontend"
- Keep `arena` references that correctly mean "simulation"

**File: `docs/design/SYSTEM_ARCHITECTURE.md`**
- Search for `arena` references that should be `visor`
- Fix Mermaid diagram service labels

**File: `docs/design/ARCHITECTURE_DIAGRAMS.md`**
- Add header before v1/v2 sections:
  ```markdown
  > **ARCHIVED**: v1 and v2 diagrams below use pre-Cavalry naming (backend, frontend, worker).
  > Current naming: see [docs/README.md Service Naming table](../README.md).
  > Use v3 diagrams for current architecture.
  ```

**Agent prompt for this task:**
```
Fix service naming inconsistencies across documentation. The frontend service
is `visor` (Port 3000, Pod 9). The simulation service is `arena` (Port 8003, Pod 8).
Some docs incorrectly use `arena` for the frontend.

1. Read docs/architecture/system_architecture.md — find and fix all `arena` references
   that should be `visor` (frontend). Keep `arena` where it correctly means simulation.
2. Read docs/design/SYSTEM_ARCHITECTURE.md — same fix.
3. Read docs/design/ARCHITECTURE_DIAGRAMS.md — add archive marker before v1/v2 diagrams.
4. Verify: grep all docs/ files for "arena" and confirm each usage is correct
   (simulation=arena, frontend=visor).
```

### Task 2: Archive Stale Documents (HIGH, 15 min)

**File: `docs/design/ARCHITECTURE_REVIEW.md`**
- Add deprecation header at line 1:
  ```markdown
  > **ARCHIVED (2026-02-17)**: This review uses outdated `app/` paths (now `src/`).
  > Current authoritative references:
  > - [`TECHNICAL_SPEC.md`](../TECHNICAL_SPEC.md) — Module reference
  > - [`DATA_FLOWS.md`](../DATA_FLOWS.md) — Inter-service communication
  > - [`IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md) — Current status
  ```

**File: `docs/design/IMPLEMENTATION_BLUEPRINT.md`**
- Add deprecation header at line 1:
  ```markdown
  > **DEPRECATED**: Replaced by [`TECHNICAL_SPEC.md`](../TECHNICAL_SPEC.md).
  > This file is retained for historical reference only.
  ```

**File: `docs/design/CONTAINERIZATION_AUDIT.md`**
- Add marker: `> **ARCHIVED**: Pre-Cavalry naming. See docs/README.md for current names.`

**Agent prompt:**
```
Archive 3 stale documentation files by adding deprecation headers.
Do NOT delete or move files — just add a clear header marking them as archived
and linking to the current authoritative reference.

1. docs/design/ARCHITECTURE_REVIEW.md — add ARCHIVED header, link to TECHNICAL_SPEC.md
2. docs/design/IMPLEMENTATION_BLUEPRINT.md — add DEPRECATED header, link to TECHNICAL_SPEC.md
3. docs/design/CONTAINERIZATION_AUDIT.md — add ARCHIVED header, link to README.md naming table
```

### Task 3: Update ADR-003 with Current State (MEDIUM, 10 min)

**File: `docs/adr/ADR-003-redis-db-allocation.md`**
- Add a "Current State" section at the end:
  ```markdown
  ## Current State (2026-02-24)

  All DB allocations remain as decided. Current key patterns:
  - See root `CLAUDE.md` Redis DB Allocation table (source of truth)
  - See `docs/DATA_FLOWS.md` Section 1 for expanded key patterns per DB
  - DB 2 now used for Sessions/Engine (including strategy subscriptions and config pub/sub)
  ```

**Agent prompt:**
```
Update docs/adr/ADR-003-redis-db-allocation.md with a "Current State" section
at the end. Note that all DB allocations remain as decided, and link to
CLAUDE.md (source of truth) and DATA_FLOWS.md (expanded key patterns).
Clarify DB 2 is "Sessions/Engine" (including strategy subscriptions and config pub/sub).
```

### Task 4: Standardize Status Labels (LOW, 10 min)

**File: `docs/design/IMPLEMENTATION_STATUS.md`**
- Add after "Current State Summary" table:
  ```markdown
  ### Status Label Convention

  | Label | Meaning |
  |-------|---------|
  | **ACTIVE** | In production, live, processing data |
  | **BUILT, NOT LIVE** | Code exists + tests pass, but not enabled in production |
  | **WRITE ACTIVE / READ PENDING** | Asymmetric — producer live, consumer disabled (CQRS pattern) |
  | **PENDING** | Designed but not yet implemented |
  | **DEFERRED** | Intentionally postponed (documented reason) |
  ```

**Agent prompt:**
```
Add a "Status Label Convention" section to docs/design/IMPLEMENTATION_STATUS.md
after the "Current State Summary" table. Define 5 standard labels:
ACTIVE, BUILT NOT LIVE, WRITE ACTIVE / READ PENDING, PENDING, DEFERRED.
```

### Task 5: Add Doc-Sync Policy to Root CLAUDE.md (MEDIUM, 15 min)

**File: Root `CLAUDE.md`**
- Add after "Documentation Tracking" section:
  ```markdown
  ## Documentation Sync Policy

  ### What MUST be updated after code changes

  | Change Type | Update Required |
  |-------------|----------------|
  | New/modified Redis key or DB | Root `CLAUDE.md` Redis sections + `docs/DATA_FLOWS.md` Section 1-2 |
  | New/modified Kafka topic | Root `CLAUDE.md` Kafka Topics Reference + `docs/DATA_FLOWS.md` Section 3 |
  | New/modified gRPC method | `docs/DATA_FLOWS.md` Section 4 |
  | New API endpoint | `docs/TECHNICAL_SPEC.md` endpoint table |
  | New DB table/column | `docs/DATA_FLOWS.md` Section 6 + `infrastructure/timescaledb/init.sql` |
  | Service port change | Root `CLAUDE.md` Quick Reference + `docs/README.md` naming table |
  | New shared package | Root `CLAUDE.md` + create `packages/<name>/CLAUDE.md` |
  | Architecture decision | New ADR in `docs/adr/` using template |
  | Feature status change | `docs/design/IMPLEMENTATION_STATUS.md` |

  ### Service Naming Convention

  All documentation MUST use cavalry codenames (ADR-008). Quick reference:
  - Frontend = `visor` (NOT arena, NOT frontend)
  - Simulation = `arena` (NOT frontend)
  - Database = `vault` (NOT postgres, NOT timescaledb)
  - Cache = `pulse` (NOT redis)
  - Message bus = `herald` (NOT kafka)
  - Full table: `docs/README.md` Service Naming section
  ```

**Agent prompt:**
```
Add a "Documentation Sync Policy" section to the root CLAUDE.md file,
placed after the existing "Documentation Tracking" section.
Include a table mapping code change types to required doc updates,
and a service naming convention reminder referencing ADR-008.
```

### Task 6: Fix Absolute Windows Paths (MEDIUM, 20 min)

**Files: All docs/architecture/*.md files**
- Search for `file:///C:/Users/shash/` and replace with repo-relative paths
- Example: `file:///C:/Users/shash/.../services/backend/src/main.py` → `services/backend/src/main.py`

**Agent prompt:**
```
Search all files in docs/architecture/ for absolute Windows file paths
(pattern: file:///C:/Users/shash/) and replace them with repo-relative paths.
For example:
  file:///C:/Users/shash/.../services/backend/src/main.py → services/backend/src/main.py
Only change the path references, don't modify surrounding text.
```

---

## 5. Reusable Agent Task Templates

### Template A: Post-Feature Doc Update

**When to use**: After implementing a new feature or fixing a bug that changes behavior.

**Agent prompt:**
```
Given this code change (describe change), update documentation:

1. Check if any Redis keys, Kafka topics, gRPC methods, or DB tables changed.
   If yes, update docs/DATA_FLOWS.md and root CLAUDE.md.
2. Check if any API endpoints were added/modified.
   If yes, update docs/TECHNICAL_SPEC.md.
3. Add a summary entry to docs/design/IMPLEMENTATION_STATUS.md under the
   appropriate section.
4. If this is an architecture decision, create a new ADR in docs/adr/ using
   the _TEMPLATE.md.
5. Update CHANGELOG.md with a one-line entry.
```

### Template B: Post-Audit Doc Update

**When to use**: After running a platform audit or forensic review.

**Agent prompt:**
```
Given the audit findings in (audit doc path), update documentation:

1. Add a summary section to docs/design/IMPLEMENTATION_STATUS.md with:
   - Date, scope, finding counts by severity
   - P0 items that must be fixed before next milestone
   - Link to full audit document
2. Update MEMORY.md with key learnings (patterns, not specific fixes).
3. If audit found doc inconsistencies, fix them directly.
4. Do NOT create new progress/ log files — the audit doc IS the record.
```

### Template C: Diagram Consistency Check

**When to use**: Before a milestone release or after major refactoring.

**Agent prompt:**
```
Verify documentation consistency across the chetak-main-system project:

1. Grep all docs/ for service names. Verify:
   - "visor" used for frontend (not "arena" or "frontend")
   - "arena" used only for simulation (not frontend)
   - All 15 cavalry codenames per docs/README.md naming table
2. Check Redis DB allocation:
   - Root CLAUDE.md "Redis DB Allocation" table
   - docs/DATA_FLOWS.md Section 1
   - docs/adr/ADR-003-redis-db-allocation.md
   All must agree on DB 0-5 purposes.
3. Check Kafka topics:
   - Root CLAUDE.md "Kafka Topics Reference" table
   - docs/DATA_FLOWS.md Section 3
   All must list the same topics with same status labels.
4. Report inconsistencies and fix them, using CLAUDE.md as source of truth.
```

### Template D: New Service/Package Doc Setup

**When to use**: When creating a new service or shared package.

**Agent prompt:**
```
Set up documentation for a new (service/package) called (name):

1. Create (services|packages)/<name>/CLAUDE.md following the pattern in
   existing service CLAUDE.md files. Include:
   - Quick Start (test command, lint command)
   - Purpose (1-2 sentences)
   - Module Map table
   - Gotchas section
2. Add the (service/package) to root CLAUDE.md:
   - Quick Reference table (add row)
   - Test Count Baseline table (add row)
   - File Patterns table if applicable
3. Add to docs/TECHNICAL_SPEC.md module reference.
4. Add to docs/DATA_FLOWS.md if it produces/consumes Redis/Kafka/gRPC.
5. Add to docs/README.md naming table if it's a new Docker service.
```

### Template E: Pre-Milestone Doc Sync

**When to use**: Before M2/M3 milestones to ensure docs reflect current state.

**Agent prompt:**
```
Prepare documentation for milestone (M2/M3) release:

1. Run Template C (diagram consistency check).
2. Verify docs/design/IMPLEMENTATION_STATUS.md reflects current state:
   - All test counts match (run each suite, update table).
   - All "ACTIVE" features are actually running.
   - All "PENDING" features are still pending.
3. Verify root CLAUDE.md gotchas are current (no stale warnings).
4. Verify docs/DATA_FLOWS.md Section 6 (DB schema) matches init.sql.
5. Update MEMORY.md "Current State" section with milestone status.
6. Create docs/progress/YYYY-MM-DD-milestone-prep.md with checklist.
```

---

## 6. Automation Proposal (What Should Be Default vs. Scripted)

### Default Process (Human Discipline)

Every PR that changes these directories MUST update docs:

| If you change... | You must update... |
|------------------|--------------------|
| `services/*/src/api/` | TECHNICAL_SPEC.md endpoint table |
| `infrastructure/timescaledb/init.sql` | DATA_FLOWS.md Section 6 |
| `infrastructure/docker/docker-compose.yml` | CLAUDE.md Quick Reference if ports changed |
| Any Redis key pattern | CLAUDE.md Redis sections + DATA_FLOWS.md |
| Any Kafka topic | CLAUDE.md Kafka Topics Reference + DATA_FLOWS.md |
| `packages/*/` (new package) | Create CLAUDE.md + update root CLAUDE.md |

### Automated Checks (Add to CI or Pre-commit)

**Phase 1 — Simple script (add now):**

```bash
#!/bin/bash
# scripts/doc-lint.sh — Run before major commits

echo "=== Doc Lint ==="

# 1. Check service naming consistency
echo "Checking service naming..."
ARENA_FRONTEND=$(grep -rl "arena.*[Ff]rontend\|arena.*[Dd]ashboard\|arena.*[Rr]eact\|arena.*:3000" docs/ --include="*.md" 2>/dev/null | grep -v archive/)
if [ -n "$ARENA_FRONTEND" ]; then
  echo "ERROR: 'arena' used for frontend in:"
  echo "$ARENA_FRONTEND"
  echo "  Frontend = visor, Simulation = arena"
fi

# 2. Check for absolute Windows paths
echo "Checking for absolute paths..."
ABS_PATHS=$(grep -rl "file:///C:" docs/ --include="*.md" 2>/dev/null | grep -v archive/)
if [ -n "$ABS_PATHS" ]; then
  echo "WARNING: Absolute Windows paths found in:"
  echo "$ABS_PATHS"
fi

# 3. Check Mermaid syntax (basic)
echo "Checking Mermaid blocks..."
# Just verify all ``` blocks are closed
python3 -c "
import pathlib, re
for f in pathlib.Path('docs').rglob('*.md'):
    if 'archive' in str(f): continue
    text = f.read_text(errors='ignore')
    opens = len(re.findall(r'\`\`\`mermaid', text))
    closes = text.count('\`\`\`') - opens
    if opens > 0 and closes < opens * 2:
        print(f'  WARNING: Unclosed Mermaid block in {f}')
" 2>/dev/null

echo "=== Done ==="
```

**Phase 2 — PR template checklist (add to .github/):**

```markdown
## PR Checklist

- [ ] Code changes compile and tests pass
- [ ] If Redis/Kafka/gRPC changed: updated CLAUDE.md + DATA_FLOWS.md
- [ ] If API endpoints changed: updated TECHNICAL_SPEC.md
- [ ] If DB schema changed: updated init.sql + DATA_FLOWS.md Section 6
- [ ] Service names use cavalry codenames (visor, forge, brain, scout, etc.)
- [ ] IMPLEMENTATION_STATUS.md updated if feature status changed
```

**Phase 3 — Git hook (optional, future):**

```bash
# .claude/hooks/post-edit-doc-reminder.sh
# After editing any .py file in services/, remind about doc sync
# This is lightweight — just a reminder, not a blocker
```

---

## 7. What NOT to Do (Avoiding Over-Engineering)

| Proposed by Other Agent | Why NOT to Do It | Better Alternative |
|------------------------|-------------------|-------------------|
| Create `docs/contracts/` directory | DATA_FLOWS.md IS the contracts doc | Add a note in README.md pointing to DATA_FLOWS.md |
| Create YAML/JSON service inventory for code generation | Over-engineering for 1 developer | CLAUDE.md Quick Reference table is sufficient |
| Build Docusaurus/mkdocs site | 120+ docs for 1 developer is fine as markdown | Maybe for M3 if team grows |
| Create separate `redis_channels.md`, `kafka_topics.md`, `grpc_tick_service.md` | Would duplicate DATA_FLOWS.md Sections 2, 3, 4 | Keep DATA_FLOWS.md as the single source |
| Create "canonical inventory file" | Already exists as CLAUDE.md tables | No action needed |
| CI check requiring docs for every changed directory | Too strict for solo developer | PR template checklist is sufficient |
| Normalize naming in an automated CI pipeline | Just fix the 3 known instances manually | Manual fix + doc-lint.sh for ongoing |

---

## 8. Execution Plan

### Phase 1: Fix Known Issues (2 hours, do now)

| # | Task | Files | Effort |
|---|------|-------|--------|
| 1 | Fix arena→visor naming | `docs/architecture/system_architecture.md`, `docs/design/SYSTEM_ARCHITECTURE.md` | 30 min |
| 2 | Archive stale docs | `ARCHITECTURE_REVIEW.md`, `IMPLEMENTATION_BLUEPRINT.md`, `CONTAINERIZATION_AUDIT.md` | 15 min |
| 3 | Update ADR-003 current state | `docs/adr/ADR-003-redis-db-allocation.md` | 10 min |
| 4 | Add status label convention | `docs/design/IMPLEMENTATION_STATUS.md` | 10 min |
| 5 | Add doc-sync policy to CLAUDE.md | Root `CLAUDE.md` | 15 min |
| 6 | Fix absolute Windows paths | Multiple docs/architecture/ files | 20 min |
| 7 | Mark v1/v2 diagrams as archived | `docs/design/ARCHITECTURE_DIAGRAMS.md` | 10 min |

### Phase 2: Add Automation — DONE (2026-02-24)

| # | Task | Files | Status |
|---|------|-------|--------|
| 8 | ~~Create `scripts/doc-lint.sh`~~ | `scripts/doc-lint.sh` | DONE |
| 9 | ~~Create PR template~~ | `.github/pull_request_template.md` | DONE |

### Phase 3: Create Agent Templates — DONE (2026-02-24)

| # | Task | Where | Status |
|---|------|-------|--------|
| 10 | Agent task templates | Section 5 of this doc (Templates A-E) | DONE |
| 11 | ~~Add doc drift check to continuous-hardening agent~~ | `.claude/agents/continuous-hardening.md` (Check #9) | DONE |

---

## 9. Doc System Architecture (After Refactor)

```
AUTHORITATIVE SOURCES (edit these):
├── CLAUDE.md (root)                  ← Agent: auto-loaded, source of truth for cross-cutting
├── services/*/CLAUDE.md (6)          ← Agent: auto-loaded per-service
├── packages/*/CLAUDE.md (11)         ← Agent: auto-loaded per-package
├── docs/TECHNICAL_SPEC.md            ← Human: authoritative module reference
├── docs/DATA_FLOWS.md                ← Human: authoritative data flow reference
└── docs/design/IMPLEMENTATION_STATUS.md ← Human: current build status

REFERENCE DOCS (read, don't duplicate):
├── docs/README.md                    ← Entry point, doc map, naming table
├── docs/adr/ (8 ADRs)               ← Architecture decisions
├── docs/architecture/ (19 files)     ← System flow diagrams
├── docs/design/ (25 files)           ← Per-service architecture
├── docs/workflows/ (7 files)         ← How-to guides
├── docs/enhancements/ (5 files)      ← Enhancement proposals
├── .specs/ (9 files)                 ← Project specs, roadmap, conventions

ARCHIVED (read for history only):
├── docs/design/ARCHITECTURE_REVIEW.md     ← Stale paths, superseded
├── docs/design/IMPLEMENTATION_BLUEPRINT.md ← Deprecated, use TECHNICAL_SPEC.md
├── docs/design/CONTAINERIZATION_AUDIT.md  ← Pre-cavalry naming
├── docs/archive/ (~231 files)             ← Historical dumps
└── docs/progress/ (session logs)          ← Point-in-time records
```

---

*This plan was produced by comparing the other agent's analysis against a 3-agent parallel deep audit of the actual codebase documentation state.*
