> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🐳 Docker Running Guide

**Date**: 2024-12-19  
**Status**: 🚀 **Docker Setup Complete**

---

## 🚀 Quick Start

### Start All Services

```bash
docker-compose up -d
```

This will start:
- ✅ PostgreSQL Database (port 5432)
- ✅ Redis Cache (port 6379)
- ✅ Backend API (port 8000)
- ✅ Frontend (port 3000)
- ✅ Celery Worker
- ✅ Celery Beat (Scheduler)
- ✅ Flower (Celery Monitoring, port 5555)
- ✅ Prometheus (Metrics, port 9090)
- ✅ Grafana (Dashboards, port 3001)
- ✅ Loki (Logs, port 3100)
- ✅ Promtail (Log Shipper)
- ✅ AlertManager (Alerts, port 9093)

### Check Status

```bash
docker-compose ps
```

### View Logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f backend
docker-compose logs -f frontend
docker-compose logs -f celery-worker
```

### Stop Services

```bash
docker-compose down
```

### Stop and Remove Volumes

```bash
docker-compose down -v
```

---

## 🔧 Service URLs

Once running, access:

- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs
- **Grafana**: http://localhost:3001 (admin/admin123)
- **Prometheus**: http://localhost:9090
- **Flower**: http://localhost:5555
- **AlertManager**: http://localhost:9093

---

## 🐛 Troubleshooting

### Backend Not Starting

**Issue**: Backend container is unhealthy

**Check logs**:
```bash
docker-compose logs backend --tail=50
```

**Common issues**:
1. **Missing dependencies**: Rebuild backend image
   ```bash
   docker-compose build backend --no-cache
   docker-compose up -d backend
   ```

2. **Database not ready**: Wait for PostgreSQL to be healthy
   ```bash
   docker-compose ps postgres
   ```

3. **Port conflicts**: Check if ports are already in use
   ```bash
   netstat -ano | findstr :8000
   ```

### TA-Lib Build Error

**Issue**: TA-Lib Python package fails to build

**Solution**: TA-Lib C library is now installed in Dockerfile. If still failing:
```bash
# Rebuild backend with no cache
docker-compose build backend --no-cache
```

### Frontend Not Loading

**Issue**: Frontend shows blank page or errors

**Check**:
1. Frontend container is running: `docker-compose ps frontend`
2. Backend API is accessible: `curl http://localhost:8000/health`
3. Check frontend logs: `docker-compose logs frontend`

---

## 🔄 Rebuilding Services

### Rebuild Specific Service

```bash
docker-compose build backend
docker-compose up -d backend
```

### Rebuild All Services

```bash
docker-compose build --no-cache
docker-compose up -d
```

---

## 📊 Health Checks

All services have health checks configured:

```bash
# Check health status
docker-compose ps

# Manual health check
curl http://localhost:8000/health
```

---

## 🗄️ Database Access

### Connect to PostgreSQL

```bash
docker-compose exec postgres psql -U postgres -d trading_db
```

### Run Migrations

```bash
docker-compose exec backend alembic upgrade head
```

---

## 🔍 Monitoring

### View Celery Tasks

- **Flower**: http://localhost:5555
- **Logs**: `docker-compose logs celery-worker`

### View Metrics

- **Prometheus**: http://localhost:9090
- **Grafana**: http://localhost:3001

### View Logs

- **Loki**: http://localhost:3100
- **Grafana Logs**: http://localhost:3001 (explore → Loki)

---

## 🧹 Cleanup

### Remove All Containers and Volumes

```bash
docker-compose down -v
```

### Remove Images

```bash
docker-compose down --rmi all
```

### Full Cleanup

```bash
docker-compose down -v --rmi all
```

---

## 📝 Environment Variables

Set environment variables in `.env` file or docker-compose.yml:

```bash
# PIN Authentication
ADMIN_PIN=1234
ADMIN_USERNAME=admin
ADMIN_EMAIL=admin@trading.local

# Database
DATABASE_URL=postgresql+asyncpg://postgres:postgres@postgres:5432/trading_db

# Redis
REDIS_URL=redis://redis:6379/0

# Celery
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/0
```

---

## ✅ Verification Checklist

After starting Docker:

- [ ] PostgreSQL is healthy
- [ ] Redis is healthy
- [ ] Backend API responds at http://localhost:8000/health
- [ ] Frontend loads at http://localhost:3000
- [ ] Celery worker is running
- [ ] Celery beat is running
- [ ] Flower is accessible
- [ ] Prometheus is collecting metrics
- [ ] Grafana dashboards are available

---

**Status**: ✅ **Docker Setup Ready**

All services are configured and ready to run. Start with `docker-compose up -d`!
