# Chetak Trading Platform -- Comprehensive Architecture Review

> [!CAUTION]
> **ARCHIVED (2026-02-17)**: This review uses outdated `app/` paths (now `src/`) and pre-Cavalry naming.
> Current authoritative references:
> - [`TECHNICAL_SPEC.md`](../TECHNICAL_SPEC.md) — Module reference
> - [`DATA_FLOWS.md`](../DATA_FLOWS.md) — Inter-service communication
> - [`IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md) — Current status

> **Version 1.0** | AWS Advisor + Best Practices + Component Duplication + Coding Guidelines | 2026-02-10

---

## Document Control

| Version | Date       | Author           | Changes |
|---------|------------|------------------|---------|
| 1.0     | 2026-02-10 | System Architect | Initial comprehensive review (4-skill analysis) |

**Companion Documents:**
- `SYSTEM_ARCHITECTURE.md` -- 10-pod topology, security summary (Section 14)
- `DOMAIN_ANALYSIS.md` -- DDD strategic design, shared packages
- `DOMAIN_GROUPING.md` -- Component-to-domain mapping, fitness functions
- `IMPLEMENTATION_BLUEPRINT.md` -- File-by-file spec, infrastructure configs

**Skills Applied:**
1. AWS Cloud Advisor -- Cloud deployment architecture, service selection, security
2. Web Best Practices -- Security headers, frontend hardening, CSP
3. Component Common Domain Detection -- Duplicate functionality identification
4. Coding Guidelines -- Project coding standards (Karpathy principles)

---

## Table of Contents

1. [Part 1: Common Domain Component Detection](#part-1-common-domain-component-detection)
2. [Part 2: AWS Cloud Architecture Review](#part-2-aws-cloud-architecture-review)
3. [Part 3: Security & Best Practices Audit](#part-3-security--best-practices-audit)
4. [Part 4: Coding Guidelines & Standards](#part-4-coding-guidelines--standards)
5. [Consolidated Action Items](#consolidated-action-items)

---

# Part 1: Common Domain Component Detection

## 1.1 Methodology

Scanned all 106 components across 11 domains (see `DOMAIN_GROUPING.md`) for:
- Common namespace leaf-node patterns (same filename/module across pods)
- Shared classes imported by multiple components
- Duplicate domain logic that performs the same business function

Infrastructure patterns (logging, config) are separated from domain patterns (business logic).

## 1.2 Common Namespace Patterns Found

### Pattern 1: `config.py` (6 instances)

| Pod | File | Key Fields |
|-----|------|-----------|
| 4 | `feed-processor/src/config.py` | REDIS_URL, KAFKA_BOOTSTRAP, LOG_LEVEL, BROKER_* |
| 5 | `backend/app/core/config.py` | DATABASE_URL, REDIS_URL, KAFKA_BOOTSTRAP, JWT_SECRET, LOG_LEVEL |
| 5 | `backend/app/oms/config.py` | OMS_MODE, OMS_GRPC_ADDRESS, REDIS_OMS_DB |
| 6 | `strategy-engine/src/config.py` | REDIS_URL, GRPC_FEED_ADDRESS, LOG_LEVEL, ML_* |
| 7 | `worker/src/config.py` | DATABASE_URL, REDIS_URL, KAFKA_BOOTSTRAP, CELERY_*, LOG_LEVEL |
| 8 | `simulation/src/config.py` | DATABASE_URL, REDIS_URL, LOG_LEVEL |

**Analysis:**
- 4 of 6 configs share: `DATABASE_URL`, `REDIS_URL`, `KAFKA_BOOTSTRAP`, `LOG_LEVEL`
- Classification: **Infrastructure** (common to all processes)
- Consolidation Feasibility: Medium

**Recommendation: `chetak-config-common` shared package**

```python
# packages/chetak-config-common/src/chetak_config_common/base.py
from pydantic_settings import BaseSettings

class ChetakBaseSettings(BaseSettings):
    """Common settings shared by all pods. Each pod extends this."""
    
    # Database
    database_url: str = "postgresql+asyncpg://postgres:password@timescaledb:5432/chetak"
    
    # Redis
    redis_url: str = "redis://redis:6379/0"
    
    # Kafka
    kafka_bootstrap: str = "kafka:9092"
    
    # Logging
    log_level: str = "INFO"
    log_format: str = "json"
    
    # Service identity (set per-pod)
    service_name: str = "unknown"
    pod_id: int = 0
    
    # Metrics
    metrics_enabled: bool = True
    metrics_port: int = 9090
    
    class Config:
        env_prefix = "CHETAK_"
        case_sensitive = False
```

**Coupling Impact:**
- Before: CA = 0 per config (each is standalone)
- After: CA = 6 (ChetakBaseSettings used by all pods)
- Verdict: Acceptable -- this is infrastructure, not domain logic

---

### Pattern 2: `health.py` (5 instances)

| Pod | File | Endpoints |
|-----|------|----------|
| 4 | `feed-processor/src/health.py` | `/health`, `/ready`, `/metrics` |
| 5 | `backend/app/oms/health.py` | `/health`, `/ready` |
| 6 | `strategy-engine/src/health.py` | `/health`, `/ready` |
| 8 | `simulation/src/health.py` | `/health`, `/ready` |
| 10 | monitoring configs | N/A (external tools) |

**Analysis:**
- All pods implement identical health/readiness patterns
- Classification: **Infrastructure** (operational concern)
- Consolidation Feasibility: High

**Recommendation: `chetak-health` shared module (part of `chetak-config-common`)**

```python
# packages/chetak-config-common/src/chetak_config_common/health.py
from fastapi import APIRouter
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

def create_health_router(
    service_name: str,
    readiness_check: callable = None,
) -> APIRouter:
    """Standard health/ready/metrics router. Used by all FastAPI pods."""
    router = APIRouter(tags=["health"])
    
    @router.get("/health")
    async def health():
        return {"status": "healthy", "service": service_name}
    
    @router.get("/ready")
    async def ready():
        if readiness_check:
            is_ready = await readiness_check()
            return {"status": "ready" if is_ready else "not_ready", "service": service_name}
        return {"status": "ready", "service": service_name}
    
    @router.get("/metrics")
    async def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
    
    return router
```

**Coupling Impact:**
- Before: CA = 0 per health module
- After: CA = 5 (shared module)
- Verdict: Safe -- reduces ~200 lines of duplicated boilerplate

---

### Pattern 3: `metrics.py` (5 instances)

| Pod | File | Metric Count |
|-----|------|-------------|
| 4 | `feed-processor/src/metrics.py` | ~15 (tick_*, ws_*, grpc_*) |
| 5 | `backend/app/oms/metrics.py` | ~20 (oms_*, order_*, fill_*) |
| 5 | `backend/app/orchestrator/metrics.py` | ~10 (orchestrator_*, session_*) |
| 6 | `strategy-engine/src/metrics.py` | ~12 (engine_*, signal_*, risk_*) |
| 7 | `worker/src/metrics.py` | ~8 (worker_*, writer_*) |

**Analysis:**
- Metric definitions are domain-specific (different names, labels)
- Common patterns: latency histograms, counter definitions, bucket configs
- Classification: **Infrastructure** (common pattern) + **Domain** (specific names)
- Consolidation Feasibility: Low (metrics are intentionally per-domain)

**Recommendation: Shared metric factory helpers only**

```python
# packages/chetak-config-common/src/chetak_config_common/metrics.py
from prometheus_client import Histogram, Counter, Gauge

# Standard bucket configurations
LATENCY_BUCKETS_FAST = (0.0001, 0.0005, 0.001, 0.005, 0.01, 0.05, 0.1)    # <100ms
LATENCY_BUCKETS_NORMAL = (0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 5.0, 10.0)     # <10s
SIZE_BUCKETS = (100, 500, 1000, 5000, 10000, 50000)

def create_latency_histogram(name: str, description: str, labels: list[str] = None, fast: bool = True):
    """Standard latency histogram with consistent buckets across pods."""
    buckets = LATENCY_BUCKETS_FAST if fast else LATENCY_BUCKETS_NORMAL
    return Histogram(name, description, labelnames=labels or [], buckets=buckets)

def create_counter(name: str, description: str, labels: list[str] = None):
    return Counter(name, description, labelnames=labels or [])
```

**Coupling Impact:**
- Before: CA = 0
- After: CA = 5 (helpers only, metric definitions stay per-pod)
- Verdict: Safe -- reduces bucket inconsistencies without coupling metrics

---

### Pattern 4: `circuit_breaker.py` (2 instances -- DOMAIN)

| Pod | File | Purpose |
|-----|------|---------|
| 5 | `backend/app/orchestrator/circuit_breaker.py` | gRPC call resilience to Pod 4 |
| 6 | `strategy-engine/src/risk/circuit_breaker.py` | Per-strategy halt on error threshold |

**Analysis:**
- Both implement circuit breaker state machine (CLOSED -> OPEN -> HALF_OPEN)
- Pod 5 version: wraps gRPC calls, tracks connection failures
- Pod 6 version: tracks strategy error rate, triggers per-strategy halt
- Same pattern, different trigger/action semantics
- Classification: **Domain** (distinct business contexts, same mechanism)
- Consolidation Feasibility: High for mechanism, keep triggers separate

**Recommendation: Extract to `chetak-broker-common` (already planned)**

The `chetak-broker-common` package already includes `circuit_breaker.py`. Verify Pod 6 risk/circuit_breaker.py can reuse the same base class with strategy-specific configuration.

```python
# packages/chetak-broker-common/src/chetak_broker_common/circuit_breaker.py
class CircuitBreaker:
    """Generic circuit breaker. Override on_open/on_close for domain behavior."""
    def __init__(self, config: CircuitBreakerConfig):
        self.config = config
        self._state = CircuitState.CLOSED
        self._failure_count = 0
    
    async def call(self, func, *args, **kwargs):
        if self._state == CircuitState.OPEN:
            if self._should_try_half_open():
                self._state = CircuitState.HALF_OPEN
            else:
                raise CircuitOpenError(self.config.name)
        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure(e)
            raise
```

**Coupling Impact:**
- Before: CA = 0 + 0 = 0 (each standalone)
- After: CA = 2 (shared class)
- Verdict: Safe -- mechanism is identical, reduces 150+ lines of duplication

---

### Pattern 5: `walk_forward.py` (2 instances -- DOMAIN)

| Pod | File | Purpose |
|-----|------|---------|
| 7 | `worker/src/ml/validation.py` | Walk-forward validation for ML models |
| 8 | `simulation/src/backtesting/walk_forward.py` | Walk-forward analysis for backtesting |

**Analysis:**
- Both split historical data into train/test windows and slide forward
- Pod 7: validates ML model performance across time windows
- Pod 8: validates strategy performance across time windows
- Core windowing logic is identical; scoring/evaluation differs
- Classification: **Domain** (shared analytical logic)
- Consolidation Feasibility: High for windowing, keep scoring separate

**Recommendation: Extract windowing to `chetak-strategies` shared package**

```python
# packages/chetak-strategies/src/chetak_strategies/walk_forward.py
from dataclasses import dataclass
from datetime import datetime
import pandas as pd

@dataclass
class WalkForwardWindow:
    """Single train/test window for walk-forward analysis."""
    train_start: datetime
    train_end: datetime
    test_start: datetime
    test_end: datetime
    window_index: int

class WalkForwardSplitter:
    """Generates walk-forward time windows. Used by both Pod 7 (ML) and Pod 8 (backtest)."""
    
    def __init__(self, train_pct: float = 0.7, min_train_bars: int = 100, step_bars: int = 50):
        self.train_pct = train_pct
        self.min_train_bars = min_train_bars
        self.step_bars = step_bars
    
    def split(self, data: pd.DataFrame, date_col: str = "timestamp") -> list[WalkForwardWindow]:
        """Generate walk-forward windows from historical data."""
        # ... shared windowing logic ...
```

**Coupling Impact:**
- Before: CA = 0 + 0 = 0
- After: CA = 2 (chetak-strategies already consumed by Pod 6 and Pod 8)
- Verdict: Safe -- adds to existing shared package

---

### Pattern 6: `performance.py` (potential duplication)

| Pod | File | Metrics Computed |
|-----|------|-----------------|
| 8 | `simulation/src/backtesting/performance.py` | Sharpe, Sortino, max drawdown, win rate, profit factor |
| 7 | `worker/src/ml/validation.py` (inline) | Sharpe, drawdown (for model evaluation) |

**Analysis:**
- Pod 8 has a dedicated performance calculator
- Pod 7 may inline the same calculations for ML model scoring
- Classification: **Domain** (shared financial metrics)
- Consolidation Feasibility: Medium

**Recommendation: Extract to `chetak-strategies` shared package**

```python
# packages/chetak-strategies/src/chetak_strategies/performance.py
import numpy as np

def sharpe_ratio(returns: np.ndarray, risk_free_rate: float = 0.05, periods: int = 252) -> float:
    """Annualized Sharpe ratio."""
    excess = returns - risk_free_rate / periods
    if excess.std() == 0:
        return 0.0
    return float(np.sqrt(periods) * excess.mean() / excess.std())

def sortino_ratio(returns: np.ndarray, risk_free_rate: float = 0.05, periods: int = 252) -> float:
    """Annualized Sortino ratio (downside deviation only)."""
    excess = returns - risk_free_rate / periods
    downside = excess[excess < 0]
    if len(downside) == 0 or downside.std() == 0:
        return 0.0
    return float(np.sqrt(periods) * excess.mean() / downside.std())

def max_drawdown(equity_curve: np.ndarray) -> float:
    """Maximum drawdown as a fraction (0.0 to 1.0)."""
    peak = np.maximum.accumulate(equity_curve)
    drawdown = (peak - equity_curve) / np.where(peak > 0, peak, 1.0)
    return float(drawdown.max())

def win_rate(pnl_series: np.ndarray) -> float:
    """Fraction of profitable trades."""
    if len(pnl_series) == 0:
        return 0.0
    return float((pnl_series > 0).sum() / len(pnl_series))

def profit_factor(pnl_series: np.ndarray) -> float:
    """Gross profit / gross loss."""
    gross_profit = pnl_series[pnl_series > 0].sum()
    gross_loss = abs(pnl_series[pnl_series < 0].sum())
    if gross_loss == 0:
        return float("inf") if gross_profit > 0 else 0.0
    return float(gross_profit / gross_loss)
```

**Coupling Impact:**
- Before: CA = 0
- After: CA = 2 (Pod 7 + Pod 8)
- Verdict: Safe -- pure functions with no side effects

---

## 1.3 Shared Classes Across Components

| Shared Class | Used By | Classification | Action |
|-------------|---------|---------------|--------|
| `BrokerCredentials` | Pod 4, Pod 5 | Domain | Already in `chetak-broker-common` |
| `CircuitBreaker` | Pod 5 orchestrator, Pod 6 risk | Domain | Consolidate (Pattern 4 above) |
| `BaseStrategy` | Pod 6, Pod 8 | Domain | Already in `chetak-strategies` |
| `FeatureComputer` | Pod 6, Pod 7 | Domain | Already in `chetak-features` |
| `RiskPolicy` | Pod 5, Pod 6 | Domain | Already in `chetak-risk-common` |
| `NormalizedTick` | Pod 4, 5, 6, 7, 8 | Domain | Already in `chetak-models` |
| `OrderRequest` | Pod 5, Pod 6 | Domain | Already in `chetak-models` |
| `WalkForwardSplitter` | Pod 7, Pod 8 | Domain | **NEW** -- extract to `chetak-strategies` |
| `PerformanceCalculator` | Pod 7, Pod 8 | Domain | **NEW** -- extract to `chetak-strategies` |
| `Pydantic BaseSettings` | All pods | Infra | **NEW** -- extract to `chetak-config-common` |
| `Health router` | All FastAPI pods | Infra | **NEW** -- extract to `chetak-config-common` |
| `Metric helpers` | All pods | Infra | **NEW** -- extract to `chetak-config-common` |

## 1.4 Consolidation Opportunities Summary

| # | Common Functionality | Components | Before CA | After CA | Feasibility | Recommendation |
|---|---------------------|-----------|-----------|----------|-------------|----------------|
| C1 | Base config settings | 6 pods | 0 | 6 | High | New `chetak-config-common` package |
| C2 | Health endpoints | 5 pods | 0 | 5 | High | Add to `chetak-config-common` |
| C3 | Metric helpers | 5 pods | 0 | 5 | Medium | Add to `chetak-config-common` |
| C4 | Circuit breaker | 2 pods | 0 | 2 | High | Verify `chetak-broker-common` reuse |
| C5 | Walk-forward splitter | 2 pods | 0 | 2 | High | Add to `chetak-strategies` |
| C6 | Performance metrics | 2 pods | 0 | 2 | Medium | Add to `chetak-strategies` |

**New package proposed:** `chetak-config-common` (infrastructure shared kernel)
- Contains: `ChetakBaseSettings`, `create_health_router`, metric factory helpers
- Consumed by: All pods
- Distinct from domain packages (chetak-models, chetak-features, etc.)

---

# Part 2: AWS Cloud Architecture Review

## 2.1 Service Selection Matrix

Based on AWS documentation search and the platform's 10-pod topology:

| Component | Self-Managed (Current Design) | AWS Managed Alternative | Recommendation | Rationale |
|-----------|------------------------------|------------------------|----------------|-----------|
| **Container Orchestration** | Docker Compose / K8s | **Amazon EKS** | EKS | Built-in pod scheduling, auto-scaling, health checks. K8s manifests already designed. |
| **TimescaleDB (Pod 1)** | Self-managed on EC2/EKS | **Amazon RDS PostgreSQL** + TimescaleDB extension | Self-managed on EKS | RDS does not support TimescaleDB extension natively. Use EKS StatefulSet with EBS gp3. |
| **Redis (Pod 2)** | Self-managed | **Amazon ElastiCache Redis** | ElastiCache | Multi-DB support (DB 0-5), cluster mode, automatic failover. Reduces operational burden. |
| **Kafka (Pod 3)** | Self-managed KRaft | **Amazon MSK** | MSK | Managed brokers, auto-scaling, CloudWatch integration. KRaft mode supported. |
| **Container Registry** | Docker Hub | **Amazon ECR** | ECR | Private, integrated with EKS IAM roles, vulnerability scanning. |
| **Secrets** | K8s Secrets | **AWS Secrets Manager** | Secrets Manager | Automatic rotation, audit trail, ECS/EKS native injection. |
| **Load Balancer** | Nginx (Pod 9) | **AWS ALB** + Nginx | ALB + Nginx | ALB for TLS termination + WAF; Nginx for WebSocket proxy + static assets. |
| **Monitoring** | Prometheus/Grafana (Pod 10) | **Amazon Managed Prometheus + Grafana** | Self-managed initially | At 10-pod scale, self-managed is cheaper. Migrate when >20 pods. |
| **ML Model Storage** | Redis DB 4 | **Amazon S3** + Redis cache | S3 + Redis | S3 for durable model artifacts; Redis for hot inference cache. |

## 2.2 Recommended AWS Architecture

```
                    ┌─── Internet ───┐
                    │                 │
                    │  ┌───────────┐  │
                    │  │  AWS ALB   │  │  ← TLS termination, WAF rules
                    │  │ (public)   │  │
                    │  └─────┬─────┘  │
                    └────────┼────────┘
                             │
        ┌────────── AWS VPC (10.0.0.0/16) ──────────────────────┐
        │                    │                                    │
        │   Public Subnet    │    Private Subnet (App)            │
        │   (10.0.1.0/24)   │    (10.0.10.0/24)                 │
        │                    │                                    │
        │   ┌──────────┐    │    ┌──────── EKS Cluster ────────┐│
        │   │ NAT GW   │    │    │                              ││
        │   └────┬─────┘    │    │  Pod 4: Feed Processor       ││
        │        │           │    │  Pod 5: Backend + OMS        ││
        │        │           │    │  Pod 6: Strategy Engine      ││
        │        │           │    │  Pod 7: Workers              ││
        │        │           │    │  Pod 8: Simulation           ││
        │        │           │    │  Pod 9: Frontend + Nginx     ││
        │        │           │    │  Pod 10: Monitoring          ││
        │        │           │    └──────────────────────────────┘│
        │        │           │                                    │
        │        │           │    Private Subnet (Data)           │
        │        │           │    (10.0.20.0/24)                 │
        │        │           │                                    │
        │        │           │    ┌─────────────────────┐        │
        │        │           │    │ Pod 1: TimescaleDB   │ ← EBS │
        │        │           │    │ (EKS StatefulSet)    │   gp3  │
        │        │           │    └─────────────────────┘        │
        │        │           │    ┌─────────────────────┐        │
        │        │           │    │ Pod 2: ElastiCache   │        │
        │        │           │    │ (Redis 7.2, 6 DBs)  │        │
        │        │           │    └─────────────────────┘        │
        │        │           │    ┌─────────────────────┐        │
        │        │           │    │ Pod 3: Amazon MSK    │        │
        │        │           │    │ (KRaft, 6 partitions)│        │
        │        │           │    └─────────────────────┘        │
        │        │           │                                    │
        └────────┼───────────┼────────────────────────────────────┘
                 │           │
        ┌────────┼───────────┼──────────────────────────┐
        │   AWS Services:                                │
        │   ├── ECR (container images)                   │
        │   ├── Secrets Manager (broker creds, DB pass)  │
        │   ├── S3 (ML model artifacts, backups)         │
        │   ├── CloudWatch (cluster-level metrics)       │
        │   └── IAM (IRSA for pod-level permissions)     │
        └────────────────────────────────────────────────┘
```

## 2.3 Security Architecture (AWS Best Practices)

### 2.3.1 Network Segmentation

| Subnet | CIDR | Purpose | Security Group |
|--------|------|---------|---------------|
| Public | 10.0.1.0/24 | ALB, NAT Gateway | `sg-alb`: Inbound 80/443 from 0.0.0.0/0 |
| App | 10.0.10.0/24 | EKS app pods (4-10) | `sg-app`: Inbound from `sg-alb` (8000-8003), internal cluster |
| Data | 10.0.20.0/24 | TimescaleDB, ElastiCache, MSK | `sg-data`: Inbound from `sg-app` only (5432, 6379, 9092) |

**K8s NetworkPolicy (per AWS EKS best practices):**
```yaml
# Deny all ingress by default
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: deny-all-ingress
  namespace: chetak-trading
spec:
  podSelector: {}
  policyTypes:
    - Ingress
```

### 2.3.2 IAM Roles for Service Accounts (IRSA)

Each pod gets a dedicated IAM role via IRSA (zero shared credentials):

| Pod | IAM Role | Permissions |
|-----|----------|-------------|
| Pod 4 (Feed) | `chetak-feed-role` | Secrets Manager (read broker creds), ECR pull |
| Pod 5 (Backend) | `chetak-backend-role` | Secrets Manager (read all), S3 (read reports), ECR pull |
| Pod 6 (Engine) | `chetak-engine-role` | ECR pull only (no internet, no secrets direct access) |
| Pod 7 (Worker) | `chetak-worker-role` | S3 (write ML models, read data), Secrets Manager (read DB creds), ECR pull |
| Pod 8 (Simulation) | `chetak-simulation-role` | S3 (read historical data), ECR pull |
| Pod 9 (Frontend) | `chetak-frontend-role` | ECR pull only |
| Pod 10 (Monitoring) | `chetak-monitoring-role` | CloudWatch (write metrics), S3 (write logs), ECR pull |

### 2.3.3 Secrets Management

**Migrate from K8s Secrets to AWS Secrets Manager:**

| Secret | Current | Target | Rotation |
|--------|---------|--------|----------|
| Broker API credentials | K8s Secret (base64) | Secrets Manager (AES-256) | Manual (broker-imposed) |
| Database passwords | K8s Secret | Secrets Manager | Auto-rotate 90 days |
| JWT signing key | K8s Secret | Secrets Manager | Auto-rotate 30 days |
| Redis password | K8s Secret | Secrets Manager | Auto-rotate 90 days |
| Kafka SASL credentials | Inline config | Secrets Manager | Auto-rotate 90 days |

**Injection method:** Use [External Secrets Operator](https://external-secrets.io/) to sync Secrets Manager -> K8s Secrets automatically.

### 2.3.4 Cost Estimate (ap-south-1, Mumbai)

| Service | Instance/Config | Monthly Est. |
|---------|----------------|-------------|
| EKS Control Plane | 1 cluster | $73 |
| EKS Worker Nodes | 3x m5.xlarge (4 vCPU, 16 GB) | $345 |
| ElastiCache Redis | cache.r6g.large (2 vCPU, 13 GB) | $175 |
| Amazon MSK | kafka.m5.large, 1 broker | $180 |
| TimescaleDB (EBS) | 500 GB gp3 | $40 |
| ALB | 1 ALB + 10 LCU avg | $25 |
| ECR | 50 GB storage | $5 |
| Secrets Manager | 10 secrets | $4 |
| S3 (ML models + backups) | 100 GB | $2.5 |
| Data Transfer | 500 GB inter-AZ | $5 |
| **Total** | | **~$855/month** |

---

# Part 3: Security & Best Practices Audit

## 3.1 Backend (FastAPI -- Pod 5) Security Hardening

### 3.1.1 Security Headers

The following headers must be set by the FastAPI middleware (Pod 5) or Nginx (Pod 9):

```python
# services/backend/app/core/middleware.py

SECURITY_HEADERS = {
    # Prevent clickjacking
    "X-Frame-Options": "DENY",
    # Prevent MIME type sniffing
    "X-Content-Type-Options": "nosniff",
    # Control referrer information
    "Referrer-Policy": "strict-origin-when-cross-origin",
    # HSTS (only if HTTPS is enforced end-to-end)
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    # Disable powerful browser APIs not needed
    "Permissions-Policy": "geolocation=(), camera=(), microphone=(), payment=()",
    # Prevent XSS in legacy browsers
    "X-XSS-Protection": "1; mode=block",
}

@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    for header, value in SECURITY_HEADERS.items():
        response.headers[header] = value
    return response
```

### 3.1.2 CORS Configuration

```python
# services/backend/app/main.py
from fastapi.middleware.cors import CORSMiddleware

# Production: restrict to known frontend origin
ALLOWED_ORIGINS = [
    "https://chetak.trading",        # Production
    "http://localhost:5173",          # Dev (Vite)
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,     # NOT ["*"] in production
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],  # NOT ["*"]
    allow_headers=["Authorization", "Content-Type"],  # Explicit
    max_age=3600,                      # Cache preflight for 1 hour
)
```

### 3.1.3 Rate Limiting

```python
# Per-endpoint rate limiting (not just global)
RATE_LIMITS = {
    "/api/v1/auth/login": "5/minute",           # Brute-force protection
    "/api/v1/auth/pin-verify": "3/minute",       # PIN brute-force
    "/api/v1/trading/orders": "30/minute",       # Order placement
    "/api/v1/strategies": "60/minute",           # Strategy CRUD
    "/api/v1/backtest/run": "5/minute",          # CPU-intensive
    "default": "120/minute",                     # General API
}
```

### 3.1.4 Input Validation

```python
# All Pydantic schemas must use constrained types
from pydantic import BaseModel, Field, constr, conint, confloat

class PlaceOrderRequest(BaseModel):
    symbol: constr(pattern=r'^[A-Z]{1,20}$', max_length=20)  # No injection
    quantity: conint(gt=0, le=10000)                          # Bounded
    price: confloat(gt=0, le=1000000)                         # Bounded
    order_type: Literal["MARKET", "LIMIT", "SL", "SL-M"]     # Enum only
    product_type: Literal["MIS", "CNC", "NRML"]              # Enum only
```

### 3.1.5 JWT Security

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| Algorithm | HS256 (symmetric) or RS256 (asymmetric) | RS256 preferred for multi-service |
| Access token TTL | 15 minutes | Minimize window of compromise |
| Refresh token TTL | 7 days | Long enough for daily trading sessions |
| Token storage | HttpOnly + Secure + SameSite=Strict cookie | Not localStorage (XSS vulnerable) |
| Rotation | Refresh token rotated on each use | Detect token theft |

## 3.2 Frontend (React -- Pod 9) Security Hardening

### 3.2.1 Content Security Policy (CSP)

```nginx
# services/frontend/nginx.conf -- add to server block
add_header Content-Security-Policy "
    default-src 'self';
    script-src 'self';
    style-src 'self' 'unsafe-inline';
    img-src 'self' data: https:;
    connect-src 'self' wss://chetak.trading https://chetak.trading;
    font-src 'self';
    frame-ancestors 'none';
    base-uri 'self';
    form-action 'self';
" always;
```

### 3.2.2 Frontend Best Practices Checklist

- [x] React 18 with TypeScript (type safety)
- [ ] **Error Boundaries** -- wrap major sections (Dashboard, Charts, Orders)
- [ ] **No `dangerouslySetInnerHTML`** -- audit all components
- [ ] **No `eval()` or `Function()`** -- audit all code
- [ ] **WebSocket reconnection** -- exponential backoff with jitter
- [ ] **Source maps** -- `hidden-source-map` in production (upload to error tracker only)
- [ ] **Dependency audit** -- `npm audit` in CI pipeline
- [ ] **Bundle analysis** -- `vite-plugin-visualizer` to detect bloat
- [ ] **Passive event listeners** -- for scroll/touch handlers on charts
- [ ] **Global error handler** -- `window.addEventListener('unhandledrejection', ...)`

### 3.2.3 WebSocket Security

```typescript
// services/frontend/src/api/websocket.ts
const WS_CONFIG = {
  // Never send auth tokens in URL query params (visible in logs)
  // Send auth in first message after connection
  authMethod: "first-message",
  
  // Reconnection with exponential backoff + jitter
  reconnectBaseMs: 1000,
  reconnectMaxMs: 30000,
  reconnectJitterMs: 500,
  
  // Heartbeat to detect dead connections
  heartbeatIntervalMs: 15000,
  heartbeatTimeoutMs: 5000,
  
  // Message validation
  maxMessageSizeBytes: 65536,  // 64KB max
};
```

## 3.3 Nginx (Pod 9) Hardening

```nginx
# services/frontend/nginx.conf

# Hide server version
server_tokens off;

# Security headers (applied to all responses)
add_header X-Frame-Options "DENY" always;
add_header X-Content-Type-Options "nosniff" always;
add_header X-XSS-Protection "1; mode=block" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;
add_header Permissions-Policy "geolocation=(), camera=(), microphone=()" always;
add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;

# Rate limiting zones
limit_req_zone $binary_remote_addr zone=api:10m rate=60r/m;
limit_req_zone $binary_remote_addr zone=auth:10m rate=5r/m;

# Disable unused HTTP methods
if ($request_method !~ ^(GET|POST|PUT|DELETE|OPTIONS)$) {
    return 405;
}

# Limit request body size (prevent abuse)
client_max_body_size 10m;

# Timeouts
proxy_connect_timeout 10s;
proxy_read_timeout 60s;
proxy_send_timeout 60s;
```

## 3.4 Dependency Security

| Ecosystem | Tool | Frequency | CI Integration |
|-----------|------|-----------|---------------|
| Python (backend) | `pip-audit` | Every PR | `.github/workflows/ci.yml` |
| Python (backend) | `safety` | Weekly | Scheduled workflow |
| JavaScript (frontend) | `npm audit` | Every PR | `.github/workflows/ci.yml` |
| Docker images | `trivy` | Every build | Build pipeline |
| K8s manifests | `kubesec` | Every PR | `.github/workflows/ci.yml` |

---

# Part 4: Coding Guidelines & Standards

Based on Karpathy coding guidelines, adapted for the Chetak Trading Platform.

## 4.1 Core Principles

### Principle 1: Think Before Coding

- State assumptions explicitly in docstrings and PR descriptions
- If a function has multiple valid implementations, document why the chosen one was picked
- If a simpler approach exists, prefer it even if the complex one is "more correct"
- Push back on over-engineering -- this is a 10-pod system, not 100 pods

### Principle 2: Simplicity First

- No speculative abstractions. Build for today's 10-pod topology, not a hypothetical 50-pod future
- No "framework" code that wraps a single use case
- If a function body is <5 lines, it probably doesn't need its own file
- Target: senior engineer would say "this is clean, not over-complicated"

### Principle 3: Surgical Changes

- When fixing a bug, change only what's needed. Don't "improve" adjacent code
- Match the existing style of the file, even if you'd do it differently
- Remove imports/variables YOUR changes made unused. Don't clean pre-existing dead code

### Principle 4: Goal-Driven Execution

Every task should have a verifiable success criterion:

```
"Add order validation" → Write test for invalid orders, then make it pass
"Fix slippage calculation" → Write test reproducing the bug, then fix it
"Refactor risk checks" → Ensure all risk tests pass before AND after
```

## 4.2 Python Coding Standards (Backend: Pods 4-8)

### Type Hints (Mandatory)

```python
# All function signatures must have type hints
async def place_order(
    self,
    request: PlaceOrderRequest,
    user_id: int,
    *,
    idempotency_key: str | None = None,
) -> OrderAck:
    ...

# Use modern union syntax (Python 3.12+)
def get_broker(name: str) -> FyersBroker | ZerodhaBroker | None:
    ...
```

### Docstrings (Required for public APIs)

```python
def compute_sharpe_ratio(returns: np.ndarray, risk_free_rate: float = 0.05) -> float:
    """Compute annualized Sharpe ratio.
    
    Args:
        returns: Daily return series (fractional, not percentage).
        risk_free_rate: Annual risk-free rate. Default 5% (Indian T-bills).
    
    Returns:
        Annualized Sharpe ratio. Returns 0.0 if std is zero.
    
    Note:
        Uses 252 trading days for annualization (NSE/BSE calendar).
    """
```

### Error Handling

```python
# DO: Specific exceptions with context
class OrderRejectedError(Exception):
    def __init__(self, order_id: str, reason: str, risk_layer: int):
        self.order_id = order_id
        self.reason = reason
        self.risk_layer = risk_layer
        super().__init__(f"Order {order_id} rejected at Layer {risk_layer}: {reason}")

# DON'T: Bare except or generic Exception
try:
    result = await broker.place_order(order)
except Exception:  # BAD: swallows all errors
    pass

# DO: Catch specific, log, re-raise or handle
try:
    result = await broker.place_order(order)
except BrokerConnectionError as e:
    logger.error("broker_connection_failed", broker=broker.name, error=str(e))
    raise OrderRejectedError(order.id, "Broker unreachable", risk_layer=3) from e
```

### Logging

```python
# Use structured logging (JSON) with consistent field names
import structlog

logger = structlog.get_logger()

# DO: Structured with context
logger.info("order_placed", order_id=order.id, symbol=order.symbol, qty=order.quantity)

# DON'T: String formatting
logger.info(f"Placed order {order.id} for {order.symbol}")  # BAD: not structured
```

### Naming Conventions

| Entity | Convention | Example |
|--------|-----------|---------|
| Files | `snake_case.py` | `order_router.py` |
| Classes | `PascalCase` | `OrderLifecycleManager` |
| Functions | `snake_case` | `place_order()` |
| Constants | `UPPER_SNAKE` | `MAX_POSITION_SIZE` |
| Type aliases | `PascalCase` | `BrokerName = Literal["fyers", "zerodha"]` |
| Pydantic models | `PascalCase` + `Request`/`Response` suffix | `PlaceOrderRequest` |
| Test files | `test_<module>.py` | `test_order_router.py` |
| Test functions | `test_<behavior>` | `test_rejects_order_when_market_closed()` |

### Async Rules

```python
# Rule: If a function calls any async function, it MUST be async
# Rule: Never use sync I/O (requests, open()) in async context

# DO
async def fetch_positions(db: AsyncSession) -> list[Position]:
    result = await db.execute(select(Position))
    return result.scalars().all()

# DON'T: sync call in async context
async def fetch_data():
    response = requests.get(url)  # BAD: blocks event loop
```

## 4.3 TypeScript/React Coding Standards (Frontend: Pod 9)

### Component Structure

```typescript
// Functional components only (no class components)
// Props interface named <ComponentName>Props

interface OrderBookProps {
  symbol: string;
  maxDepth?: number;
}

export function OrderBook({ symbol, maxDepth = 10 }: OrderBookProps) {
  // 1. Hooks (state, effects, context)
  const [orders, setOrders] = useState<Order[]>([]);
  const { subscribe } = useWebSocket();
  
  // 2. Effects
  useEffect(() => {
    const unsub = subscribe(`orderbook:${symbol}`, setOrders);
    return unsub;  // Always clean up
  }, [symbol, subscribe]);
  
  // 3. Handlers
  const handleClick = useCallback((orderId: string) => {
    // ...
  }, []);
  
  // 4. Render
  return <div>...</div>;
}
```

### State Management (Zustand)

```typescript
// One store per domain, not one giant store
// stores/marketStore.ts -- Market Data domain
// stores/authStore.ts -- Identity domain
// stores/strategyStore.ts -- Strategy domain
```

## 4.4 Git Conventions

### Commit Message Format

```
<type>(<scope>): <description>

[optional body]

[optional footer]
```

**Types:** `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `perf`, `ci`
**Scopes:** `pod4`, `pod5`, `pod6`, `pod7`, `pod8`, `pod9`, `pod10`, `infra`, `shared`, `proto`

**Examples:**
```
feat(pod6): add trailing stop manager with ATR-based offset
fix(pod5): prevent duplicate order submission via idempotency key
refactor(shared): extract WalkForwardSplitter to chetak-strategies
test(pod5): add OMS integration test for bracket order flow
docs(design): update DOMAIN_GROUPING.md with common domain detection results
```

### Branch Naming

```
feature/<pod>-<description>     e.g., feature/pod6-trailing-stops
bugfix/<pod>-<description>      e.g., bugfix/pod5-duplicate-orders
refactor/<scope>-<description>  e.g., refactor/shared-config-common
```

## 4.5 Testing Standards

| Test Type | Location | Runner | Coverage Target |
|-----------|---------|--------|----------------|
| Unit | `services/<pod>/tests/unit/` | pytest | 80% per module |
| Integration | `services/<pod>/tests/integration/` | pytest + testcontainers | Key flows |
| E2E | `tests/e2e/` | pytest | Critical paths |
| Architecture | `tests/architecture/` | pytest (AST-based) | Domain boundaries |
| Parity | `packages/chetak-features/tests/` | pytest | 100% (ML features) |

### Test Naming

```python
# Pattern: test_<action>_<condition>_<expected_result>
def test_place_order_when_market_closed_raises_rejection():
def test_fill_tracker_deduplicates_identical_fills():
def test_circuit_breaker_opens_after_5_consecutive_failures():
```

---

# Consolidated Action Items

## Priority: High (Before Implementation)

| # | Action | Source | Effort | Impact |
|---|--------|--------|--------|--------|
| A1 | Create `chetak-config-common` package (base settings + health router + metric helpers) | Part 1 (C1-C3) | 1 day | Eliminates ~500 lines of cross-pod duplication |
| A2 | Configure AWS Secrets Manager + External Secrets Operator for broker credentials | Part 2 (2.3.3) | 1 day | Eliminates plaintext secrets in K8s |
| A3 | Add security headers middleware to FastAPI (Pod 5) | Part 3 (3.1.1) | 0.5 day | Prevents clickjacking, XSS, MIME sniffing |
| A4 | Configure CSP header in Nginx (Pod 9) | Part 3 (3.2.1) | 0.5 day | Prevents XSS, data injection |
| A5 | Add `pip-audit` + `npm audit` + `trivy` to CI pipeline | Part 3 (3.4) | 0.5 day | Catches vulnerable dependencies |

## Priority: Medium (During Implementation)

| # | Action | Source | Effort | Impact |
|---|--------|--------|--------|--------|
| A6 | Extract `WalkForwardSplitter` + `PerformanceCalculator` to `chetak-strategies` | Part 1 (C5-C6) | 1 day | Reduces Pod 7/Pod 8 duplication |
| A7 | Verify Pod 6 circuit breaker can reuse `chetak-broker-common` base class | Part 1 (C4) | 0.5 day | Reduces 150+ lines duplication |
| A8 | Configure IRSA (IAM Roles for Service Accounts) per pod in EKS | Part 2 (2.3.2) | 2 days | Zero shared credentials, least privilege |
| A9 | Configure Nginx rate limiting zones (auth, API, backtest) | Part 3 (3.3) | 0.5 day | Brute-force and abuse protection |
| A10 | Set up Error Boundaries in React (Dashboard, Charts, Orders sections) | Part 3 (3.2.2) | 0.5 day | Graceful UI degradation |

## Priority: Low (Post-Launch Hardening)

| # | Action | Source | Effort | Impact |
|---|--------|--------|--------|--------|
| A11 | Migrate to Amazon MSK from self-managed Kafka | Part 2 (2.1) | 2 days | Reduced operational burden |
| A12 | Migrate to ElastiCache Redis from self-managed | Part 2 (2.1) | 1 day | Automatic failover, monitoring |
| A13 | Add `kubesec` K8s manifest scanning to CI | Part 3 (3.4) | 0.5 day | Catches misconfigurations |
| A14 | Implement JWT refresh token rotation | Part 3 (3.1.5) | 1 day | Detect token theft |

---

## Validation Checklist

### Component Common Domain Detection
- [x] Scanned all 106 components for common namespace patterns
- [x] Identified 6 common patterns (config, health, metrics, circuit breaker, walk-forward, performance)
- [x] Classified each as domain vs infrastructure
- [x] Calculated coupling impact (before/after CA)
- [x] Recommended consolidation approach with code samples

### AWS Cloud Architecture
- [x] Evaluated all 10 pods against AWS managed alternatives
- [x] Produced service selection matrix with rationale
- [x] Designed VPC network architecture with subnet segmentation
- [x] Defined IRSA roles per pod (least privilege)
- [x] Documented secrets management migration plan
- [x] Estimated monthly cost ($855/month for ap-south-1)

### Security & Best Practices
- [x] Security headers defined (X-Frame-Options, CSP, HSTS, etc.)
- [x] CORS configured for known origins only
- [x] Rate limiting per endpoint type
- [x] Input validation with constrained Pydantic types
- [x] JWT security parameters documented
- [x] Nginx hardening configuration
- [x] Dependency scanning tools identified for CI

### Coding Guidelines
- [x] 4 core principles documented (Think, Simplicity, Surgical, Goal-Driven)
- [x] Python standards (type hints, docstrings, async rules, naming)
- [x] TypeScript/React standards (functional components, Zustand stores)
- [x] Git conventions (commit format, branch naming)
- [x] Testing standards (naming, coverage targets, test types)
