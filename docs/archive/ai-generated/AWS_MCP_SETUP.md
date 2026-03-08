> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# AWS MCP Server Setup for Cursor

This guide explains how to configure AWS MCP (Model Context Protocol) servers in Cursor to enhance AWS deployment capabilities.

## What is AWS MCP?

AWS MCP servers allow Cursor's AI assistant to:
- **Query AWS resources** (RDS, ECS, S3, CloudWatch, etc.)
- **Generate infrastructure code** (CloudFormation, CDK, Terraform)
- **Validate configurations** against AWS best practices
- **Deploy directly** from Cursor
- **Check resource status** and troubleshoot issues
- **Generate deployment scripts** specific to your architecture

## Benefits for Trading App Deployment

With AWS MCP configured, Cursor can:
1. **Understand your AWS architecture** - Know about your RDS, ECS, ElastiCache setup
2. **Generate ECS task definitions** - Create proper task definitions for your Docker containers
3. **Create CloudFormation/CDK templates** - Generate IaC code for your infrastructure
4. **Validate configurations** - Check if your configs follow AWS best practices
5. **Generate deployment scripts** - Create scripts for ECR push, ECS updates, etc.
6. **Troubleshoot issues** - Query CloudWatch logs, check service status

## Setup Instructions

### Prerequisites

1. **Node.js installed** (for npm/npx)
2. **AWS CLI configured** with credentials
3. **Cursor IDE** (latest version)

### Step 1: Configure AWS Credentials

```bash
# Configure AWS CLI (if not already done)
aws configure

# Or set environment variables
export AWS_ACCESS_KEY_ID=your-access-key
export AWS_SECRET_ACCESS_KEY=your-secret-key
export AWS_REGION=ap-south-1
```

### Step 2: Create MCP Configuration

The `.cursor/mcp.json` file should already exist in your project root. If not, create it:

```json
{
  "mcpServers": {
    "aws-cli": {
      "command": "npx",
      "args": [
        "-y",
        "@modelcontextprotocol/server-aws"
      ],
      "env": {
        "AWS_REGION": "ap-south-1",
        "AWS_PROFILE": "default"
      }
    }
  }
}
```

### Step 3: Restart Cursor

After creating/updating the MCP configuration:
1. Close Cursor completely
2. Reopen Cursor
3. The MCP servers will initialize automatically

### Step 4: Verify MCP Servers

In Cursor, you can verify MCP servers are loaded by:
- Checking the status bar for MCP indicators
- Asking the AI: "What AWS resources are available?"
- The AI should be able to query AWS services

## Available AWS MCP Servers

### 1. AWS CLI MCP Server
**Package**: `@modelcontextprotocol/server-aws`

**Capabilities**:
- Query AWS resources (EC2, RDS, S3, ECS, etc.)
- Execute AWS CLI commands
- Read CloudFormation stacks
- Check service status

**Configuration**:
```json
{
  "aws-cli": {
    "command": "npx",
    "args": ["-y", "@modelcontextprotocol/server-aws"],
    "env": {
      "AWS_REGION": "ap-south-1"
    }
  }
}
```

### 2. AWS Bedrock MCP Server
**Package**: `@aws-sdk/mcp-server-bedrock`

**Capabilities**:
- Use AWS Bedrock models
- Generate infrastructure code
- AWS-specific code generation

**Configuration**:
```json
{
  "aws-bedrock": {
    "command": "npx",
    "args": ["-y", "@aws-sdk/mcp-server-bedrock"],
    "env": {
      "AWS_REGION": "ap-south-1"
    }
  }
}
```

### 3. Custom AWS MCP Server
You can also create a custom MCP server using AWS SDK:

```json
{
  "custom-aws": {
    "command": "python",
    "args": ["-m", "your_aws_mcp_server"],
    "env": {
      "AWS_REGION": "ap-south-1",
      "AWS_PROFILE": "default"
    }
  }
}
```

## Usage Examples

Once configured, you can ask Cursor:

### Infrastructure Generation
```
"Generate a CloudFormation template for ECS Fargate deployment 
with RDS PostgreSQL and ElastiCache Redis for this trading app"
```

### Configuration Validation
```
"Check if my ECS task definition follows AWS best practices 
for this FastAPI application"
```

### Deployment Scripts
```
"Create a deployment script that builds Docker image, 
pushes to ECR, and updates ECS service"
```

### Resource Queries
```
"What RDS instances are running in my AWS account?"
"Check the status of my ECS cluster 'trading-cluster'"
```

### Troubleshooting
```
"Query CloudWatch logs for my ECS service and find errors"
"Check if my RDS instance has proper security group rules"
```

## Security Considerations

### IAM Permissions
Create a dedicated IAM user/role for MCP with minimal permissions:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "ec2:Describe*",
        "rds:Describe*",
        "ecs:Describe*",
        "s3:ListBucket",
        "s3:GetObject",
        "cloudformation:Describe*",
        "logs:DescribeLogGroups",
        "logs:FilterLogEvents"
      ],
      "Resource": "*"
    }
  ]
}
```

### Environment Variables
- Use AWS profiles instead of hardcoding credentials
- Store sensitive values in AWS Secrets Manager
- Use IAM roles when running on EC2/ECS

### MCP Server Permissions
- Only grant necessary permissions to MCP servers
- Review what tools/resources each server exposes
- Use separate AWS profiles for different environments

## Troubleshooting

### MCP Server Not Loading
1. Check Node.js is installed: `node --version`
2. Verify `.cursor/mcp.json` syntax is valid JSON
3. Restart Cursor completely
4. Check Cursor logs for MCP errors

### AWS Authentication Issues
1. Verify AWS credentials: `aws sts get-caller-identity`
2. Check AWS_REGION is set correctly
3. Ensure IAM permissions are sufficient

### Server Timeout
Some MCP servers may take time to initialize. Increase timeout in Cursor settings if needed.

## Advanced Configuration

### Multiple AWS Accounts
```json
{
  "mcpServers": {
    "aws-dev": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-aws"],
      "env": {
        "AWS_PROFILE": "dev",
        "AWS_REGION": "ap-south-1"
      }
    },
    "aws-prod": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-aws"],
      "env": {
        "AWS_PROFILE": "prod",
        "AWS_REGION": "ap-south-1"
      }
    }
  }
}
```

### Custom Environment Variables
```json
{
  "mcpServers": {
    "aws-cli": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-aws"],
      "env": {
        "AWS_REGION": "ap-south-1",
        "AWS_PROFILE": "default",
        "ECS_CLUSTER": "trading-cluster",
        "RDS_INSTANCE": "trading-db"
      }
    }
  }
}
```

## Resources

- [Cursor MCP Documentation](https://docs.cursor.com/context/model-context-protocol)
- [Model Context Protocol Specification](https://modelcontextprotocol.io)
- [AWS MCP Server Examples](https://github.com/modelcontextprotocol/servers)
- [AWS SDK Documentation](https://aws.amazon.com/sdk-for-javascript/)

## Next Steps

1. Configure MCP servers using the examples above
2. Restart Cursor
3. Test by asking AWS-related questions
4. Use MCP to generate deployment configurations
5. Integrate with your CI/CD pipeline

---

**Note**: MCP servers are still evolving. Check for updates and new AWS-specific servers regularly.
