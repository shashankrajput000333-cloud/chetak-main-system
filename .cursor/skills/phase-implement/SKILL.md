---
name: phase-implement
description: Implements a specific enhancement phase from the Chetak platform plan. Reads the plan file, extracts tasks for the target phase, and systematically implements each one with proper CLAW layering and OpenClaw extension patterns. Use when the user wants to implement a phase, execute the plan, or work on a specific enhancement group (Phase A, B, C, D, or any named phase).
---

# Phase Implementation Skill

Systematically implement all tasks in a named enhancement phase from the Chetak plan.

## When to Use

- User says "implement Phase A", "work on Phase B", "execute the plan"
- User references specific phase tasks (e.g., "implement the backtest engine")
- Starting a new implementation session after reviewing gaps

## Implementation Process

### Step 1: Load the Plan

Read the plan file to extract the target phase:

```
.cursor/plans/quant_system_enhancement_plan_*.plan.md
```

Identify:
- Phase name and description
- Individual tasks within the phase (e.g., `phase-a1`, `phase-a2`, ...)
- Gap IDs resolved by this phase
- Dependencies on other phases

### Step 2: Read Cursor Rules

Before writing any code, read all applicable Cursor rules:

```
.cursor/rules/claw-architecture.mdc     -- CLAW layering
.cursor/rules/python-backend.mdc        -- Python standards
.cursor/rules/oms-trading.mdc           -- OMS rules (if Phase A/C)
.cursor/rules/strategy-development.mdc  -- Strategy rules (if Phase B)
.cursor/rules/infrastructure.mdc        -- Infra rules (if Phase D)
.cursor/rules/react-frontend.mdc        -- Frontend rules (if UI work)
```

### Step 3: Create Todo List

Create todos for each task in the phase. Mark the first as `in_progress`.

### Step 4: Implement Each Task

For each task, follow CLAW layering:

1. **Define interfaces** (Logic layer)
   - Abstract base classes, type definitions, data models
   - Files: `models.py`, `base.py`, protocol files

2. **Implement business logic** (Logic layer)
   - Pure functions, state machines, validators
   - Zero infrastructure imports
   - Files: service modules, domain logic

3. **Build adapters** (Adapter layer)
   - Database repositories, API clients, message publishers
   - Implement interfaces from step 1
   - Files: `repositories/`, `adapters/`, `clients/`

4. **Wire entry points** (Command layer)
   - API endpoints, CLI commands, WebSocket handlers
   - Max 15 lines of logic per handler
   - Files: `api/endpoints/`, `routes/`

5. **Create workers** (Worker layer, if needed)
   - Background tasks, event handlers, scheduled jobs
   - Delegate to Logic layer
   - Files: `tasks/`, `engine.py`

### Step 5: Extension Points

When the task adds new capabilities, use OpenClaw registries:

| Adding... | Use |
|-----------|-----|
| New strategy | `@register_strategy("name")` |
| New indicator | `@register_indicator("name")` |
| New broker | `@register_execution_adapter("name")` |
| New risk check | `@register_risk_check` |
| New order type | `@register_order_type("name")` |
| New notification | `@register_channel("name")` |

Never modify registry `__init__.py` files or core base classes.

### Step 6: Test & Verify

After each task:
1. Check for linter errors on modified files
2. Verify imports resolve correctly
3. Ensure no CLAW layer violations
4. Mark todo as `completed`

### Step 7: Phase Summary

After all tasks complete, output:

```markdown
## Phase {X} Implementation Summary

### Tasks Completed
- [task-id]: description -- files created/modified

### Gaps Resolved
- GAP-XXX-NN: description

### Files Created
- path/to/new/file.py

### Files Modified
- path/to/existing/file.py

### Known Limitations
- What wasn't possible in this phase
- Dependencies on future phases

### Next Steps
- Recommended follow-up actions
- Next phase to implement
```

## Phase Quick Reference

| Phase | Focus | Key Pods |
|-------|-------|----------|
| Phase 0 | Rules, workflows, skills, docs | All |
| Phase A | Execution: OMS, fills, exits, workers, engine wiring | Pod 5, 6, 7 |
| Phase B | Research: backtest, historical data, walk-forward, paper trading | Pod 8, packages |
| Phase C | Advanced: smart routing, order types, options, risk, attribution, Monte Carlo | Pod 5, 8, frontend |
| Phase D | Production: audit, alerts, compliance, security, observability, CI/CD | All pods |

## Anti-Patterns to Avoid

- **Don't** edit the plan file itself
- **Don't** skip CLAW layering for speed
- **Don't** add infrastructure imports to Logic layer
- **Don't** modify registry base classes when adding extensions
- **Don't** create large monolithic files (max 300 lines per file)
- **Don't** leave stubbed functions without TODO comments explaining what's needed
