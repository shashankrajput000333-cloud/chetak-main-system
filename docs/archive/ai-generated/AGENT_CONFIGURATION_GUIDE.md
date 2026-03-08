> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Agent Configuration Guide

> Complete guide for configuring AI agents (Claude Code, Cursor, etc.) for optimal performance on the Chetak Trading Platform.

## Table of Contents

1. [Quick Start](#quick-start)
2. [Configuration Files](#configuration-files)
3. [Skills Reference](#skills-reference)
4. [Context Optimization](#context-optimization)
5. [Parallel Work](#parallel-work)
6. [Batching Strategies](#batching-strategies)
7. [Documentation Tracking](#documentation-tracking)
8. [Best Practices](#best-practices)

---

## Quick Start

### For Claude Code Agents

```bash
# Context is auto-loaded from:
# 1. CLAUDE.md (project overview)
# 2. .cursorrules (development rules)

# Start working immediately - context is ready
```

### For Cursor IDE Agents

```
1. Open project in Cursor
2. Rules in .cursor/rules/ auto-apply based on file type
3. Use /skill-name to invoke skills (e.g., /gap-audit)
```

---

## Configuration Files

### File Hierarchy

```
chetak-main-system/
├── CLAUDE.md                    # Master context for Claude Code
├── .cursorrules                 # Master rules for Cursor
├── .cursor/
│   ├── agent-config.json        # Agent configuration
│   ├── rules/
│   │   ├── claw-architecture.mdc    # CLAW layering rules
│   │   ├── python-backend.mdc       # Python standards
│   │   ├── react-frontend.mdc       # React standards
│   │   ├── oms-trading.mdc          # OMS rules
│   │   ├── strategy-development.mdc # Strategy rules
│   │   └── infrastructure.mdc       # Infrastructure rules
│   ├── skills/
│   │   ├── gap-audit/SKILL.md       # Implementation audit
│   │   ├── phase-implement/SKILL.md # Phase implementation
│   │   ├── strategy-scaffold/SKILL.md # Strategy generator
│   │   ├── code-review/SKILL.md     # Code review
│   │   ├── test-generate/SKILL.md   # Test generation
│   │   ├── parallel-work/SKILL.md   # Multi-agent coordination
│   │   └── context-optimizer/SKILL.md # Context management
│   └── templates/
│       ├── api_endpoint.py.template
│       ├── repository.py.template
│       ├── strategy.py.template
│       └── component.tsx.template
└── docs/
    └── AGENT_CONFIGURATION_GUIDE.md  # This file
```

### Purpose of Each File

| File | Purpose | When Loaded |
|------|---------|-------------|
| `CLAUDE.md` | Quick reference, commands, patterns | Auto on session start |
| `.cursorrules` | Development rules, standards | Auto on session start |
| `agent-config.json` | Configuration, batching, skills | Referenced as needed |
| `.mdc` files | Domain-specific rules | Based on file type being edited |
| `SKILL.md` files | Specialized workflows | When skill is invoked |

---

## Skills Reference

### Available Skills

| Skill | Command | Use When |
|-------|---------|----------|
| Gap Audit | `/gap-audit` | Check implementation vs architecture |
| Phase Implement | `/phase-implement` | Implement enhancement phase |
| Strategy Scaffold | `/strategy-scaffold` | Create new trading strategy |
| Code Review | `/code-review` | Review code for compliance |
| Test Generate | `/test-generate` | Add tests for module |
| Parallel Work | `/parallel-work` | Coordinate multi-agent work |
| Context Optimizer | `/context-optimizer` | Manage context efficiently |
| Change Tracker | `/change-tracker` | Document changes in CHANGELOG, ADRs, etc. |

### Skill Invocation

```
User: /gap-audit
Agent: [Loads skill, executes audit workflow]

User: Create a new RSI strategy
Agent: [Auto-invokes /strategy-scaffold based on trigger words]
```

---

## Context Optimization

### Tiered Loading Strategy

```
Tier 0 (Auto-loaded, ~1.5K tokens):
├── CLAUDE.md
└── .cursorrules

Tier 1 (Load based on task, ~1.5K tokens each):
├── claw-architecture.mdc (Python architecture)
├── python-backend.mdc (Python backend)
├── react-frontend.mdc (React frontend)
├── oms-trading.mdc (Trading logic)
└── strategy-development.mdc (Strategies)

Tier 2 (Load specific sections as needed):
├── docs/design/ARCHITECTURE_HLD_LLD.md
├── docs/design/OMS_ARCHITECTURE.md
└── docs/design/IMPLEMENTATION_STATUS.md

Tier 3 (Load target files only):
└── Specific code files being modified
```

### Context Budget

| Task Type | Target Budget |
|-----------|---------------|
| Quick fix | < 10K tokens |
| Standard dev | < 30K tokens |
| Architecture work | < 50K tokens |
| Full audit | < 80K tokens |

### Pruning Priority

When approaching context limit, remove in order:

1. Debug output, test results
2. Completed task summaries
3. Unrelated file contents
4. Large documentation (keep summaries)

---

## Parallel Work

### Pod-Based Isolation

Different agents can safely work on different pods simultaneously:

```
Agent A: services/backend/      (Pod 5)
Agent B: services/frontend/     (Pod 9)
Agent C: services/simulation/   (Pod 8)
Agent D: services/strategy-engine/ (Pod 6)
```

### Conflict Zones (Single-Agent Only)

```
# Never parallelize work on these files:
services/backend/src/main.py
services/backend/src/api/v1/router.py
services/frontend/src/App.tsx
infrastructure/docker/docker-compose.yml
packages/*/src/*/__init__.py
```

### Safe Parallel Paths

```
# Multiple agents can add files here:
services/backend/src/api/v1/endpoints/*.py
services/backend/src/repositories/*.py
services/frontend/src/pages/*/*.tsx
services/frontend/src/components/*/*.tsx
tests/unit/*.py
tests/integration/*.py
```

### Handoff Protocol

```markdown
## Handoff: [Feature Name]

### From: Agent A
### To: Agent B

### Completed
- file.py: Added model and validator

### Interface Contract
```python
class MyModel(BaseModel):
    field: str
```

### Next Steps
1. Create repository
2. Add API endpoint

### Tests to Verify
pytest tests/unit/test_model.py -v
```

---

## Batching Strategies

### File Operations

```python
# BAD - Sequential reads
read("file1.py")
read("file2.py")
read("file3.py")

# GOOD - Parallel reads (same directory)
read_batch(["file1.py", "file2.py", "file3.py"])
```

### Search Operations

```python
# BAD - Sequential searches
grep("pattern1", path="src/")
grep("pattern2", path="src/")

# GOOD - Parallel searches
parallel([
    grep("pattern1", path="src/"),
    grep("pattern2", path="src/"),
])
```

### Test Execution

```bash
# BAD - Sequential test runs
pytest services/backend/tests/
pytest services/frontend/tests/

# GOOD - Parallel with pytest-xdist
pytest services/backend/tests/ services/frontend/tests/ -n auto
```

### Edit Operations

```python
# BAD - Edit, validate, edit, validate
edit(file1, change1)
validate(file1)
edit(file2, change2)
validate(file2)

# GOOD - Batch related edits, then validate
edit(file1, change1)
edit(file2, change2)
validate_all([file1, file2])
```

---

## Documentation Tracking

### REQUIRED: Document All Changes

Every change to the codebase must be documented. This is non-negotiable.

### Documentation Hierarchy

```
CHANGELOG.md                           # User-facing changes (Keep a Changelog format)
docs/design/IMPLEMENTATION_STATUS.md   # Phase/feature progress tracking
docs/adr/ADR-NNN-title.md             # Architecture Decision Records
docs/enhancements/ENH-NNN-title.md    # Performance/tuning logs
docs/progress/YYYY-MM-DD-NN.md        # Session progress logs
```

### What to Document When

| Change Type | Required Documentation |
|-------------|----------------------|
| **Feature** | CHANGELOG.md, IMPLEMENTATION_STATUS.md |
| **Bug Fix** | CHANGELOG.md, IMPLEMENTATION_STATUS.md |
| **Architecture Decision** | Create ADR, CHANGELOG.md, IMPLEMENTATION_STATUS.md |
| **Performance Tuning** | Create ENH log, CHANGELOG.md, IMPLEMENTATION_STATUS.md |
| **Security Fix** | CHANGELOG.md (Security section), consider ADR |
| **Session Work** | Progress log, IMPLEMENTATION_STATUS.md if significant |

### ADR (Architecture Decision Records)

Create an ADR when:
- Choosing between competing technologies
- Changing architectural patterns
- Adding new infrastructure dependencies
- Making significant tradeoffs

Template: `docs/adr/_TEMPLATE.md`
Naming: `ADR-NNN-{kebab-case-title}.md`

### Enhancement Logs

Create an enhancement log when:
- Optimizing performance (latency, throughput)
- Improving reliability (error handling, retries)
- Tuning configurations (pool sizes, timeouts)

Template: `docs/enhancements/_TEMPLATE.md`
Naming: `ENH-NNN-{kebab-case-title}.md`

### Progress Logs

Create a progress log for:
- Multi-session work (continuity)
- Significant work sessions
- Handoffs between agents

Location: `docs/progress/YYYY-MM-DD-NN.md`

### Using the Change Tracker Skill

After completing work:
```
/change-tracker
```

This skill guides you through:
1. Identifying what documentation is needed
2. Updating CHANGELOG.md
3. Creating ADRs or enhancement logs
4. Updating IMPLEMENTATION_STATUS.md

### Commit Documentation with Code

Always include documentation updates in the same commit:
```bash
git add CHANGELOG.md docs/design/IMPLEMENTATION_STATUS.md docs/adr/* docs/enhancements/*
git commit -m "feat(backend): add bracket orders

- Added BracketOrder model and service
- Created ADR-006 for order type extension pattern

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>"
```

---

## Best Practices

### Starting a Session

1. **Check context** - Is CLAUDE.md loaded?
2. **Identify task type** - Which tier 1 rules needed?
3. **Locate target files** - Use glob/grep before reading
4. **Load minimally** - Only what's needed for current task

### During Development

1. **Follow CLAW** - Every file belongs to a layer
2. **Use templates** - `.cursor/templates/` for new files
3. **Run tests early** - Validate before completing
4. **Commit atomically** - One logical change per commit

### Multi-Agent Coordination

1. **Claim files first** - Document what you're editing
2. **Define interfaces early** - Let others start
3. **Signal completion** - Update status when done
4. **Test integration** - Verify combined work

### Context Management

1. **Summarize, don't quote** - When referencing docs
2. **Prune completed work** - Move to summary
3. **Use grep over read** - For targeted lookups
4. **Batch similar operations** - Reduce round trips

### Avoiding Common Mistakes

| Mistake | Solution |
|---------|----------|
| Importing infra in Logic layer | Check layer before adding imports |
| Creating 500+ line files | Split at 200-250 lines |
| Skipping type hints | Use template with hints included |
| Editing registry `__init__.py` | Use @register decorators instead |
| Blocking calls in async | Always use `async`/`await` |

---

## Configuration Reference

### agent-config.json Schema

```json
{
  "context": {
    "autoLoad": ["file1", "file2"],
    "lazyLoad": {
      "trigger": ["files to load"]
    }
  },
  "batching": {
    "enabled": true,
    "strategies": {
      "fileOperations": { "maxBatchSize": 10 },
      "searchOperations": { "parallel": true }
    }
  },
  "parallelWork": {
    "maxConcurrentAgents": 4,
    "conflictZones": ["file1", "file2"],
    "safeParallelPaths": ["path1/*", "path2/*"]
  },
  "skills": {
    "available": [
      { "name": "skill", "trigger": ["words"], "path": "path/to/SKILL.md" }
    ]
  }
}
```

---

## Troubleshooting

### Context Too Large

```
1. Use /context-optimizer skill
2. Remove completed task summaries
3. Summarize large docs
4. Split into sub-tasks
```

### CLAW Violation Detected

```
1. Identify the violating import
2. Check which layer the file belongs to
3. Move import to Adapter layer OR
4. Use Protocol/ABC in Logic layer
```

### Parallel Work Conflict

```
1. Check conflict zones list
2. One agent releases file
3. Other agent claims it
4. Continue with clear ownership
```

### Skill Not Found

```
1. Check skill exists in .cursor/skills/
2. Verify SKILL.md has correct frontmatter
3. Use exact skill name (e.g., /gap-audit)
```

---

## Quick Reference Card

```
┌─────────────────────────────────────────────────────────┐
│                    CHETAK AGENT CARD                    │
├─────────────────────────────────────────────────────────┤
│ CLAW Layers: Command → Logic → Adapter → Worker         │
│ Logic Layer: NO infra imports (asyncpg, redis, etc.)   │
│ Max Handler: 15 lines logic                             │
│ Max File: 300 lines                                     │
├─────────────────────────────────────────────────────────┤
│ SKILLS (8 total)                                        │
│ /gap-audit        - Check implementation status         │
│ /phase-implement  - Implement enhancement phase         │
│ /strategy-scaffold- Create new strategy                 │
│ /code-review      - Review for compliance               │
│ /test-generate    - Generate tests                      │
│ /parallel-work    - Coordinate multi-agent              │
│ /context-optimizer- Manage context efficiently          │
│ /change-tracker   - Document all changes (REQUIRED)     │
├─────────────────────────────────────────────────────────┤
│ DOCUMENTATION (REQUIRED AFTER EVERY CHANGE)             │
│ Feature/Fix  → CHANGELOG.md + IMPLEMENTATION_STATUS.md │
│ Architecture → docs/adr/ADR-NNN-title.md + CHANGELOG   │
│ Enhancement  → docs/enhancements/ENH-NNN.md + CHANGELOG│
│ Session      → docs/progress/YYYY-MM-DD-NN.md          │
├─────────────────────────────────────────────────────────┤
│ EXTENSION POINTS                                        │
│ @register_strategy("name")                              │
│ @register_indicator("name")                             │
│ @register_execution_adapter("name")                     │
│ @register_risk_check                                    │
│ @register_order_type("name")                            │
│ @register_channel("name")                               │
├─────────────────────────────────────────────────────────┤
│ COMMANDS                                                │
│ Backend:  uvicorn src.main:app --reload --port 8000    │
│ Frontend: npm run dev                                   │
│ Tests:    pytest tests/ -v                              │
│ Lint:     ruff check services/ packages/               │
└─────────────────────────────────────────────────────────┘
```
