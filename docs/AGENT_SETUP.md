# AI Agent Setup Guide

## Overview

This project uses **`CLAUDE.md`** as the master context file for all AI agents. It is auto-loaded on session start for Claude Code, and should be the first file read by any other agent (Cursor, Copilot, Gemini, etc.).

## Context Loading Priority

When starting work, agents should read files in this order:

1. **`CLAUDE.md`** — Master context: service map, QCLAW architecture, commands, patterns, gotchas
2. **`docs/TECHNICAL_SPEC.md`** — Authoritative module-by-module reference (replaces IMPLEMENTATION_BLUEPRINT.md)
3. **`docs/DATA_FLOWS.md`** — Redis keys, Kafka topics, gRPC, DB schema, order/tick flow traces
4. **`docs/design/IMPLEMENTATION_STATUS.md`** — Current implementation status
5. **`services/<service>/README.md`** — Service-specific agent landing page
6. **`docs/AGENT_WORKFLOWS.md`** — Agent roles, workflows, debugging protocols

## Key Files for Agents

| File | Purpose |
|------|---------|
| `CLAUDE.md` | Master context (auto-loaded) |
| `docs/TECHNICAL_SPEC.md` | Module reference for all 7 services + 11 packages |
| `docs/DATA_FLOWS.md` | Inter-service communication reference |
| `services/*/README.md` | Per-service architecture, modules, patterns |
| `.claude/agents/*.md` | Specialized review agents (security, trading, performance, etc.) |
| `.claude/skills/*/SKILL.md` | Available agent skills |
| `.claude/settings.json` | Hooks, deny rules, permissions |

## Architecture Quick Reference

- **Pattern**: QCLAW (Quantitative Command-Logic-Adapter-Worker)
- **Critical Rule**: Q-Logic layer must have ZERO infrastructure imports
- **Services**: 10 pods with cavalry codenames (forge, brain, scout, rider, guru, arena, visor, etc.)
- **Packages**: 11 shared packages in `packages/` directory
- **Registry Pattern**: `@register_strategy`, `@register_indicator`, `@register_execution_adapter`, `@register_risk_check`

## Validation

Ask any agent:
- "What is the architectural pattern?" → **QCLAW**
- "Where to add a new strategy?" → `packages/chetak-strategies/builtin/` using `@register_strategy`
- "Where to add a new broker?" → `services/backend/src/oms/execution/adapters/` using `@register_execution_adapter`

## Workflows

For detailed agent workflows, see **[`docs/AGENT_WORKFLOWS.md`](AGENT_WORKFLOWS.md)**.
