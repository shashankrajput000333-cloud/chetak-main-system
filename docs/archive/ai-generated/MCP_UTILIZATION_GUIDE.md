> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# MCP Server Utilization Guide

## Overview

You have multiple MCP (Model Context Protocol) servers configured, including Docker-based servers. This guide explains how agents can utilize them for learning, data access, and development.

## 🔍 Currently Detected MCP Servers

### Docker-Based Servers
1. **GitHub MCP Server** (Running in Docker)
   - Containers: `thirsty_chatelet`, `loving_cohen`
   - Image: `ghcr.io/github/github-mcp-server`
   - Status: ✅ Running
   - Use Cases:
     - Search code across repositories
     - Create/manage pull requests
     - Access GitHub issues and discussions
     - Review code and PRs
     - Access learning repositories

### AWS MCP Servers (Configured)
1. **AWS MCP** (`aws-mcp`)
   - AWS API access
   - Resource querying
   - Infrastructure management

2. **AWS Knowledge** (`aws-knowledge`)
   - Latest AWS documentation
   - API references
   - Well-Architected Framework
   - **Perfect for learning AWS best practices**

3. **AWS IaC** (`aws-iac`)
   - CloudFormation documentation
   - CDK examples
   - Infrastructure templates

4. **AWS ECS** (`aws-ecs`)
   - ECS task definitions
   - Container deployment
   - Service management

5. **AWS CloudWatch** (`aws-cloudwatch`)
   - Metrics and alarms
   - Log analysis
   - Monitoring

### Other Configured Servers
- **Context7** - Library documentation and code examples
- **Browser Extension** - Frontend testing and UI interaction

## 🚀 How Agents Can Utilize These MCP Servers

### 1. GitHub MCP (Docker-Based)

**For Learning:**
- Access trading algorithm repositories
- Study HFT implementations
- Review best practices from open-source projects
- Learn from similar codebases

**For Development:**
- Search for code patterns
- Find similar implementations
- Review PRs for best practices
- Access documentation from other projects

**Example Usage:**
```
"Search GitHub for HFT order book implementations"
"Find repositories with similar trading strategies"
"Review PRs in trading-related repositories"
```

### 2. AWS Knowledge MCP

**For Learning:**
- Access latest AWS documentation
- Learn AWS best practices
- Understand Well-Architected Framework
- Get API references

**Example Usage:**
```
"Get AWS ECS best practices for high-performance applications"
"Show me Well-Architected Framework guidance for databases"
"What are AWS recommendations for Redis caching?"
```

### 3. Context7 MCP

**For Learning:**
- Get library documentation (FastAPI, React, etc.)
- Find code examples
- Understand API usage
- Learn new libraries

**Example Usage:**
```
"Get FastAPI async best practices"
"Show me React Query examples for real-time data"
"Find TradingView Lightweight Charts documentation"
```

### 4. AWS IaC MCP

**For Learning:**
- CloudFormation templates
- CDK examples
- Infrastructure patterns
- Deployment configurations

**Example Usage:**
```
"Generate CloudFormation template for ECS with RDS"
"Show me CDK examples for containerized applications"
"Create infrastructure template for trading platform"
```

## 📊 Accessing Docker-Based MCP Servers

### GitHub MCP Server (Docker)

The GitHub MCP server is configured to run via Docker:
```json
{
  "github": {
    "command": "docker run -i --rm -e GITHUB_PERSONAL_ACCESS_TOKEN ghcr.io/github/github-mcp-server"
  }
}
```

**Current Status:**
- ✅ 2 containers running (`thirsty_chatelet`, `loving_cohen`)
- ✅ Image: `ghcr.io/github/github-mcp-server`
- ✅ Status: Up and running

**How Agents Can Use:**
1. **Code Search**: Search across GitHub repositories
2. **Learning**: Access educational repositories
3. **Best Practices**: Review code from similar projects
4. **Documentation**: Access README files and docs

## 🎯 Recommended Usage Patterns

### For Learning
1. **Use GitHub MCP** to:
   - Search for HFT/trading algorithm repositories
   - Study order book implementations
   - Learn from similar projects
   - Access educational content

2. **Use AWS Knowledge MCP** to:
   - Learn AWS best practices
   - Understand architecture patterns
   - Get deployment guidance

3. **Use Context7 MCP** to:
   - Get library documentation
   - Find code examples
   - Learn new frameworks

### For Development
1. **Use GitHub MCP** to:
   - Find similar code patterns
   - Review PRs for best practices
   - Search for solutions to problems

2. **Use AWS MCP Servers** to:
   - Generate infrastructure code
   - Validate configurations
   - Create deployment templates

## 🔧 Adding More Docker-Based MCP Servers

If you have additional Docker-based MCP servers, you can add them to `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "your-docker-mcp": {
      "command": "docker",
      "args": [
        "run",
        "-i",
        "--rm",
        "your-mcp-image:tag"
      ],
      "env": {
        "API_KEY": "your-key"
      }
    }
  }
}
```

## 💡 Example: Using MCP for Learning

### Scenario: Learning Order Book Implementation

**Step 1**: Use GitHub MCP to search for repositories
```
"Search GitHub for 'order book implementation' repositories"
```

**Step 2**: Use Context7 MCP to get documentation
```
"Get documentation for order book data structures"
```

**Step 3**: Use AWS Knowledge MCP for deployment
```
"Get AWS best practices for high-frequency data processing"
```

## 📝 Best Practices

1. **Use MCP for Learning**: Always check MCP servers before implementing new features
2. **Search First**: Use GitHub MCP to find similar implementations
3. **Documentation**: Use Context7 and AWS Knowledge for official docs
4. **Code Review**: Use GitHub MCP to review PRs and learn best practices

## 🚀 Next Steps

1. **Verify MCP Access**: Test each MCP server to ensure it's accessible
2. **Document Custom Servers**: If you have custom Docker MCP servers, document them
3. **Update Agent Context**: Add MCP usage patterns to agent-memory.json
4. **Create Examples**: Document specific use cases for your project

---

**Status**: ✅ MCP servers detected and ready for use!

Agents can now utilize:
- ✅ GitHub MCP (Docker) for code search and learning
- ✅ AWS Knowledge MCP for documentation
- ✅ Context7 MCP for library docs
- ✅ AWS IaC/ECS/CloudWatch for infrastructure
