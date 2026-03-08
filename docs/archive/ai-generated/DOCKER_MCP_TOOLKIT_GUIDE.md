> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Docker MCP Toolkit Guide for Agents

This guide explains how to use the Docker MCP Toolkit integrated with this project for building, testing, and managing the HFT Trading Platform.

## Overview

The Docker MCP Toolkit provides **130+ tools** accessible via the `user-MCP_DOCKER` server. These tools run in containerized environments, providing:
- Secure, isolated execution
- OAuth authentication for GitHub
- Unified access to multiple services (GitHub, Grafana, Prometheus, Loki, etc.)

## Quick Reference

### Server Information
- **Server ID**: `user-MCP_DOCKER`
- **Server Name**: `MCP_DOCKER`
- **Type**: Docker MCP Gateway

### How to Call MCP Tools

Use the `CallMcpTool` function with:
```json
{
  "server": "user-MCP_DOCKER",
  "toolName": "<tool_name>",
  "arguments": { ... }
}
```

## Tool Categories

### 1. GitHub Operations (34 tools)

#### Code Search
```json
// Search for code patterns
{
  "server": "user-MCP_DOCKER",
  "toolName": "search_code",
  "arguments": {
    "query": "HFT trading algorithm language:python repo:shashank-rajput/advance-trading-app-cursor"
  }
}
```

#### Pull Request Management
```json
// Create a PR
{
  "server": "user-MCP_DOCKER",
  "toolName": "create_pull_request",
  "arguments": {
    "owner": "shashank-rajput",
    "repo": "advance-trading-app-cursor",
    "title": "feat(TASK-123): Add new feature",
    "head": "feature/TASK-123-new-feature",
    "base": "main",
    "body": "## Summary\n- Added new feature\n\n## Test Plan\n- Unit tests added"
  }
}

// List open PRs
{
  "server": "user-MCP_DOCKER",
  "toolName": "list_pull_requests",
  "arguments": {
    "owner": "shashank-rajput",
    "repo": "advance-trading-app-cursor",
    "state": "open"
  }
}

// Merge a PR
{
  "server": "user-MCP_DOCKER",
  "toolName": "merge_pull_request",
  "arguments": {
    "owner": "shashank-rajput",
    "repo": "advance-trading-app-cursor",
    "pullNumber": 123
  }
}
```

#### Issue Management
```json
// Search issues
{
  "server": "user-MCP_DOCKER",
  "toolName": "search_issues",
  "arguments": {
    "query": "is:open label:bug repo:shashank-rajput/advance-trading-app-cursor"
  }
}

// Create issue comment
{
  "server": "user-MCP_DOCKER",
  "toolName": "add_issue_comment",
  "arguments": {
    "owner": "shashank-rajput",
    "repo": "advance-trading-app-cursor",
    "issueNumber": 45,
    "body": "This has been fixed in PR #123"
  }
}
```

#### Code Review
```json
// Request Copilot review
{
  "server": "user-MCP_DOCKER",
  "toolName": "request_copilot_review",
  "arguments": {
    "owner": "shashank-rajput",
    "repo": "advance-trading-app-cursor",
    "pullNumber": 123
  }
}

// Add review comment
{
  "server": "user-MCP_DOCKER",
  "toolName": "pull_request_review_write",
  "arguments": {
    "owner": "shashank-rajput",
    "repo": "advance-trading-app-cursor",
    "pullNumber": 123,
    "body": "LGTM! Great implementation.",
    "event": "APPROVE"
  }
}
```

### 2. Monitoring - Prometheus (5 tools)

```json
// Query application metrics
{
  "server": "user-MCP_DOCKER",
  "toolName": "query_prometheus",
  "arguments": {
    "datasourceUid": "prometheus",
    "expr": "rate(http_requests_total{service=\"hft-backend\"}[5m])",
    "startTime": "now-1h",
    "queryType": "range",
    "stepSeconds": 60
  }
}

// List available metrics
{
  "server": "user-MCP_DOCKER",
  "toolName": "list_prometheus_metric_names",
  "arguments": {
    "datasourceUid": "prometheus"
  }
}

// Get metric labels
{
  "server": "user-MCP_DOCKER",
  "toolName": "list_prometheus_label_values",
  "arguments": {
    "datasourceUid": "prometheus",
    "labelName": "service"
  }
}
```

### 3. Monitoring - Grafana Dashboards (24 tools)

```json
// Search dashboards
{
  "server": "user-MCP_DOCKER",
  "toolName": "search_dashboards",
  "arguments": {
    "query": "trading"
  }
}

// Get dashboard details
{
  "server": "user-MCP_DOCKER",
  "toolName": "get_dashboard_by_uid",
  "arguments": {
    "uid": "trading-dashboard-uid"
  }
}

// Create annotation (mark events on dashboards)
{
  "server": "user-MCP_DOCKER",
  "toolName": "create_annotation",
  "arguments": {
    "dashboardUid": "trading-dashboard-uid",
    "time": "2025-01-24T10:00:00Z",
    "text": "Deployment v1.2.0",
    "tags": ["deployment", "release"]
  }
}

// Manage alerts
{
  "server": "user-MCP_DOCKER",
  "toolName": "list_alert_rules",
  "arguments": {}
}
```

### 4. Monitoring - Loki Logs (6 tools)

```json
// Query application logs
{
  "server": "user-MCP_DOCKER",
  "toolName": "query_loki_logs",
  "arguments": {
    "datasourceUid": "loki",
    "query": "{service=\"hft-backend\"} |= \"error\"",
    "startTime": "now-1h",
    "endTime": "now",
    "limit": 100
  }
}

// Find error patterns
{
  "server": "user-MCP_DOCKER",
  "toolName": "find_error_pattern_logs",
  "arguments": {
    "datasourceUid": "loki",
    "service": "hft-backend",
    "timeRange": "1h"
  }
}

// Find slow requests
{
  "server": "user-MCP_DOCKER",
  "toolName": "find_slow_requests",
  "arguments": {
    "datasourceUid": "loki",
    "service": "hft-backend",
    "thresholdMs": 500
  }
}
```

### 5. Incident Management & On-Call (9 tools)

```json
// Create incident
{
  "server": "user-MCP_DOCKER",
  "toolName": "create_incident",
  "arguments": {
    "title": "High latency in order execution",
    "severity": "high",
    "labels": ["trading", "performance"]
  }
}

// Check who's on-call
{
  "server": "user-MCP_DOCKER",
  "toolName": "get_current_oncall_users",
  "arguments": {
    "scheduleId": "primary-oncall"
  }
}
```

### 6. Pyroscope Profiling (4 tools)

```json
// Fetch CPU profile
{
  "server": "user-MCP_DOCKER",
  "toolName": "fetch_pyroscope_profile",
  "arguments": {
    "datasourceUid": "pyroscope",
    "query": "{service=\"hft-backend\"}",
    "profileType": "cpu",
    "startTime": "now-15m",
    "endTime": "now"
  }
}

// List profile types
{
  "server": "user-MCP_DOCKER",
  "toolName": "list_pyroscope_profile_types",
  "arguments": {
    "datasourceUid": "pyroscope"
  }
}
```

### 7. File Operations (9 tools)

```json
// Read multiple files
{
  "server": "user-MCP_DOCKER",
  "toolName": "read_multiple_files",
  "arguments": {
    "paths": ["backend/app/main.py", "frontend/src/App.tsx"]
  }
}

// Write file
{
  "server": "user-MCP_DOCKER",
  "toolName": "write_file",
  "arguments": {
    "path": "output/report.txt",
    "content": "Report content here..."
  }
}

// Generate PDF report
{
  "server": "user-MCP_DOCKER",
  "toolName": "write_pdf",
  "arguments": {
    "path": "output/trading-report.pdf",
    "content": "# Trading Report\n\n## Summary\n..."
  }
}
```

### 8. Process Management (6 tools)

```json
// Start a process
{
  "server": "user-MCP_DOCKER",
  "toolName": "start_process",
  "arguments": {
    "command": "npm",
    "args": ["run", "test"],
    "cwd": "frontend"
  }
}

// List running processes
{
  "server": "user-MCP_DOCKER",
  "toolName": "list_processes",
  "arguments": {}
}

// Kill a process
{
  "server": "user-MCP_DOCKER",
  "toolName": "kill_process",
  "arguments": {
    "pid": 12345
  }
}
```

### 9. Web Search & Research (13 tools)

```json
// Web search
{
  "server": "user-MCP_DOCKER",
  "toolName": "brave_web_search",
  "arguments": {
    "query": "FastAPI WebSocket best practices 2025"
  }
}

// Research with AI
{
  "server": "user-MCP_DOCKER",
  "toolName": "perplexity_research",
  "arguments": {
    "query": "Best practices for HFT order book management in Python"
  }
}

// Ask specific questions
{
  "server": "user-MCP_DOCKER",
  "toolName": "perplexity_ask",
  "arguments": {
    "query": "How to optimize WebSocket message handling for high-frequency updates?"
  }
}
```

## Common Workflows

### 1. Create Feature PR Workflow

```python
# Step 1: Check for existing PRs
search_pull_requests(query="is:open head:feature/TASK-123")

# Step 2: Create PR
create_pull_request(
    owner="shashank-rajput",
    repo="advance-trading-app-cursor",
    title="feat(TASK-123): Implement new trading strategy",
    head="feature/TASK-123-strategy",
    base="main",
    body="## Summary\n- Implemented momentum strategy\n\n## Test Plan\n- Unit tests\n- Integration tests"
)

# Step 3: Request review
request_copilot_review(
    owner="shashank-rajput",
    repo="advance-trading-app-cursor",
    pullNumber=<new_pr_number>
)
```

### 2. Debug Production Issue Workflow

```python
# Step 1: Check recent logs for errors
query_loki_logs(
    datasourceUid="loki",
    query='{service="hft-backend"} |= "error"',
    startTime="now-1h"
)

# Step 2: Find slow requests
find_slow_requests(
    datasourceUid="loki",
    service="hft-backend",
    thresholdMs=500
)

# Step 3: Check metrics
query_prometheus(
    datasourceUid="prometheus",
    expr='rate(http_request_duration_seconds_sum{service="hft-backend"}[5m])',
    startTime="now-1h",
    queryType="range"
)

# Step 4: Create incident if needed
create_incident(
    title="High latency detected in order execution",
    severity="high"
)
```

### 3. Monitor Trading Performance Workflow

```python
# Step 1: Get trading dashboard
search_dashboards(query="trading")

# Step 2: Query key metrics
query_prometheus(
    datasourceUid="prometheus",
    expr="hft_orders_total",
    startTime="now-24h",
    queryType="range"
)

# Step 3: Add deployment annotation
create_annotation(
    dashboardUid="trading-dashboard",
    text="Strategy update deployed",
    tags=["deployment"]
)
```

## Best Practices

### 1. Always Check Before Creating
- Use `search_issues` before creating new issues
- Use `search_pull_requests` before creating PRs
- Use `list_branches` to check branch existence

### 2. Use Pagination for Large Results
- Set `perPage` (max 100) and `page` for GitHub queries
- Use `limit` for Loki log queries

### 3. Proper Error Handling
- Check tool responses for errors
- Use appropriate retry logic for transient failures

### 4. Repository Context
For this project, always use:
- **owner**: `shashank-rajput`
- **repo**: `advance-trading-app-cursor`

## Troubleshooting

### Docker MCP Not Responding
1. Check Docker Desktop is running
2. Verify MCP Toolkit is enabled in Docker Desktop settings
3. Check the Clients tab shows Cursor as connected

### Authentication Issues
1. Re-authenticate: `docker mcp oauth authorize github`
2. Check token expiration in Docker Desktop MCP Toolkit settings

### Tool Not Found
1. Verify tool name in MCP tool descriptors
2. Check server connection status

## Additional Resources

- [Docker MCP Toolkit Documentation](https://docs.docker.com/ai/mcp-catalog-and-toolkit/)
- [GitHub MCP Server Tools](https://github.com/github/github-mcp-server)
- [Grafana MCP Integration](https://docs.docker.com/ai/mcp-catalog-and-toolkit/catalog/)
