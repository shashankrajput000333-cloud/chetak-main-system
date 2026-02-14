# System Design Documentation

## High Level Design (HLD)

### System Overview
Cloud-native, microservices-based trading platform for Indian stock market (NSE/BSE) with horizontal scalability, fault tolerance, and high availability.

### Architecture Pattern
**Microservices + Event-Driven Architecture**

```
┌─────────────────────────────────────────────────────────────────┐
│                         Client Layer                            │
│  Web Browser (React SPA) | Mobile App | API Clients           │
└────────────────────────────┬──────────────────────────────────┘
                              │ HTTPS/WSS
┌─────────────────────────────┴──────────────────────────────────┐
│                      API Gateway Layer                          │
│  Nginx (Reverse Proxy) | Load Balancer | Rate Limiting        │
└────────────────────────────┬──────────────────────────────────┘
                              │
┌─────────────────────────────┴──────────────────────────────────┐
│                    Application Services Layer                   │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │  API Service │  │ Auth Service │  │  WebSocket   │        │
│  │  (FastAPI)   │  │  (JWT)       │  │  Service    │        │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘        │
│         │                 │                 │                 │
└─────────┼─────────────────┼─────────────────┼─────────────────┘
          │                 │                 │
┌─────────▼─────────────────▼─────────────────▼─────────────────┐
│                    Business Logic Layer                        │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │ Trading      │  │ Backtesting  │  │ Strategy     │        │
│  │ Engine       │  │ Engine       │  │ Engine       │        │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘        │
│         │                 │                 │                 │
└─────────┼─────────────────┼─────────────────┼─────────────────┘
          │                 │                 │
┌─────────▼─────────────────▼─────────────────▼─────────────────┐
│                    Message Queue Layer                         │
│              Redis (Pub/Sub + Task Queue)                      │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐      │
│  │ Orders   │  │ Backtest │  │ Reports  │  │ Strategy │      │
│  │ Queue    │  │ Queue    │  │ Queue    │  │ Queue    │      │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘      │
└─────────┬─────────────────────────────────────────────────────┘
          │
┌─────────▼─────────────────────────────────────────────────────┐
│                    Worker Services Layer                      │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │ Celery       │  │ Celery       │  │ Celery       │        │
│  │ Worker       │  │ Worker       │  │ Worker       │        │
│  │ (Orders)     │  │ (Backtest)  │  │ (Reports)   │        │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘        │
└─────────┼─────────────────┼─────────────────┼─────────────────┘
          │                 │                 │
┌─────────▼─────────────────▼─────────────────▼─────────────────┐
│                    Data & External Services                    │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │ PostgreSQL   │  │ Redis Cache  │  │ Broker APIs  │        │
│  │ (Primary DB) │  │ (State)      │  │ (External)   │        │
│  └──────────────┘  └──────────────┘  └──────────────┘        │
└───────────────────────────────────────────────────────────────┘
```

### Key Design Decisions

#### 1. Microservices Architecture
**Rationale:** 
- Independent scaling of components
- Fault isolation
- Technology diversity
- Team autonomy

**Services:**
- API Service (FastAPI)
- Worker Services (Celery)
- Auth Service (JWT)
- WebSocket Service (Real-time updates)

#### 2. Event-Driven Communication
**Rationale:**
- Decoupling between services
- Async processing
- Scalability
- Resilience

**Implementation:**
- Redis Pub/Sub for events
- Celery for task queues
- WebSocket for real-time updates

#### 3. Cloud-Native Design
**Principles:**
- **12-Factor App**: Configuration via environment variables
- **Stateless Services**: No local state, use Redis/Database
- **Health Checks**: All services expose health endpoints
- **Graceful Shutdown**: Proper cleanup on termination
- **Horizontal Scaling**: Stateless design enables easy scaling
- **Service Discovery**: Docker DNS for container networking

#### 4. Data Architecture
**Pattern:** CQRS (Command Query Responsibility Segregation)
- **Commands**: Write operations (orders, positions) → PostgreSQL
- **Queries**: Read operations → Redis cache + PostgreSQL
- **Events**: State changes → Redis Pub/Sub → Workers

#### 5. Security Architecture
**Layers:**
1. **Network**: Docker networks, firewall rules
2. **Transport**: HTTPS/TLS encryption
3. **Authentication**: JWT tokens with refresh mechanism
4. **Authorization**: Role-based access control
5. **Data**: Encryption at rest, secure credential storage

### Scalability Design

#### Horizontal Scaling
- **API Servers**: Stateless, scale based on CPU/memory
- **Workers**: Scale based on queue depth
- **Database**: Read replicas for read scaling
- **Cache**: Redis Cluster for distributed caching

#### Auto-Scaling Strategy
- **ECS/EKS**: Auto-scale based on CPU (70%) and memory (80%)
- **Workers**: Scale based on queue depth (>100 tasks)
- **Database**: RDS auto-scaling based on connections/CPU

### Reliability Design

#### Fault Tolerance
- **Circuit Breaker**: Prevent cascading failures
- **Retry Logic**: Exponential backoff for transient failures
- **Fallback**: Alternative brokers on failure
- **Health Checks**: Automatic service recovery

#### High Availability
- **Multi-AZ Deployment**: Services across availability zones
- **Database Replication**: Primary + Read replicas
- **Redis Sentinel**: High availability for cache
- **Load Balancing**: Distribute traffic across instances

### Performance Design

#### Latency Targets
- **API Response**: < 10ms (with async messaging)
- **Order Execution**: < 50ms (HFT mode)
- **WebSocket Latency**: < 10ms
- **Database Query**: < 5ms (with caching)

#### Throughput Targets
- **API Requests**: 1000+ req/s per instance
- **Order Processing**: 100+ orders/s per worker
- **WebSocket Connections**: 10,000+ concurrent

## Low Level Design (LLD)

### Component Details

#### 1. API Service (FastAPI)

**Structure:**
```
app/
├── api/v1/
│   ├── endpoints/          # REST endpoints
│   │   ├── auth.py         # Authentication
│   │   ├── orders.py       # Order management
│   │   ├── strategies.py   # Strategy management
│   │   └── ...
│   └── router.py           # Route aggregation
├── core/
│   ├── config.py           # Configuration (Pydantic Settings)
│   ├── database.py         # Database connection (SQLAlchemy)
│   ├── security.py         # Auth utilities (JWT, bcrypt)
│   └── auth.py             # Auth dependencies
├── brokers/                # Broker abstraction
│   ├── base.py             # BaseBroker interface
│   ├── factory.py         # Broker factory
│   └── implementations/   # Specific brokers
├── strategies/              # Strategy engine
├── order_management/       # Order lifecycle
└── tasks/                  # Celery task definitions
```

**Key Classes:**
- `BaseBroker`: Abstract base for all brokers
- `OrderRequest`: Standardized order model
- `StrategyEngine`: Strategy execution engine
- `OrderManager`: Order lifecycle management

#### 2. Authentication System

**Flow:**
```
User Login
    ↓
POST /api/v1/auth/login-pin
    ↓
Verify username == ADMIN_USERNAME
    ↓
Get user from database
    ↓
Verify PIN with bcrypt
    ↓
Generate JWT tokens (access + refresh)
    ↓
Return tokens
    ↓
Frontend stores in localStorage
    ↓
Subsequent requests include Bearer token
    ↓
API validates token via get_current_user()
```

**Components:**
- `init_admin.py`: Admin user initialization
- `security.py`: Password hashing (bcrypt), JWT generation
- `auth.py`: Token validation, user retrieval
- `auth.py` (endpoints): Login/logout endpoints

**PIN Authentication:**
- Single-user mode (PIN_AUTH_ENABLED=true)
- PIN stored as bcrypt hash
- Auto-syncs with environment variable on startup
- Reset script available: `scripts/reset_admin_pin.py`

#### 3. Message Queue System

**Architecture:**
```
API Endpoint
    ↓
Create task (Celery)
    ↓
Queue in Redis
    ↓
Celery Worker picks up
    ↓
Execute task
    ↓
Update database
    ↓
Publish event (optional)
    ↓
WebSocket notification
```

**Task Types:**
- `order_tasks`: Order execution
- `backtest_tasks`: Backtesting
- `report_tasks`: Report generation
- `strategy_tasks`: Strategy execution
- `notification_tasks`: Notifications

**Queues:**
- `orders`: Order execution tasks
- `backtesting`: Backtest tasks
- `reports`: Report generation
- `strategies`: Strategy tasks
- `notifications`: Notification tasks

#### 4. Database Design

**Schema:**
- `users`: User accounts
- `strategies`: Trading strategies
- `orders`: Order records
- `positions`: Position tracking
- `trades`: Trade history
- `backtests`: Backtest results
- `instruments`: Market instruments

**Relationships:**
- User → Strategies (1:N)
- Strategy → Orders (1:N)
- Order → Trades (1:N)
- User → Positions (1:N)

#### 5. Frontend Architecture

**Structure:**
```
src/
├── pages/                  # Page components
│   ├── auth/              # Login/Register
│   ├── dashboard/         # Dashboard
│   ├── strategies/        # Strategy management
│   └── ...
├── components/            # Reusable components
│   ├── layout/           # Layout components
│   ├── common/           # Common components
│   └── ...
├── stores/               # State management (Zustand)
│   └── authStore.ts      # Authentication state
├── api/                  # API client
│   ├── client.ts        # Axios configuration
│   └── endpoints.ts     # API endpoints
└── utils/               # Utilities
```

**State Management:**
- Zustand for global state
- React Query for server state
- LocalStorage persistence for auth

**Routing:**
- React Router for navigation
- PrivateRoute for protected routes
- Route-based code splitting (future)

### Data Flow Diagrams

#### Order Execution Flow
```
1. Client → POST /api/v1/orders
2. API → Validate request
3. API → Create order record (status: PENDING)
4. API → Queue Celery task
5. API → Return 202 Accepted (immediate)
6. Worker → Pick up task
7. Worker → Get broker instance
8. Worker → Execute order via broker API
9. Worker → Update order status
10. Worker → Publish WebSocket event
11. Frontend → Receive update via WebSocket
12. Frontend → Update UI
```

#### Authentication Flow
```
1. User → Enter username + PIN
2. Frontend → POST /api/v1/auth/login-pin
3. Backend → Verify credentials
4. Backend → Generate JWT tokens
5. Backend → Return tokens
6. Frontend → Store tokens in Zustand store
7. Frontend → Set isAuthenticated = true
8. Frontend → Navigate to dashboard
9. Frontend → Include Bearer token in requests
10. Backend → Validate token on each request
```

### Error Handling Strategy

#### Backend
- **Validation Errors**: Pydantic validation → 422 Unprocessable Entity
- **Authentication Errors**: Invalid token → 401 Unauthorized
- **Authorization Errors**: Insufficient permissions → 403 Forbidden
- **Not Found**: Resource not found → 404 Not Found
- **Business Logic Errors**: Custom exceptions → 400 Bad Request
- **Server Errors**: Unhandled exceptions → 500 Internal Server Error

#### Frontend
- **Network Errors**: Retry with exponential backoff
- **401 Errors**: Refresh token or redirect to login
- **403 Errors**: Show permission denied message
- **Validation Errors**: Display field-level errors
- **Server Errors**: Show user-friendly error message

### Caching Strategy

#### Redis Cache
- **User Sessions**: JWT refresh tokens
- **Market Data**: Recent quotes (TTL: 1 minute)
- **Instruments**: Instrument metadata (TTL: 1 hour)
- **Strategy Results**: Recent strategy outputs (TTL: 5 minutes)

#### Application Cache
- **Broker Instances**: Cached broker connections
- **Configuration**: Settings cached in memory

### Monitoring & Observability

#### Metrics
- **API Metrics**: Request count, latency, error rate
- **Order Metrics**: Execution time, fill rate, slippage
- **System Metrics**: CPU, memory, disk usage
- **Broker Metrics**: API latency, success rate

#### Logging
- **Structured Logging**: JSON format for parsing
- **Log Levels**: DEBUG, INFO, WARNING, ERROR
- **Log Aggregation**: CloudWatch / ELK Stack

#### Tracing
- **Request Tracing**: Correlation IDs
- **Distributed Tracing**: Track requests across services

### Security Design

#### Authentication
- **JWT Tokens**: Access token (30 min) + Refresh token (7 days)
- **PIN Authentication**: Single-user mode with bcrypt hashing
- **Token Storage**: HttpOnly cookies (future) or localStorage

#### Authorization
- **Role-Based**: User roles (admin, user)
- **Resource-Based**: User-specific resources

#### Data Protection
- **Encryption at Rest**: Database encryption
- **Encryption in Transit**: TLS/HTTPS
- **Credential Storage**: Environment variables, secrets manager

### Deployment Architecture

#### Containerization
- **Multi-stage Builds**: Optimized image sizes
- **Layer Caching**: Faster rebuilds
- **Health Checks**: Container health monitoring

#### Orchestration
- **Docker Compose**: Local development
- **ECS/EKS**: Production deployment
- **Service Discovery**: Docker DNS / Kubernetes DNS

#### CI/CD Pipeline
```
Git Push
    ↓
GitHub Actions Trigger
    ↓
Run Tests
    ↓
Build Docker Images
    ↓
Push to ECR
    ↓
Deploy to ECS/EKS
    ↓
Health Check
    ↓
Rollback on Failure
```

### Cloud-Ready Features

#### Configuration Management
- **Environment Variables**: 12-factor app principle
- **Config Files**: Fallback for local development
- **Secrets Management**: AWS Secrets Manager / Parameter Store

#### Service Discovery
- **Docker DNS**: Container name resolution
- **Nginx Resolver**: Dynamic DNS resolution for proxy

#### Health Checks
- **Liveness**: Service is running
- **Readiness**: Service is ready to accept traffic
- **Startup**: Service has started successfully

#### Graceful Shutdown
- **Signal Handling**: SIGTERM/SIGINT
- **Connection Draining**: Wait for in-flight requests
- **Task Completion**: Wait for Celery tasks

#### Auto-Scaling
- **Metrics-Based**: CPU, memory, queue depth
- **Predictive**: ML-based scaling (future)
- **Scheduled**: Time-based scaling

### Best Practices Implementation

#### Code Quality
- **Type Hints**: Full type annotation (Python)
- **TypeScript**: Strict type checking (Frontend)
- **Linting**: flake8, mypy, ESLint
- **Formatting**: black, isort, Prettier

#### Testing
- **Unit Tests**: pytest for backend, Jest for frontend
- **Integration Tests**: API endpoint testing
- **E2E Tests**: Playwright / Cypress (future)

#### Documentation
- **API Docs**: OpenAPI/Swagger (FastAPI auto-generated)
- **Code Docs**: Docstrings, JSDoc
- **Architecture Docs**: HLD/LLD (this document)

#### Version Control
- **Git Flow**: Feature branches, PR reviews
- **Semantic Versioning**: Version tagging
- **Changelog**: Track changes

---

## Change Log

All changes are tracked here. This replaces individual fix documentation files.

### 2026-01-18 - Comprehensive Security & Authentication Fixes

#### Critical Token Validation Fix ✅
- **ROOT CAUSE FIXED**: Token validation was failing because `python-jose` requires `sub` claim to be a string
  - Convert `sub` to string when creating tokens
  - Convert `sub` back to int when querying database
  - Token creation and validation now work correctly
  - Verified with test: Token created → Decoded → Verified ✅

#### Authentication System
- **Fixed**: PIN authentication implementation
  - Added auto-sync admin PIN on startup (`init_admin.py`)
  - Fixed password verification logic (`security.py`)
  - Added PIN reset script (`scripts/reset_admin_pin.py`)
  - Improved error messages for better debugging
- **Fixed**: Frontend API client configuration
  - Fixed API base URL for production (relative paths via nginx proxy)
  - Changed from `import.meta.env.DEV` to `import.meta.env.MODE === 'development'`
  - Improved error handling and user feedback
- **Enhanced**: Login page redesign
  - Beautiful HFT trading logo
  - PIN-only input (removed username field)
  - User display: "Welcome back, Shashank Rajput"
  - Modern, professional design with gradient background

#### Security Enhancements ✅
- **Added**: Rate limiting and brute force protection
  - Maximum 5 failed login attempts
  - 5-minute lockout period
  - IP-based tracking
  - Automatic cleanup of old attempts
- **Added**: Input validation
  - SQL injection pattern detection
  - XSS prevention
  - Length limits on all inputs
  - Type validation
- **Added**: Security headers middleware
  - X-Content-Type-Options: nosniff
  - X-Frame-Options: DENY
  - X-XSS-Protection: 1; mode=block
  - Referrer-Policy: strict-origin-when-cross-origin
  - Strict-Transport-Security (HTTPS ready)
  - Content-Security-Policy
- **Added**: HTTPS configuration
  - SSL/TLS configuration (`nginx/nginx-https.conf`)
  - HTTP to HTTPS redirect
  - Certificate management guide
  - Security headers for HTTPS

#### Infrastructure
- **Fixed**: Nginx Bad Gateway error
  - Added DNS resolver (`resolver 127.0.0.11`) for dynamic backend IP resolution
  - Fixed proxy configuration with variable-based backend URL (`$backend_url`)
  - Added proxy timeouts (60s connect/send/read)
  - Ensures nginx resolves backend hostname on each request
- **Fixed**: Celery import errors
  - Fixed `BacktestingEngine` import (renamed to `BacktestEngine`)
  - Added missing `flower==2.0.1` package to requirements.txt
  - Fixed environment variables for Celery services (added `REDIS_URL`, `PIN_AUTH_ENABLED`)

#### System Startup
- **Fixed**: Admin user initialization
  - Auto-creates admin user on first startup
  - Auto-updates PIN if changed in environment variable
  - Improved error handling and logging
- **Fixed**: Network monitoring errors
  - Improved error handling to prevent crashes
  - Non-critical failures don't stop application
  - Added `return_exceptions=True` to `asyncio.gather()`

#### Code Quality Improvements
- **Fixed**: Import errors across codebase
  - Standardized `OrderRequest` usage (replaced `Order`)
  - Fixed async/await issues
  - Added missing type hints
- **Fixed**: Frontend state management
  - Improved Zustand persist hydration
  - Enhanced PrivateRoute authentication check
  - Added better error boundaries

### 2026-01-17 - Initial System Implementation
- Multi-broker integration (Zerodha, Fyers, Shoonya, Upstox)
- Async messaging system (Celery + Redis)
- Frontend application (React + TypeScript)
- Docker containerization
- Backtesting framework
- Paper trading engine
- Order management system
- Monitoring and logging
- Reporting system
