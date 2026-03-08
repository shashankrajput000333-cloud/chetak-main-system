> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 📊 Grafana Trading Dashboard Setup

**Date**: 2024-12-19  
**Status**: ✅ **Configured**

---

## 🎯 Trading Dashboards Available

### 1. Trading Dashboard (New)
**File**: `monitoring/grafana/dashboards/trading-dashboard.json`

**Panels**:
- Portfolio Value (Real-time)
- Total P&L (Real-time)
- Daily P&L (Real-time)
- Active Positions Count
- Order Rate (Last 5m)
- Order Execution Latency (P50, P95)
- P&L Over Time (Total, Daily, Realized, Unrealized)
- Order Status Distribution (Pie Chart)
- Broker Connection Status (Table)
- API Call Rate

**Access**: Grafana → Dashboards → Trading Dashboard

### 2. Trading System Overview
**File**: `monitoring/grafana/dashboards/trading-system-overview.json`

**Panels**:
- Order Rate
- Order Execution Latency
- Active Positions
- Network Latency
- WebSocket Status
- API Call Rate
- Cache Performance
- System Resources

### 3. HFT Performance Metrics
**File**: `monitoring/grafana/dashboards/hft-performance.json`

**Panels**:
- Order Execution Latency (P50, P95, P99)
- WebSocket vs API Data Source
- Cache Performance
- Order Fill Time
- Rate Limit Usage
- Throughput

---

## 🔧 Setup Instructions

### 1. Access Grafana

1. Open http://localhost:3001
2. Login with:
   - **Username**: `admin`
   - **Password**: `admin123`

### 2. Verify Data Sources

Dashboards should automatically load. If not:

1. Go to **Configuration → Data Sources**
2. Verify **Prometheus** is configured:
   - **URL**: `http://prometheus:9090`
   - **Access**: Server (default)
3. Verify **Loki** is configured:
   - **URL**: `http://loki:3100`
   - **Access**: Server (default)

### 3. View Dashboards

1. Go to **Dashboards → Browse**
2. You should see:
   - **Trading Dashboard** (New - P&L focused)
   - **Trading System Overview** (System metrics)
   - **HFT Performance Metrics** (Performance focused)

### 4. Configure Refresh Rate

Dashboards are set to refresh every **5 seconds** by default. You can change this:
- Click the refresh icon in the top right
- Select: 5s, 10s, 30s, 1m, 5m, etc.

---

## 📈 Metrics Available

### Trading Metrics
- `portfolio_value` - Current portfolio value
- `total_pnl` - Total profit/loss
- `daily_pnl` - Daily profit/loss
- `realized_pnl` - Realized profit/loss
- `unrealized_pnl` - Unrealized profit/loss
- `active_positions` - Number of active positions

### Order Metrics
- `orders_total` - Total orders (by broker, status, side)
- `order_execution_latency_seconds` - Order execution latency histogram
- `order_fill_time_seconds` - Order fill time histogram

### System Metrics
- `websocket_connected` - WebSocket connection status (0/1)
- `network_latency_seconds` - Network latency to brokers
- `api_calls_total` - Total API calls (by broker, endpoint)
- `cache_hits_total` - Cache hits
- `cache_misses_total` - Cache misses

---

## 🎨 Customizing Dashboards

### Add New Panel

1. Open a dashboard
2. Click **Add → Visualization**
3. Select **Prometheus** as data source
4. Enter PromQL query:
   ```promql
   # Example: Portfolio value over time
   portfolio_value
   
   # Example: Order rate
   rate(orders_total[5m])
   ```
5. Configure visualization type (Graph, Stat, Table, etc.)
6. Click **Apply**

### Export Dashboard

1. Open dashboard
2. Click **Settings** (gear icon)
3. Click **JSON Model**
4. Copy JSON and save to `monitoring/grafana/dashboards/`

### Import Dashboard

1. Go to **Dashboards → Import**
2. Upload JSON file or paste JSON
3. Select data source (Prometheus)
4. Click **Import**

---

## 🔍 Example Queries

### Portfolio Metrics
```promql
# Portfolio value
portfolio_value

# Total P&L
total_pnl

# Daily P&L
daily_pnl

# P&L percentage
(total_pnl / portfolio_value) * 100
```

### Order Metrics
```promql
# Order rate
rate(orders_total[5m])

# Order execution latency (P95)
histogram_quantile(0.95, order_execution_latency_seconds_bucket)

# Order status breakdown
sum by (status) (orders_total)
```

### System Metrics
```promql
# WebSocket connection status
websocket_connected

# Network latency (P95)
histogram_quantile(0.95, network_latency_seconds_bucket)

# API call rate
rate(api_calls_total[5m])
```

---

## 🚨 Alerts Setup

### Create Alert

1. Go to **Alerting → Alert Rules**
2. Click **New Alert Rule**
3. Configure:
   - **Name**: e.g., "High Order Latency"
   - **Query**: `histogram_quantile(0.95, order_execution_latency_seconds_bucket) > 1`
   - **Condition**: When value is above threshold
   - **Threshold**: 1 second
4. Configure notification channel
5. Save

### Alert Examples

**High Order Latency**:
```promql
histogram_quantile(0.95, order_execution_latency_seconds_bucket) > 1
```

**Broker Disconnected**:
```promql
websocket_connected == 0
```

**High Error Rate**:
```promql
rate(api_calls_total{status="error"}[5m]) > 10
```

---

## 📝 Dashboard Files

All dashboards are stored in:
- `monitoring/grafana/dashboards/trading-dashboard.json` (New)
- `monitoring/grafana/dashboards/trading-system-overview.json`
- `monitoring/grafana/dashboards/hft-performance.json`

These are automatically loaded by Grafana via provisioning.

---

## ✅ Verification

After setup, verify:

1. ✅ Grafana accessible at http://localhost:3001
2. ✅ Prometheus data source configured
3. ✅ Loki data source configured
4. ✅ Trading Dashboard visible
5. ✅ Metrics showing data (if backend is running)
6. ✅ Refresh working (5s interval)

---

**Status**: ✅ **Grafana Trading Dashboards Configured**

Access the professional trading UI at: http://localhost:3000/trading
