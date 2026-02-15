# Chetak HFT Algo - Documentation

**Last Updated:** 2026-02-16 · **QCLAW v2.0**

## Quick Links

| Document | Description |
|----------|-------------|
| [../ARCHITECTURE.md](../ARCHITECTURE.md) | **System architecture (start here)** |
| [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md) | Detailed HLD/LLD documentation |
| [STATUS.md](STATUS.md) | Current project status |
| [TESTING.md](TESTING.md) | Testing guide |
| [DOCKER_RUNNING_GUIDE.md](DOCKER_RUNNING_GUIDE.md) | Docker setup guide |
| [MOCK_DATA_GUIDE.md](MOCK_DATA_GUIDE.md) | Mock data setup |
| [PAPER_TRADING_QUICK_START.md](PAPER_TRADING_QUICK_START.md) | Paper trading guide |

### QCLAW v2.0 Architecture Docs

| Document | Description |
|----------|-------------|
| [design/SYSTEM_ARCHITECTURE.md](design/SYSTEM_ARCHITECTURE.md) | v3.0 — 10-pod topology + Event Sourcing |
| [design/OMS_ARCHITECTURE.md](design/OMS_ARCHITECTURE.md) | v2.0 — OMS + EventPublisher + CQRS |
| [design/WORKER_ARCHITECTURE.md](design/WORKER_ARCHITECTURE.md) | v2.0 — projection + compliance workers |
| [../CHANGELOG.md](../CHANGELOG.md) | v2.0.0 release notes |

---

## System Overview

Chetak HFT Algo is a comprehensive trading platform for the Indian stock market (NSE/BSE) featuring:

- **QCLAW Architecture**: Event Sourcing (Kafka) + CQRS (Redis) + SEBI Compliance

- **Bot Management**: Create, deploy, and monitor multiple trading bots
- **Strategy Marketplace**: Pre-built strategies for easy deployment
- **Historical Data Management**: TimescaleDB-powered data storage
- **Multi-Broker Support**: Fyers (auto-login), Zerodha, Upstox, Shoonya
- **Real-Time Backtesting**: Historical simulation with performance metrics
- **Professional UI**: Modern React dashboard with TradingView charts

---

## Component Documentation

### Frontend Components

| Category | Components |
|----------|------------|
| **Layout** | Layout, Header, BrokerStatusIndicator |
| **Dashboard** | HFTDashboard, MarketDataPanel, OrderBookVisualization, PNLPanel |
| **Trading** | AdvancedOrderPanel, MarketWatch, MarketDepth, TimeAndSales |
| **Charts** | AdvancedTradingChart, TradingChart |
| **Backtest** | EquityCurveChart, PerformanceMetrics, TradeList |
| **Bot Management** | BotCard, BotCreationWizard, BotPerformanceChart |
| **Marketplace** | StrategyCard, StrategyComparison |

### Backend Services

| Category | Services |
|----------|----------|
| **Core** | config, database, auth, celery_app, monitoring |
| **Brokers** | fyers, zerodha, upstox, shoonya, mock_broker |
| **Services** | historical_data_service, bot_service, strategy_marketplace_service |
| **Strategies** | base, strategy_engine, ema_crossover, momentum_intraday |
| **Tasks** | order_tasks, backtest_tasks, data_download_tasks, report_tasks |

### API Endpoints

| Category | Prefix | Key Endpoints |
|----------|--------|---------------|
| **Auth** | `/api/v1/auth` | login-pin, logout, me |
| **Bots** | `/api/v1/bots` | CRUD, start, stop, performance |
| **Marketplace** | `/api/v1/marketplace` | strategies, deploy, categories |
| **Backtest** | `/api/v1/backtest` | create, results, list |
| **Data Mgmt** | `/api/v1/data-management` | summary, presets, download, progress |
| **Trading** | `/api/v1/trading` | orders, positions, portfolio |
| **Market Data** | `/api/v1/market-data` | quote, historical, orderbook |

---

## Directory Structure

```
chetak-hft-algo/
├── ARCHITECTURE.md           # Main architecture documentation
├── README.md                 # Project readme
├── docker-compose.yml        # Docker services configuration
│
├── frontend/                 # React TypeScript frontend
│   ├── src/
│   │   ├── components/       # Reusable UI components
│   │   │   ├── common/       # Shared components
│   │   │   ├── dashboard/    # Dashboard widgets
│   │   │   ├── trading/      # Trading components
│   │   │   ├── backtest/     # Backtest visualization
│   │   │   └── hybrid-bot/   # Bot management
│   │   ├── pages/            # Page components
│   │   ├── hooks/            # Custom React hooks
│   │   ├── stores/           # Zustand state stores
│   │   └── api/              # API service clients
│   └── package.json
│
├── backend/                  # FastAPI Python backend
│   ├── app/
│   │   ├── api/v1/           # API endpoints
│   │   ├── brokers/          # Broker integrations
│   │   ├── core/             # Core services
│   │   ├── models/           # Database models
│   │   ├── services/         # Business services
│   │   ├── strategies/       # Trading strategies
│   │   └── tasks/            # Celery tasks
│   ├── alembic/              # Database migrations
│   └── requirements.txt
│
├── monitoring/               # Grafana, Prometheus config
└── docs/                     # Documentation
```

---

## Feature Documentation

### Data Management
- [Historical Data Guide](TESTING_AND_DATA_MANAGEMENT.md) - Data download and storage
- [Mock Data Guide](MOCK_DATA_GUIDE.md) - Using mock data for development

### Trading
- [Paper Trading Quick Start](PAPER_TRADING_QUICK_START.md) - Paper trading setup
- [Fyers Integration](FYERS_IMPLEMENTATION_SUMMARY.md) - Fyers broker setup

### Deployment
- [Docker Running Guide](DOCKER_RUNNING_GUIDE.md) - Local Docker setup
- [AWS Deployment](AWS_CLOUD_DEPLOYMENT_PLAN.md) - Cloud deployment guide

### Development
- [Testing Guide](TESTING.md) - Running tests
- [Single Developer Setup](SINGLE_DEVELOPER_SETUP.md) - Development environment

---

## Archived Documentation

Old status files and duplicates have been moved to `docs/archive/` for reference.

---

## Contributing

When adding new documentation:
1. Check if a similar document exists
2. Update existing documents rather than creating duplicates
3. Use clear, descriptive filenames
4. Include a "Last Updated" date
5. Link from this README for discoverability
