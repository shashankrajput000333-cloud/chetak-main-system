# Claude Plugin Environment Setup Guide

## Overview
This guide explains how to configure your development environment for Claude plugins to work effectively with AI agents.

---

## 📁 Configuration Files Created

### 1. `.claude/project.json`
**Purpose**: Main project configuration for Claude plugins

**Contains**:
- Project metadata and architecture (CLAW pattern)
- Service definitions (6 microservices)
- Extension points (strategies, indicators, adapters, etc.)
- Plugin-specific configurations
- AI assistance preferences

### 2. `.claude/mcp-config.json`
**Purpose**: Model Context Protocol (MCP) server configuration

**Servers Configured**:
- **GitHub**: Code search, PR creation, issue management
- **Filesystem**: Project file access
- **Memory**: Conversation context persistence

### 3. `.claude/settings.json` (Already exists)
**Purpose**: Enabled plugins list

**Active Plugins** (19):
- claude-code-setup
- code-review
- feature-dev
- github
- security-guidance
- And 14 more...

### 4. `.claude/settings.local.json` (Already exists)
**Purpose**: Local permissions and bash command whitelist

---

## 🔧 Setup Instructions

### Step 1: Install Claude Desktop
```bash
# Download from https://claude.ai/download
# Install Claude Desktop application
```

### Step 2: Configure MCP Servers

#### Option A: Using Claude Desktop Settings
1. Open Claude Desktop
2. Go to Settings → Developer → MCP Servers
3. Add the configuration from `.claude/mcp-config.json`

#### Option B: Manual Configuration
Edit `%APPDATA%\Claude\claude_desktop_config.json`:
```json
{
  "mcpServers": {
    "github": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-github"],
      "env": {
        "GITHUB_PERSONAL_ACCESS_TOKEN": "your_token_here"
      }
    },
    "filesystem": {
      "command": "npx",
      "args": [
        "-y",
        "@modelcontextprotocol/server-filesystem",
        "C:\\Users\\shash\\Documents\\Algo\\shashank-active-algo-24feb\\shashank-algo-3-cursor\\chetak-main-system"
      ]
    }
  }
}
```

### Step 3: Set Environment Variables

Add to your `.env` file:
```bash
# GitHub Integration
GITHUB_TOKEN=your_github_personal_access_token

# Project Root (for filesystem MCP server)
PROJECT_ROOT=C:\Users\shash\Documents\Algo\shashank-active-algo-24feb\shashank-algo-3-cursor\chetak-main-system
```

### Step 4: Get GitHub Personal Access Token
1. Go to https://github.com/settings/tokens
2. Generate new token (classic)
3. Select scopes:
   - `repo` (Full control of private repositories)
   - `read:org` (Read org and team membership)
   - `workflow` (Update GitHub Action workflows)
4. Copy token and add to `.env`

---

## 🎯 Plugin Capabilities

### GitHub Plugin
**What it does**:
- Search code across repository
- Create pull requests
- List and manage issues
- Read repository metadata

**Usage**:
```
Agent: "Search for all @register_strategy decorators"
Agent: "Create a PR for the new RSI strategy"
Agent: "List open issues related to OMS"
```

### Code Review Plugin
**What it does**:
- Automated CLAW compliance checks
- Type hint validation
- Async/await pattern verification
- File size limit enforcement

**Configuration** (in `.claude/project.json`):
```json
"code-review": {
  "rules": [
    "Check CLAW layer compliance",
    "Verify type hints",
    "Check async/await usage",
    "Validate max file/function lines"
  ]
}
```

### Feature Dev Plugin
**What it does**:
- Task tracking integration
- Automatic documentation generation
- Test requirement enforcement

**Workflow**:
1. Agent creates implementation plan
2. Tracks progress in task.md
3. Auto-generates documentation
4. Ensures tests are written

### Greptile Plugin
**What it does**:
- Advanced code search
- Semantic code understanding
- Cross-reference detection

**Configuration**:
```json
"greptile": {
  "searchPaths": ["services/", "packages/"],
  "excludePaths": ["**/__pycache__", "**/node_modules"]
}
```

### Security Guidance Plugin
**What it does**:
- Scans for security vulnerabilities
- Checks sensitive data exposure
- Validates authentication/authorization

**Critical Paths** (extra scrutiny):
- `services/backend/src/oms/`
- `services/backend/src/api/v1/endpoints/auth.py`
- Broker integration endpoints

### Playwright Plugin
**What it does**:
- Browser automation and end-to-end testing
- Automated UI testing for React frontend
- Visual regression testing

**Usage**:
```
"Use Playwright to test the order placement flow"
"Navigate to the trading dashboard and take a screenshot"
"Fill the login form and verify authentication works"
"Test the strategy configuration UI end-to-end"
```

**Configuration**:
- Test path: `services/frontend/tests/e2e/`
- Browser: Chromium (headless)
- Screenshots and video recording on failure

### TypeScript LSP Plugin
**What it does**:
- Real-time TypeScript type checking
- Go-to-definition navigation
- Intelligent autocomplete
- Error diagnostics

**Usage**:
- Automatic type error detection while coding
- "Check for TypeScript errors in App.tsx"
- "Navigate to the definition of OrderService"
- Type-safe refactoring suggestions

**Configuration**:
- Strict mode enabled
- Project path: `services/frontend`
- Auto-import enabled

### Superpowers Plugin
**What it does**:
- Senior developer workflows
- Test-Driven Development (TDD)
- Systematic debugging
- Structured planning

**Usage**:
```
"Use TDD to implement the new RSI indicator"
"Debug the order execution failure systematically"
"Create a structured plan for the bracket order feature"
```

**Configuration**:
- Features: TDD, debugging, planning
- Test framework: pytest (for Python)

---

## 🤖 AI Agent Development Workflow

### 1. Planning Phase (Opus)
```
User: "Add support for Zerodha bracket orders"

Agent (using plugins):
1. GitHub plugin: Search existing order types
2. Greptile: Find similar implementations
3. Feature-dev: Create implementation plan
4. Code-review: Check architecture compliance
```

### 2. Implementation Phase (Sonnet)
```
Agent (using plugins):
1. Feature-dev: Track progress in task.md
2. Code-review: Validate CLAW layers
3. GitHub: Create feature branch
4. Security-guidance: Check for vulnerabilities
```

### 3. Verification Phase (Sonnet)
```
Agent (using plugins):
1. Code-review: Final compliance check
2. GitHub: Create pull request
3. Feature-dev: Update documentation
4. Commit-commands: Format commit message
```

---

## 📊 Plugin Usage Examples

### Example 1: Search for Extension Points
```
Agent: "Find all @register_strategy decorators"

GitHub plugin searches:
- packages/chetak-strategies/src/chetak_strategies/builtin/
- Returns: mean_reversion.py, momentum_intraday.py, ml_signal.py
```

### Example 2: CLAW Compliance Check
```
Agent: "Review order_service.py for CLAW violations"

Code-review plugin checks:
- ✅ No infrastructure imports in Logic layer
- ✅ Type hints present
- ✅ Async functions used
- ❌ File exceeds 300 lines (warning)
```

### Example 3: Create Feature PR
```
Agent: "Create PR for new RSI strategy"

GitHub plugin:
1. Creates branch: feature/rsi-strategy
2. Commits changes with co-author
3. Creates PR with template
4. Links related issues
```

---

## 🔍 Verification

### Test Plugin Configuration
```bash
# In Claude Desktop, try:
"List all Python files in services/backend/src/oms/"
"Search for @register_execution_adapter in the codebase"
"Show me the CLAW architecture rules"
```

### Expected Results
- ✅ Filesystem MCP server provides file access
- ✅ GitHub plugin searches code
- ✅ Code-review plugin validates architecture
- ✅ Feature-dev plugin tracks tasks

---

## 🚨 Troubleshooting

### Issue: GitHub plugin not working
**Solution**:
1. Check `GITHUB_TOKEN` in `.env`
2. Verify token has correct scopes
3. Restart Claude Desktop

### Issue: Filesystem access denied
**Solution**:
1. Check path in `mcp-config.json` is correct
2. Ensure Claude Desktop has file system permissions
3. Try absolute path instead of relative

### Issue: Plugins not loading
**Solution**:
1. Check `.claude/settings.json` syntax
2. Restart Claude Desktop
3. Check Claude Desktop logs: `%APPDATA%\Claude\logs\`

---

## 📚 Additional Resources

- **Claude MCP Documentation**: https://modelcontextprotocol.io/
- **GitHub MCP Server**: https://github.com/modelcontextprotocol/servers/tree/main/src/github
- **Project Configuration**: `.claude/project.json`
- **Plugin Settings**: `.claude/settings.json`

---

## ✅ Setup Checklist

- [ ] Claude Desktop installed
- [ ] MCP servers configured
- [ ] GitHub token added to `.env`
- [ ] `.claude/project.json` reviewed
- [ ] Plugins tested with sample queries
- [ ] Agent workflows verified

---

**Next Steps**: Try asking Claude to search your codebase or create a feature implementation plan!
