---
name: context-optimizer
description: Optimizes agent context loading for efficient token usage. Determines which files to load based on task type, caches commonly needed context, and provides layered loading strategies. Use when starting a session, switching tasks, or when context is becoming too large.
---

# Context Optimizer Skill

Manage context efficiently to maximize productivity while minimizing token usage.

## When to Use

- Starting a new session
- Switching between different types of tasks
- Context approaching limit
- Need to understand a new area of codebase

## Context Loading Tiers

### Tier 0: Always Loaded (Auto)
These are loaded automatically by the IDE:

```
CLAUDE.md           # ~2KB - Project overview, commands
.cursorrules        # ~2KB - Development rules
```

**Token cost**: ~1,500 tokens

### Tier 1: Task-Specific (Load on demand)

**For Backend/Python work**:
```
.cursor/rules/claw-architecture.mdc    # ~2KB - CLAW layering rules
.cursor/rules/python-backend.mdc       # ~2KB - Python standards
```

**For Frontend/React work**:
```
.cursor/rules/react-frontend.mdc       # ~2KB - React patterns
```

**For Trading/OMS work**:
```
.cursor/rules/oms-trading.mdc          # ~2KB - OMS rules
.cursor/rules/strategy-development.mdc # ~2KB - Strategy patterns
```

**Token cost per tier**: ~1,500 tokens

### Tier 2: Reference (Load for specific questions)

```
docs/design/ARCHITECTURE_HLD_LLD.md    # ~50KB - Full architecture
docs/design/OMS_ARCHITECTURE.md        # ~15KB - OMS details
docs/design/IMPLEMENTATION_STATUS.md   # ~5KB - Current status
```

**Strategy**: Load specific sections, not entire file

### Tier 3: Code Context (Load as needed)

```
# Entry points - understand flow
services/backend/src/main.py
services/backend/src/api/v1/router.py

# Specific modules being worked on
services/backend/src/oms/{file}.py
```

## Context Loading Patterns

### Pattern 1: Minimal Start
For quick fixes or small changes:

```
Load:
1. CLAUDE.md (auto)
2. Target file only
```

**Best for**: Typo fixes, small bug fixes, single-file changes

### Pattern 2: Standard Session
For typical development work:

```
Load:
1. CLAUDE.md + .cursorrules (auto)
2. Relevant rule file (.cursor/rules/python-backend.mdc)
3. Entry point of target service
4. Target files
```

**Best for**: Adding features, fixing bugs, refactoring

### Pattern 3: Architecture Work
For cross-service or design work:

```
Load:
1. CLAUDE.md + .cursorrules (auto)
2. .cursor/rules/claw-architecture.mdc
3. docs/design/ARCHITECTURE_HLD_LLD.md (relevant sections)
4. Entry points of affected services
```

**Best for**: New features spanning multiple pods, architectural changes

### Pattern 4: Full Audit
For comprehensive review:

```
Load:
1. All Tier 0 + Tier 1 files
2. IMPLEMENTATION_STATUS.md
3. Use /gap-audit skill
```

**Best for**: Sprint planning, status reviews, onboarding

## Context Pruning

When context is getting large, prune in this order:

1. **Remove debug output** - Test results, logs from previous runs
2. **Summarize large files** - Replace full file with summary
3. **Archive completed work** - Move finished subtasks to summary
4. **Drop unrelated files** - Files not needed for current task

## Efficient Patterns

### Use Grep Instead of Read
```
# BAD - loads entire file
Read: services/backend/src/oms/gateway.py

# GOOD - loads only relevant section
Grep: "class OrderGateway" in services/backend/src/oms/gateway.py
```

### Use Glob for Discovery
```
# BAD - read all files
Read all files in services/backend/src/api/v1/endpoints/

# GOOD - find then read specific
Glob: services/backend/src/api/v1/endpoints/*.py
Then: Read only the relevant one
```

### Batch Related Reads
```
# BAD - one at a time
Read: services/backend/src/oms/models.py
...wait...
Read: services/backend/src/oms/gateway.py
...wait...
Read: services/backend/src/oms/validators.py

# GOOD - batch related
Read all three in parallel (single request)
```

## Context Size Estimates

| File Type | Typical Size | Tokens |
|-----------|--------------|--------|
| CLAUDE.md | 3 KB | ~1,000 |
| Rule file (.mdc) | 3 KB | ~1,000 |
| Python module | 5-15 KB | 2,000-5,000 |
| React component | 3-10 KB | 1,000-3,500 |
| Full architecture doc | 50+ KB | 15,000+ |
| Test file | 5-10 KB | 1,500-3,000 |

**Target**: Keep active context under 50,000 tokens

## Task-to-Context Map

| Task Type | Load These |
|-----------|------------|
| Add API endpoint | python-backend.mdc, router.py, similar endpoint |
| Add strategy | strategy-development.mdc, base.py, similar strategy |
| Fix OMS bug | oms-trading.mdc, gateway.py, relevant OMS module |
| Frontend feature | react-frontend.mdc, similar component |
| Add tests | test-generate skill, target module, conftest.py |
| Backtest work | simulation engine, data_loader.py |
| Infrastructure | infrastructure.mdc, docker-compose.yml |

## Session Handoff

When handing off to another agent or session:

### Create Summary
```markdown
## Session Summary: {date}

### Context Loaded
- {list of files in context}

### Work Completed
- {file}: {change}

### Current State
- Working on: {task}
- Blocked by: {blocker or nothing}

### Next Steps
1. {step}

### Key Findings
- {insight relevant to next session}
```

### Save Context State
```json
{
  "loadedFiles": ["file1.py", "file2.py"],
  "currentTask": "Add bracket orders",
  "completedSubtasks": ["model", "validator"],
  "remainingSubtasks": ["repository", "endpoint"],
  "keyInsights": ["Use existing AdvancedOrder base class"]
}
```

## Output: Context Plan

```markdown
# Context Loading Plan

## Task: {description}

## Tier 0 (Auto-loaded)
- CLAUDE.md
- .cursorrules

## Tier 1 (Load now)
- {file}: {reason}

## Tier 2 (Load if needed)
- {file}: {when to load}

## Estimated Token Usage
- Current: {N} tokens
- After loading: {N} tokens
- Headroom: {N} tokens

## Pruning Recommendations
- {file}: {can be removed because...}
```
