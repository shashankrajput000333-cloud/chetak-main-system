> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Environment.json Guide for Cloud Agents

## Overview

The `environment.json` file provides a comprehensive configuration template for cloud agents working on the HFT Trading Platform. It includes environment variables, MCP server configuration, AWS resources, monitoring setup, and deployment instructions.

## File Structure

The `environment.json` file contains the following sections:

1. **environments** - Environment-specific variable configurations (dev/staging/prod)
2. **broker_configuration** - Broker API credentials and settings
3. **mcp_servers** - Model Context Protocol server configurations
4. **aws_resources** - AWS infrastructure resource definitions
5. **monitoring** - Prometheus, Grafana, Loki, and AlertManager setup
6. **agent_context** - Agent memory and context file references
7. **deployment** - Docker, Kubernetes, and CI/CD configuration
8. **security** - Security settings and best practices
9. **instructions** - Setup and validation instructions

## Usage

### For Cloud Agents

Cloud agents can use this file to:

1. **Understand Required Variables**: See what environment variables are needed for each environment
2. **Configure MCP Servers**: Set up Model Context Protocol servers for enhanced capabilities
3. **Deploy to AWS**: Use AWS resource configurations for cloud deployment
4. **Set Up Monitoring**: Configure monitoring and observability tools
5. **Manage Secrets**: Understand how to securely manage credentials

### For Deployment

1. **Copy the file** to your deployment environment
2. **Replace placeholders** (`${VARIABLE}`) with actual values
3. **Store secrets** in AWS Secrets Manager or your secret management system
4. **Set environment variables** in your container orchestration platform
5. **Validate configuration** before deployment

## Environment Variables

### Required Variables

These variables **must** be set for production:

```bash
SECRET_KEY=<generate-with-openssl-rand-hex-32>
ADMIN_PIN=<strong-pin>
DATABASE_URL=<postgresql-connection-string>
REDIS_URL=<redis-connection-string>
AWS_REGION=<aws-region>
AWS_S3_BUCKET_NAME=<bucket-name>
AWS_ECS_CLUSTER_NAME=<cluster-name>
AWS_ECS_SERVICE_NAME=<service-name>
```

### Optional Variables

These can be set if using specific features:

```bash
# Broker credentials (if using broker integrations)
FYERS_CLIENT_ID=<client-id>
FYERS_SECRET_KEY=<secret-key>
ZERODHA_API_KEY=<api-key>
# ... etc

# Telegram notifications (if enabled)
TELEGRAM_BOT_TOKEN=<bot-token>
TELEGRAM_CHAT_ID=<chat-id>

# GitHub MCP (if using GitHub integration)
GITHUB_TOKEN=<github-token>
```

## MCP Server Configuration

The file includes configuration for the following MCP servers:

1. **GitHub MCP** - Code search, PR management, repository access
2. **AWS Knowledge MCP** - AWS documentation and best practices
3. **Browser Use MCP** - Browser automation and testing
4. **Chrome DevTools MCP** - Debugging and performance analysis
5. **Astro Docs MCP** - Astro framework documentation

### Enabling MCP Servers

MCP servers are configured in `.cursor/mcp-config.json`. The `environment.json` file provides the environment variables needed for each server.

## AWS Deployment

### ECS Deployment

For AWS ECS (Elastic Container Service):

1. Set ECS-specific variables:
   ```bash
   AWS_ECS_CLUSTER_NAME=trading-cluster
   AWS_ECS_SERVICE_NAME=trading-service
   AWS_REGION=ap-south-1
   ```

2. Configure task definition with environment variables from `environment.json`

3. Use IAM roles instead of access keys:
   ```bash
   AWS_USE_IAM_ROLE=true
   AWS_IAM_ROLE_ARN=arn:aws:iam::account:role/ecs-task-role
   ```

### Secrets Management

Store sensitive values in AWS Secrets Manager:

```bash
aws secretsmanager create-secret \
  --name trading/secrets \
  --secret-string file://secrets.json
```

Where `secrets.json` contains:
```json
{
  "SECRET_KEY": "your-secret-key",
  "ADMIN_PIN": "your-admin-pin",
  "DATABASE_URL": "postgresql://...",
  "FYERS_CLIENT_ID": "...",
  "FYERS_SECRET_KEY": "..."
}
```

## Validation

### Manual Validation

1. Check all required variables are set:
   ```bash
   python scripts/validate_env.py
   ```

2. Verify Docker Compose configuration:
   ```bash
   docker-compose config
   ```

3. Test health endpoint:
   ```bash
   curl http://localhost:8000/health
   ```

### Automated Validation

Include validation in your CI/CD pipeline:

```yaml
# .github/workflows/validate.yml
- name: Validate Environment
  run: |
    python scripts/validate_env.py
    docker-compose config
```

## Security Best Practices

1. **Never commit secrets** to version control
2. **Use AWS Secrets Manager** or similar for production
3. **Rotate credentials** regularly (30-90 days)
4. **Use IAM roles** instead of access keys when possible
5. **Enable CloudWatch logging** for audit trails
6. **Set DEBUG=false** and **LOG_LEVEL=INFO** for production
7. **Restrict CORS origins** to your actual domains

## Environment-Specific Configuration

### Development

- Uses local PostgreSQL and Redis
- DEBUG=true for detailed logging
- Mock data enabled by default
- CORS allows localhost origins

### Staging

- Uses staging database and Redis
- DEBUG=false
- CORS restricted to staging domain
- AWS resources configured

### Production

- Uses production database and Redis
- DEBUG=false, LOG_LEVEL=INFO
- CORS restricted to production domains
- Full AWS infrastructure
- Secrets in AWS Secrets Manager
- Monitoring and alerting enabled

## Troubleshooting

### Missing Environment Variables

If you see errors about missing variables:

1. Check `environment.json` for required variables
2. Verify variables are set in your deployment platform
3. Check AWS Secrets Manager if using cloud deployment
4. Review `.env` file for local development

### MCP Server Issues

If MCP servers aren't working:

1. Verify server is enabled in `.cursor/mcp-config.json`
2. Check required environment variables are set (e.g., `GITHUB_TOKEN`)
3. Review MCP server logs
4. Test server connectivity

### AWS Deployment Issues

If AWS deployment fails:

1. Verify IAM permissions
2. Check AWS credentials or IAM role
3. Verify resource names match your AWS account
4. Review CloudWatch logs
5. Check security group configurations

## Related Documentation

- `docs/PRODUCTION_DEPLOYMENT_CHECKLIST.md` - Production deployment checklist
- `docs/AWS_CLOUD_DEPLOYMENT_PLAN.md` - AWS deployment guide
- `backend/config/config.prod.yaml.example` - Production config example
- `.cursor/mcp-config.json` - MCP server configuration
- `.cursor/agent-memory.json` - Agent memory configuration

## Support

For issues or questions:

1. Check the troubleshooting section above
2. Review related documentation files
3. Check CloudWatch logs for errors
4. Verify environment variables are correctly set

---

**Last Updated**: 2026-01-23
**Version**: 1.0.0
