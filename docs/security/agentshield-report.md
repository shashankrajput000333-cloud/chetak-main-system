# AgentShield Security Report

**Date:** 2026-02-17T10:24:13.690Z
**Target:** C:\Users\shash\Documents\Algo\shashank-active-algo-24feb\shashank-algo-3-cursor\chetak-main-system
**Grade:** B (75/100)

## Summary

| Metric | Value |
|--------|-------|
| Files scanned | 7 |
| Total findings | 5 |
| Critical | 0 |
| High | 0 |
| Medium | 5 |
| Low | 0 |
| Info | 0 |
| Auto-fixable | 0 |

## Score Breakdown

| Category | Score |
|----------|-------|
| Secrets | 100/100 |
| Permissions | 75/100 |
| Hooks | 100/100 |
| MCP Servers | 100/100 |
| Agents | 100/100 |

## Findings

### 🔵 Missing deny rule: Recursive force delete

- **Severity:** medium
- **Category:** permissions
- **File:** `.claude\settings.json`
- **Description:** The deny list does not block "rm -rf". Consider adding it to prevent recursive force delete.

### 🔵 Missing deny rule: Privilege escalation

- **Severity:** medium
- **Category:** permissions
- **File:** `.claude\settings.json`
- **Description:** The deny list does not block "sudo". Consider adding it to prevent privilege escalation.

### 🔵 Missing deny rule: SSH connections from agent

- **Severity:** medium
- **Category:** permissions
- **File:** `.claude\settings.json`
- **Description:** The deny list does not block "ssh". Consider adding it to prevent ssh connections from agent.

### 🔵 Missing deny rule: Writing to device files

- **Severity:** medium
- **Category:** permissions
- **File:** `.claude\settings.json`
- **Description:** The deny list does not block "> /dev/". Consider adding it to prevent writing to device files.

### 🔵 No PreToolUse security hooks configured

- **Severity:** medium
- **Category:** misconfiguration
- **File:** `.claude\settings.json`
- **Description:** No PreToolUse hooks are defined. These hooks can catch dangerous operations before they run, providing an essential security layer.
- **Fix:** Add PreToolUse hooks for security-sensitive operations

