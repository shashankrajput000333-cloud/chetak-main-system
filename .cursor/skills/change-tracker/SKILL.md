---
name: change-tracker
description: Tracks and documents all changes, enhancements, and tuning done to the project. Automatically updates CHANGELOG.md, IMPLEMENTATION_STATUS.md, creates ADRs for architectural decisions, and maintains enhancement logs. Use after completing any work to ensure proper documentation.
---

# Change Tracker Skill

Ensure every change is properly documented across all tracking systems.

## When to Use

- After completing any feature, fix, or enhancement
- After making architectural decisions
- After tuning/optimization work
- Before creating a PR
- At the end of every work session

## Documentation Hierarchy

```
docs/
├── design/
│   └── IMPLEMENTATION_STATUS.md    # Overall progress tracking
├── adr/
│   └── ADR-NNN-title.md           # Architecture Decision Records
├── enhancements/
│   └── ENH-NNN-title.md           # Enhancement logs
└── progress/
    └── YYYY-MM-DD-session.md      # Daily progress logs

CHANGELOG.md                        # User-facing changelog
```

## Change Types

### Type 1: Feature/Fix/Refactor
**Update**: `CHANGELOG.md`, `IMPLEMENTATION_STATUS.md`

### Type 2: Architecture Decision
**Create**: `docs/adr/ADR-NNN-title.md`
**Update**: `CHANGELOG.md`, `IMPLEMENTATION_STATUS.md`

### Type 3: Enhancement/Tuning
**Create**: `docs/enhancements/ENH-NNN-title.md`
**Update**: `CHANGELOG.md`, `IMPLEMENTATION_STATUS.md`

### Type 4: Session Work
**Create**: `docs/progress/YYYY-MM-DD-session.md`
**Update**: `IMPLEMENTATION_STATUS.md`

---

## CHANGELOG.md Format

```markdown
## [Unreleased]

### {Category} ({Date})

#### Added
- {description} -- {file(s)}

#### Changed
- {description} -- {file(s)}

#### Fixed
- {description} -- {file(s)}

#### Deprecated
- {description}

#### Removed
- {description}

#### Security
- {description}
```

**Categories**: Feature, Enhancement, Hardening, Performance, Testing, Infrastructure, Security

---

## ADR (Architecture Decision Record) Format

Create at: `docs/adr/ADR-NNN-{kebab-case-title}.md`

```markdown
# ADR-NNN: {Title}

## Status
{Proposed | Accepted | Deprecated | Superseded by ADR-XXX}

## Date
{YYYY-MM-DD}

## Context
{What is the issue we're facing? What forces are at play?}

## Decision
{What is the change we're proposing and/or doing?}

## Consequences

### Positive
- {benefit}

### Negative
- {tradeoff}

### Neutral
- {observation}

## Alternatives Considered
1. {Alternative A}: {why rejected}
2. {Alternative B}: {why rejected}

## Related
- ADR-XXX: {related decision}
- {external reference}
```

### ADR Triggers
Create an ADR when:
- Choosing between competing technologies
- Changing architectural patterns
- Adding new infrastructure dependencies
- Modifying data models significantly
- Changing API contracts
- Adding new security measures

---

## Enhancement Log Format

Create at: `docs/enhancements/ENH-NNN-{kebab-case-title}.md`

```markdown
# ENH-NNN: {Title}

## Type
{Performance | Reliability | Usability | Maintainability | Security}

## Date
{YYYY-MM-DD}

## Summary
{One paragraph description of the enhancement}

## Motivation
{Why was this enhancement needed?}

## Changes Made

### Files Modified
| File | Change |
|------|--------|
| {path} | {description} |

### Configuration Changes
| Setting | Before | After |
|---------|--------|-------|
| {setting} | {old} | {new} |

## Metrics

### Before
- {metric}: {value}

### After
- {metric}: {value}

### Improvement
- {metric}: {percentage}% improvement

## Testing
{How was this enhancement tested?}

## Rollback
{How to revert if needed}

## Related
- ADR-XXX: {if architectural}
- Issue/PR: #{number}
```

---

## Session Progress Format

Create at: `docs/progress/YYYY-MM-DD-session.md`

```markdown
# Session Progress: {YYYY-MM-DD}

## Agent/Author
{name}

## Duration
{start_time} - {end_time}

## Objective
{What was the goal of this session?}

## Work Completed

### Tasks
- [x] {task_id}: {description}
- [x] {task_id}: {description}
- [ ] {task_id}: {incomplete - reason}

### Files Changed
| File | Action | Description |
|------|--------|-------------|
| {path} | Added/Modified/Deleted | {description} |

### Tests Added/Updated
| Test File | Tests | Status |
|-----------|-------|--------|
| {path} | {count} | Pass/Fail |

## Documentation Updated
- {file}: {what was updated}

## Blockers Encountered
- {blocker}: {resolution or status}

## Handoff Notes
{What the next agent/session needs to know}

## Next Steps
1. {step}
2. {step}
```

---

## IMPLEMENTATION_STATUS.md Update Guide

After each change, update the relevant section:

### Phase/Module Update
```markdown
### Phase X: {Name} -- {STATUS}

**Updated: {YYYY-MM-DD}**

| Change | File(s) | Impact |
|--------|---------|--------|
| {description} | {path} | {impact} |
```

### Test Count Update
```markdown
| Service | Tests | Status |
|---------|-------|--------|
| {name} | {count} | PASS |
```

### Remaining Work Update
```markdown
## Remaining Work

| Item | Scope | Priority | Status |
|------|-------|----------|--------|
| ~~{done item}~~ | ~~{scope}~~ | ~~Done~~ |
| {new item} | {scope} | {priority} | {status} |
```

---

## Automated Tracking Workflow

After completing work:

### Step 1: Identify Change Type
- Feature/Fix/Refactor → Update CHANGELOG + STATUS
- Architecture Decision → Create ADR + Update CHANGELOG + STATUS
- Enhancement/Tuning → Create ENH log + Update CHANGELOG + STATUS
- Session Work → Create progress log + Update STATUS

### Step 2: Gather Information
```
Files changed: {list}
Tests added/updated: {count}
Lines added/removed: {stats}
Dependencies added: {list}
Config changes: {list}
```

### Step 3: Generate Documentation

#### For CHANGELOG.md
Add entry under `[Unreleased]`:
```markdown
### {Category} ({Date})

#### Added
- {description}
```

#### For IMPLEMENTATION_STATUS.md
Update:
- Test counts if changed
- Phase status if applicable
- Remaining work table
- Last updated date

#### For ADR (if architectural)
Create new file with next available number

#### For Enhancement Log (if tuning)
Create new file with next available number

### Step 4: Commit Documentation
Include docs in the same commit as code changes:
```bash
git add CHANGELOG.md docs/design/IMPLEMENTATION_STATUS.md docs/adr/* docs/enhancements/*
git commit -m "docs: update tracking for {change_description}"
```

---

## Quick Templates

### CHANGELOG Quick Entry
```markdown
- {verb} {component}: {what} -- `{file(s)}`
```
Examples:
- Added bracket order support in OMS -- `oms/bracket_order.py`
- Fixed SQL injection in order listing -- `repositories/postgres.py`
- Improved WebSocket connection handling -- `notifications/in_app_notifier.py`

### ADR Filename
```
ADR-{NNN}-{kebab-case-title}.md

Examples:
ADR-001-use-timescaledb-for-time-series.md
ADR-002-claw-architecture-pattern.md
ADR-003-redis-db-allocation.md
```

### Enhancement Filename
```
ENH-{NNN}-{kebab-case-title}.md

Examples:
ENH-001-connection-pool-tuning.md
ENH-002-batch-websocket-sends.md
ENH-003-index-optimization.md
```

---

## Checklist

Before marking work complete:

- [ ] CHANGELOG.md updated with new entries
- [ ] IMPLEMENTATION_STATUS.md test counts updated
- [ ] IMPLEMENTATION_STATUS.md phase status updated (if applicable)
- [ ] ADR created (if architectural decision)
- [ ] Enhancement log created (if performance/tuning)
- [ ] Session progress logged (for multi-session work)
- [ ] Documentation committed with code

---

## Integration with Other Skills

### After /phase-implement
```
1. Run /change-tracker
2. Update CHANGELOG with phase completion
3. Update IMPLEMENTATION_STATUS phase section
4. Create ENH logs for any tuning done
```

### After /code-review
```
1. If changes requested, track fixes
2. Update progress log with review feedback
```

### After /gap-audit
```
1. Update IMPLEMENTATION_STATUS with audit findings
2. Add remaining work items
```
