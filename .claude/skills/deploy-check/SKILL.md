---
name: deploy-check
description: Verify Docker stack health after rebuild — checks core containers (15 without profiles, 19 with monitoring-full+telegram), runs API smoke tests, and verifies test counts
user-invocable: true
---

# Deploy Check

Run after `./scripts/build.sh` + `docker compose up -d` to verify the stack is healthy.

## Steps

1. **Check container health**:
```bash
docker ps --format "table {{.Names}}\t{{.Status}}" | grep -c healthy
# Core stack: 15 containers. With --profile monitoring-full: +3. With --profile telegram: +1.
```

2. **Verify key services respond**:
```bash
# Backend (forge)
curl -sf http://localhost:8000/health | python -m json.tool

# Strategy engine (brain)
curl -sf http://localhost:8002/health | python -m json.tool

# Feed processor (scout)
curl -sf http://localhost:8001/health | python -m json.tool

# Frontend (visor)
curl -sf http://localhost:3000/ -o /dev/null -w "%{http_code}"
```

3. **Check gRPC health (scout)**:
```bash
# Requires grpcurl installed
grpcurl -plaintext localhost:50051 grpc.health.v1.Health/Check
```

4. **Check Redis connectivity**:
```bash
docker exec chetak-pulse redis-cli ping
# Expect: PONG
```

5. **Check Kafka topics exist**:
```bash
docker exec chetak-herald kafka-topics.sh --bootstrap-server localhost:9092 --list
```

6. **Check DB connectivity**:
```bash
docker exec chetak-vault psql -U chetak -d trading_db -c "SELECT count(*) FROM strategies;"
```

7. **Report summary**:
- Total containers: X/15 (core) or X/19 (all profiles)
- Healthy: X
- API endpoints responding: X/3
- gRPC health: pass/fail
- Redis: pass/fail
- Kafka topics: X
- DB accessible: yes/no
