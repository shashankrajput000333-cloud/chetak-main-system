> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# MCP Server Usage Guide for Agents

## ⚠️ Important Note

**Why "No MCP Resources" Appears:**
- MCP servers like GitHub, AWS Knowledge, etc. don't expose static "resource lists"
- They work through **tools/functions** that agents call when needed
- The `list_mcp_resources` tool shows resources, but these servers work differently
- **The servers ARE available** - agents just need to use the right tools

## ✅ Available MCP Servers

### 1. GitHub MCP (Docker) ✅ RUNNING
- **Status**: 2 containers running
- **How to Use**: Ask agent to search GitHub, find repositories, review PRs
- **Example**: "Search GitHub for HFT order book implementations"

### 2. AWS Knowledge MCP ✅ CONFIGURED
- **Status**: URL-based, always available
- **How to Use**: Ask agent to get AWS documentation or best practices
- **Example**: "Get AWS ECS best practices for high-performance apps"

### 3. Browser Use MCP ✅ CONFIGURED
- **Status**: URL-based, always available
- **How to Use**: Ask agent to test UI, navigate pages, interact with frontend
- **Example**: "Test the trading dashboard UI"

### 4. Chrome DevTools MCP ✅ CONFIGURED
- **Status**: NPX command, available when needed
- **How to Use**: Ask agent to debug, analyze performance, inspect components
- **Example**: "Inspect the trading chart component"

### 5. Astro Docs MCP ✅ CONFIGURED
- **Status**: URL-based, always available
- **How to Use**: Ask agent to get Astro documentation
- **Example**: "Get Astro SSR documentation"

## 🎯 How Agents Should Use MCP Servers

### For Learning
```
"Use GitHub MCP to search for 'order book implementation' repositories"
"Get AWS Knowledge MCP documentation for Redis caching best practices"
```

### For Development
```
"Use Browser Use MCP to test the trading dashboard"
"Use Chrome DevTools MCP to inspect the order panel component"
```

### For Infrastructure
```
"Use AWS Knowledge MCP to get ECS deployment best practices"
"Get Well-Architected Framework guidance for databases"
```

## 📋 Agent Instructions

When working on this project, agents should:

1. **Use GitHub MCP** when:
   - Need to find similar implementations
   - Want to learn from other projects
   - Need code examples
   - Reviewing best practices

2. **Use AWS Knowledge MCP** when:
   - Need AWS documentation
   - Want best practices
   - Need architecture guidance
   - Deploying to AWS

3. **Use Browser Use MCP** when:
   - Testing frontend
   - Verifying UI functionality
   - Debugging UI issues

4. **Use Chrome DevTools MCP** when:
   - Debugging frontend code
   - Analyzing performance
   - Inspecting components

## ✅ Verification

All MCP servers are configured in:
- **Global Config**: `C:\Users\shash\.cursor\mcp.json`
- **Project Config**: `.cursor/mcp-config.json` (documentation)

**Status**: ✅ **All 5 MCP servers are available and ready to use!**
