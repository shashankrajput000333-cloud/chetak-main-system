# AI Agent Setup Guide

## Overview

This project uses **`.claude/project.json`** as the Single Source of Truth (SSOT) for all AI agent configurations, including Cursor, VS Code (Copilot), Claude Code, Gemini, and Antigravity.

## How it Works

The `.claude/project.json` file defines:
- **Project Metadata**: Name, description, repository info.
- **Architecture**: CLAW pattern (Command-Logic-Adapter-Worker) definitions.
- **Service Registry**: List of all microservices, ports, and frameworks.
- **Extension Points**: Where and how to add new Strategies, Indicators, etc.
- **Tooling**: Preferred linters, testers, and languages.

## Configuring a New Agent

When initializing a new AI agent session, the agent should be instructed to read the following files in order:

1.  **.cursorrules** (if available/auto-loaded)
2.  **.claude/project.json** (The Master Config)
3.  **CLAUDE.md** (Quick Context)

### For Custom Agents (e.g., Antigravity, Gemini)

If the agent allows custom system prompts or context loading, provide it with this instruction:

> "You are working on the Chetak Trading Platform. Your configuration and architectural guidelines are defined in `.claude/project.json`. Read this file first to understand the service structure, CLAW layering rules, and available tools."

## File Structure for Agents

- **`.claude/`**: Core configuration.
- **`.cursor/rules/`**: Detailed, domain-specific rules (e.g., `python-backend.mdc`, `react-frontend.mdc`).
- **`.vscode/`**: Editor settings (linters, formatters) ensures agents writing code adhere to project standards.

## Validation

You can ask any agent:
- "What is the architectural pattern for this project?" (Should answer: CLAW)
- "Where should I add a new trading strategy?" (Should answer: `packages/chetak-strategies/...` using `@register_strategy`)

## Workflows and Prompts

For detailed agent workflows, system prompts, and debugging protocols, see **[`docs/AGENT_WORKFLOWS.md`](docs/AGENT_WORKFLOWS.md)**.

