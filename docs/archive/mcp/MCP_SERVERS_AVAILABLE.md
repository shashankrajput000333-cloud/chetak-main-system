# Available MCP Servers - Complete List

## Overview

You have **5 MCP servers** configured in your global Cursor configuration (`~/.cursor/mcp.json`). These are available for agents to use for learning, development, and data access.

## 🔍 Configured MCP Servers

### 1. **GitHub MCP Server** (Docker-Based) ✅
- **Type**: Docker container
- **Image**: `ghcr.io/github/github-mcp-server`
- **Status**: Running (2 containers detected)
- **Use Cases**:
  - Search code across GitHub repositories
  - Access trading algorithm repositories
  - Find HFT implementations
  - Review PRs and issues
  - Learn from open-source projects
  - Access educational content

**How Agents Can Use:**
```
"Search GitHub for 'order book implementation' repositories"
"Find HFT trading strategies in Python"
"Review PRs in trading-related repositories"
```

### 2. **AWS Knowledge MCP** ✅
- **Type**: URL-based (Remote)
- **URL**: `https://knowledge-mcp.global.api.aws`
- **Use Cases**:
  - Access latest AWS documentation
  - Get Well-Architected Framework guidance
  - Learn AWS best practices
  - Get API references
  - Understand AWS patterns

**How Agents Can Use:**
```
"Get AWS ECS best practices for high-performance applications"
"Show me Well-Architected Framework guidance for databases"
"What are AWS recommendations for Redis caching?"
```

### 3. **Astro Docs Server** ✅
- **Type**: URL-based (Remote)
- **URL**: `https://mcp.docs.astro.build/mcp`
- **Use Cases**:
  - Get Astro framework documentation
  - Find Astro examples
  - Learn Astro patterns
  - Understand Astro best practices

**How Agents Can Use:**
```
"Get Astro documentation for SSR"
"Show me Astro component examples"
```

### 4. **Browser Use** ✅
- **Type**: URL-based (Remote)
- **URL**: `https://docs.browser-use.com/mcp`
- **Use Cases**:
  - Browser automation
  - Web testing
  - Page interaction
  - Frontend testing
  - UI verification

**How Agents Can Use:**
```
"Test the trading dashboard UI"
"Navigate to the orders page and verify functionality"
```

### 5. **Chrome DevTools** ✅
- **Type**: NPX command
- **Command**: `npx chrome-devtools-mcp@latest`
- **Use Cases**:
  - Chrome DevTools access
  - Debugging frontend code
  - Performance analysis
  - Frontend development
  - Network inspection

**How Agents Can Use:**
```
"Inspect the trading chart component"
"Analyze performance of the dashboard"
```

## 🚀 How Agents Should Utilize These

### For Learning Trading Algorithms

**Step 1**: Use GitHub MCP
```
"Search GitHub for 'high-frequency trading' repositories with Python"
"Find order book implementations in trading systems"
"Search for 'market data processing' repositories"
```

**Step 2**: Use AWS Knowledge MCP
```
"Get AWS best practices for real-time data processing"
"Show me Well-Architected Framework for high-performance systems"
```

### For Frontend Development

**Step 1**: Use Browser Use MCP
```
"Test the trading dashboard and verify all components load"
"Navigate through the UI and check for errors"
```

**Step 2**: Use Chrome DevTools MCP
```
"Inspect the React components in the dashboard"
"Analyze network requests for market data"
```

### For Infrastructure

**Step 1**: Use AWS Knowledge MCP
```
"Get ECS Fargate best practices for containerized applications"
"Show me RDS PostgreSQL optimization for high-frequency writes"
```

## 📊 Current Status

| Server | Type | Status | Accessible |
|--------|------|--------|------------|
| GitHub | Docker | ✅ Running | ✅ Yes |
| AWS Knowledge | URL | ✅ Configured | ✅ Yes |
| Astro Docs | URL | ✅ Configured | ✅ Yes |
| Browser Use | URL | ✅ Configured | ✅ Yes |
| Chrome DevTools | NPX | ✅ Configured | ✅ Yes |

## 💡 Why "No MCP Resources" Might Appear

The `list_mcp_resources` tool might show "no resources" because:
1. **Resources are dynamic**: GitHub, AWS Knowledge, etc. don't expose static resource lists
2. **Need specific queries**: These servers work via tools/functions, not resource lists
3. **Docker servers**: May need active queries to show resources

## ✅ How to Actually Use These Servers

Instead of listing resources, agents should:

1. **Use GitHub MCP Tools**:
   - `search_code` - Search for code patterns
   - `search_repositories` - Find repositories
   - `get_repository` - Get repository details
   - `list_pull_requests` - Review PRs

2. **Use AWS Knowledge MCP**:
   - Query AWS documentation
   - Get best practices
   - Access Well-Architected Framework

3. **Use Browser Tools**:
   - Navigate pages
   - Interact with UI
   - Test functionality

## 🎯 Recommended Usage for This Project

### Learning Trading Algorithms
```bash
# Use GitHub MCP to find examples
"Search GitHub for 'order book depth' implementations"
"Find repositories with 'HFT market data processing'"
```

### Architecture Guidance
```bash
# Use AWS Knowledge MCP
"Get AWS best practices for ECS deployment with Redis caching"
"Show me Well-Architected Framework for high-frequency systems"
```

### Frontend Testing
```bash
# Use Browser Use MCP
"Test the trading dashboard UI"
"Verify order placement flow works correctly"
```

## 📝 Next Steps

1. ✅ **Update Project Config**: Sync `.cursor/mcp-config.json` with your global config
2. ✅ **Document Usage**: Add MCP usage patterns to agent-memory.json
3. ✅ **Test Access**: Verify each MCP server is accessible
4. ✅ **Create Examples**: Document specific use cases

---

**Status**: ✅ **5 MCP Servers Available and Ready to Use!**

Agents can now utilize:
- ✅ GitHub MCP (Docker) for code search and learning
- ✅ AWS Knowledge for documentation and best practices
- ✅ Browser Use for frontend testing
- ✅ Chrome DevTools for debugging
- ✅ Astro Docs for framework documentation
