> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Production Deployment Checklist

> **QCLAW v2.0 Addendum** (Feb 2026): Additional SEBI compliance checks required before production deployment:
> - [ ] **Algo Registry**: Verify all algorithms are registered with Exchange Ref IDs in `SEBI_ALGO_REGISTRY`
> - [ ] **OTR Monitoring**: Confirm `worker-compliance` is running and `SEBI_OTR_THRESHOLD` is set
> - [ ] **Event Sourcing**: Verify Kafka topics (`chetak.events.orders`, `.positions`, `.trades`) are created
> - [ ] **CQRS Projections**: Confirm `worker-projection` is consuming events and writing to Redis DB 5
> - [ ] **algo_id Enforcement**: Verify all `OrderRequest` payloads include `algo_id` field

## Pre-Deployment Checklist

### 1. Security Configuration ✅

- [ ] **SECRET_KEY**: Generate strong key using `openssl rand -hex 32`
- [ ] **ADMIN_PIN**: Set strong PIN via environment variable
- [ ] **Database Credentials**: Use strong passwords, never commit to git
- [ ] **Broker Credentials**: Store in AWS Secrets Manager or environment variables
- [ ] **HTTPS**: Configure SSL certificates (Let's Encrypt or AWS Certificate Manager)
- [ ] **CORS**: Restrict origins to your actual domain(s)
- [ ] **Security Headers**: Verify all security headers are enabled
- [ ] **Rate Limiting**: Configure Redis for distributed rate limiting

### 2. Environment Variables ✅

Required environment variables for production:

```bash
# Security
SECRET_KEY=<strong-random-key>
ADMIN_PIN=<strong-pin>
ADMIN_USERNAME=admin
ADMIN_EMAIL=admin@yourdomain.com

# Database
DATABASE_URL=postgresql+asyncpg://user:password@host:5432/dbname

# Redis
REDIS_URL=redis://host:6379/0
REDIS_HOST=redis-host
REDIS_PORT=6379

# AWS (if deploying to AWS)
AWS_REGION=ap-south-1
AWS_USE_IAM_ROLE=true
AWS_IAM_ROLE_ARN=arn:aws:iam::account:role/ecs-task-role
AWS_S3_BUCKET_NAME=your-bucket-name
AWS_ECS_CLUSTER_NAME=trading-cluster
AWS_ECS_SERVICE_NAME=trading-service
AWS_CLOUDWATCH_LOG_GROUP=trading-system

# Broker Credentials (store in Secrets Manager)
FYERS_API_KEY=<from-secrets-manager>
FYERS_API_SECRET=<from-secrets-manager>
FYERS_ACCESS_TOKEN=<from-secrets-manager>

# Application
CONFIG_ENV=production
NODE_ENV=production
DEBUG=false
```

### 3. Configuration Files ✅

- [ ] Copy `backend/config/config.prod.yaml.example` to `backend/config/config.prod.yaml`
- [ ] Fill in all required values in `config.prod.yaml`
- [ ] Verify `config.prod.yaml` is in `.gitignore`
- [ ] Update CORS origins to your actual domain
- [ ] Set `debug: false` in production config
- [ ] Set `log_level: INFO` or `WARNING` (not DEBUG)

### 4. Database Setup ✅

- [ ] **Create Production Database**: PostgreSQL 14+ with proper sizing
- [ ] **Run Migrations**: `alembic upgrade head`
- [ ] **Backup Strategy**: Set up automated backups
- [ ] **SSL Connections**: Enable SSL for database connections
- [ ] **Connection Pooling**: Configure appropriate pool size
- [ ] **Monitoring**: Set up database monitoring

### 5. Docker Configuration ✅

- [ ] **Review Dockerfile**: Ensure multi-stage builds are optimized
- [ ] **Review docker-compose.prod.yml**: Verify all services configured
- [ ] **Health Checks**: Verify health checks are configured
- [ ] **Resource Limits**: Set appropriate CPU/memory limits
- [ ] **Logging**: Configure log rotation and retention
- [ ] **Secrets**: Use Docker secrets or environment variables

### 6. Infrastructure (AWS) ✅

- [ ] **ECS/EKS Cluster**: Create and configure cluster
- [ ] **RDS PostgreSQL**: Create production database instance
- [ ] **ElastiCache Redis**: Create Redis cluster (optional but recommended)
- [ ] **S3 Bucket**: Create bucket for data storage
- [ ] **Application Load Balancer**: Configure ALB with HTTPS
- [ ] **CloudFront**: Configure CDN (optional)
- [ ] **CloudWatch**: Set up log groups and metrics
- [ ] **Secrets Manager**: Store all sensitive credentials
- [ ] **IAM Roles**: Configure ECS task roles with proper permissions
- [ ] **Security Groups**: Configure firewall rules
- [ ] **VPC**: Set up VPC with proper subnets

### 7. Monitoring & Logging ✅

- [ ] **Prometheus**: Configure metrics collection
- [ ] **Grafana**: Set up dashboards
- [ ] **CloudWatch**: Configure log aggregation
- [ ] **Alerts**: Set up alerting for critical metrics
- [ ] **Health Checks**: Configure ALB health checks
- [ ] **Log Retention**: Set appropriate retention periods

### 8. Testing ✅

- [ ] **Unit Tests**: All tests passing (`pytest tests/unit/`)
- [ ] **Integration Tests**: All tests passing (`pytest tests/integration/`)
- [ ] **E2E Tests**: All tests passing (`pytest tests/e2e/`)
- [ ] **Load Testing**: Perform load testing
- [ ] **Security Testing**: Run security scans
- [ ] **Health Check**: Verify `/health` endpoint works

### 9. Documentation ✅

- [ ] **Deployment Guide**: Review and update deployment guide
- [ ] **Runbooks**: Create operational runbooks
- [ ] **API Documentation**: Verify API docs are up to date
- [ ] **Configuration Guide**: Document all configuration options

## Deployment Steps

### Step 1: Pre-Deployment

```bash
# 1. Pull latest code
git pull origin main

# 2. Run tests
cd backend
pytest tests/ -v

# 3. Check for security issues
# Run security scans, check for secrets in code

# 4. Build Docker images
docker-compose -f docker-compose.prod.yml build
```

### Step 2: Database Migration

```bash
# Run migrations
docker-compose -f docker-compose.prod.yml run --rm backend alembic upgrade head

# Verify migrations
docker-compose -f docker-compose.prod.yml run --rm backend alembic current
```

### Step 3: Deploy Services

```bash
# Start services
docker-compose -f docker-compose.prod.yml up -d

# Or use deployment script
.\scripts\deploy_production.ps1 -Environment production
```

### Step 4: Verify Deployment

```bash
# Check health
curl http://localhost:8000/health

# Check logs
docker-compose -f docker-compose.prod.yml logs -f backend

# Check metrics
curl http://localhost:8000/metrics
```

### Step 5: Post-Deployment

- [ ] **Smoke Tests**: Run basic functionality tests
- [ ] **Monitor Logs**: Watch for errors
- [ ] **Check Metrics**: Verify metrics are being collected
- [ ] **Test API**: Verify API endpoints work
- [ ] **Test Frontend**: Verify frontend loads correctly
- [ ] **Test Authentication**: Verify login works
- [ ] **Test Trading**: Test paper trading (if enabled)

## Production Monitoring

### Key Metrics to Monitor

1. **Application Health**
   - Health check endpoint status
   - Response times
   - Error rates

2. **Database**
   - Connection pool usage
   - Query performance
   - Replication lag (if applicable)

3. **Redis**
   - Memory usage
   - Connection count
   - Hit rate

4. **Trading**
   - Order execution latency
   - Broker connection status
   - Strategy execution status

5. **Infrastructure**
   - CPU usage
   - Memory usage
   - Network throughput
   - Disk I/O

### Alerting Rules

Set up alerts for:
- Health check failures
- High error rates (> 1%)
- High response times (> 1s)
- Database connection failures
- Redis connection failures
- Broker connection failures
- High CPU/Memory usage (> 80%)

## Rollback Plan

If deployment fails:

```bash
# 1. Stop new services
docker-compose -f docker-compose.prod.yml down

# 2. Rollback database migrations (if needed)
docker-compose -f docker-compose.prod.yml run --rm backend alembic downgrade -1

# 3. Restore previous version
git checkout <previous-commit>
docker-compose -f docker-compose.prod.yml up -d

# 4. Verify rollback
curl http://localhost:8000/health
```

## Post-Deployment Tasks

- [ ] **Document Issues**: Document any issues encountered
- [ ] **Update Runbooks**: Update operational runbooks
- [ ] **Monitor**: Continue monitoring for 24-48 hours
- [ ] **Gather Feedback**: Collect user feedback
- [ ] **Performance Tuning**: Optimize based on metrics

## Production Best Practices

1. **Never commit secrets**: Use environment variables or secrets manager
2. **Always use HTTPS**: Never expose HTTP endpoints in production
3. **Monitor everything**: Set up comprehensive monitoring
4. **Automate deployments**: Use CI/CD pipelines
5. **Test thoroughly**: Run all tests before deployment
6. **Have a rollback plan**: Always be ready to rollback
7. **Document everything**: Keep documentation up to date
8. **Regular backups**: Automate database backups
9. **Security updates**: Keep dependencies updated
10. **Capacity planning**: Monitor and plan for growth

---

**Status**: ✅ Ready for production deployment

**Last Updated**: 2026-01-18
