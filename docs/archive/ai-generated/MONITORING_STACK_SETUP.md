> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Monitoring Stack Setup Guide

## Date: 2024-12-19

## Overview

Complete monitoring and observability stack integrated:
- ✅ **Prometheus** - Metrics collection
- ✅ **Grafana** - Visualization and dashboards
- ✅ **Loki** - Log aggregation
- ✅ **Promtail** - Log shipper
- ✅ **AlertManager** - Alert management

---

## Quick Start

### 1. Start All Services

```bash
# Start monitoring stack
docker-compose up -d prometheus grafana loki promtail alertmanager

# Or start everything
docker-compose up -d
```

### 2. Access Dashboards

| Service | URL | Credentials |
|---------|-----|-------------|
| Grafana | http://localhost:3001 | admin / admin123 |
| Prometheus | http://localhost:9090 | - |
| AlertManager | http://localhost:9093 | - |

### 3. Verify Metrics Endpoint

```bash
# Check backend metrics
curl http://localhost:8000/metrics

# Should see Prometheus metrics
```

---

## Architecture

```
Trading System
    │
    ├─→ Backend (/metrics) ──┐
    ├─→ Celery (/metrics) ───┤
    └─→ Logs (*.log) ────────┤
                              │
                              ▼
                    ┌─────────────────┐
                    │   Prometheus    │
                    │  (Metrics DB)   │
                    └────────┬────────┘
                             │
                    ┌────────▼────────┐
                    │     Loki        │
                    │   (Logs DB)     │
                    └────────┬────────┘
                             │
                    ┌────────▼────────┐
                    │    Grafana      │
                    │  (Dashboards)   │
                    └─────────────────┘
```

---

## Metrics Available

### Trading Metrics
- `orders_total` - Total orders (by broker, status, side)
- `order_execution_latency_seconds` - Execution latency histogram
- `order_fill_time_seconds` - Fill time histogram
- `active_positions` - Current positions

### WebSocket Metrics
- `websocket_connected` - Connection status (0/1)
- `websocket_reconnections_total` - Reconnection count
- `websocket_data_count_total` - Data points received

### API Metrics
- `api_calls_total` - Total API calls (by broker, endpoint, status)
- `api_call_duration_seconds` - API call duration
- `api_data_count_total` - API data points

### Cache Metrics
- `cache_hits_total` - Cache hits
- `cache_misses_total` - Cache misses
- `cache_requests_total` - Total requests

### System Metrics
- `system_cpu_usage_percent` - CPU usage
- `system_memory_usage_bytes` - Memory usage
- `system_disk_usage_bytes` - Disk usage

---

## Pre-configured Dashboards

### 1. Trading System Overview
**Location:** Grafana → Dashboards → Trading System Overview

**Panels:**
- Order rate and status
- Execution latency (P50, P95)
- Active positions
- Network latency
- WebSocket status
- API call rate
- Cache hit rate
- System resources

### 2. HFT Performance Metrics
**Location:** Grafana → Dashboards → HFT Performance Metrics

**Panels:**
- Order execution latency (P50, P95, P99)
- WebSocket vs API data source
- Cache performance
- Order fill time
- Rate limit usage
- Throughput

---

## Alerts Configured

### Critical Alerts
- Broker connection down
- WebSocket disconnected
- Database connection issues
- Redis connection issues

### Warning Alerts
- High error rate (> 10%)
- High latency (> 1s)
- High API call rate (> 100/sec)
- Low cache hit rate (< 80%)
- High memory usage (> 90%)
- High CPU usage (> 80%)

---

## Log Queries (LogQL)

### View Backend Logs
```
{job="trading-backend"}
```

### Filter by Error Level
```
{job="trading-backend"} |= "ERROR"
```

### Filter by Broker
```
{job="trading-backend"} |= "fyers"
```

### Time Range
```
{job="trading-backend"} [5m]
```

---

## Prometheus Queries

### Order Rate
```promql
rate(orders_total[5m])
```

### P95 Latency
```promql
histogram_quantile(0.95, order_execution_latency_seconds_bucket{broker="fyers"})
```

### Cache Hit Rate
```promql
rate(cache_hits_total[5m]) / rate(cache_requests_total[5m]) * 100
```

### WebSocket vs API
```promql
rate(websocket_data_count_total[5m])
rate(api_data_count_total[5m])
```

---

## Configuration Files

### Prometheus
- Config: `monitoring/prometheus/prometheus.yml`
- Alerts: `monitoring/prometheus/alerts.yml`

### Grafana
- Datasources: `monitoring/grafana/provisioning/datasources/datasources.yml`
- Dashboards: `monitoring/grafana/provisioning/dashboards/dashboard.yml`

### Loki
- Config: `monitoring/loki/loki-config.yml`

### Promtail
- Config: `monitoring/promtail/promtail-config.yml`

### AlertManager
- Config: `monitoring/alertmanager/alertmanager.yml`

---

## Production Setup

### 1. Change Default Passwords

Edit `docker-compose.yml`:
```yaml
environment:
  - GF_SECURITY_ADMIN_PASSWORD=your-secure-password
```

### 2. Configure Alert Channels

Edit `monitoring/alertmanager/alertmanager.yml`:
- Add email SMTP settings
- Add Slack webhook URL
- Configure routing

### 3. Enable HTTPS

Add reverse proxy (Nginx) or use Grafana HTTPS:
```yaml
environment:
  - GF_SERVER_PROTOCOL=https
  - GF_SERVER_CERT_FILE=/etc/grafana/cert.pem
  - GF_SERVER_CERT_KEY=/etc/grafana/key.pem
```

### 4. Backup Strategy

```bash
# Backup Prometheus data
docker exec trading_prometheus tar czf /backup/prometheus-$(date +%Y%m%d).tar.gz /prometheus

# Backup Grafana
docker exec trading_grafana tar czf /backup/grafana-$(date +%Y%m%d).tar.gz /var/lib/grafana
```

---

## Troubleshooting

### Prometheus Not Scraping

1. Check targets: http://localhost:9090/targets
2. Verify metrics endpoint: http://localhost:8000/metrics
3. Check logs: `docker logs trading_prometheus`

### Grafana No Data

1. Check datasource: Grafana → Configuration → Data Sources
2. Verify Prometheus URL: `http://prometheus:9090`
3. Test query in Explore

### Loki No Logs

1. Check Promtail: `docker logs trading_promtail`
2. Verify log files: `docker exec trading_promtail ls -la /var/log/trading`
3. Check Loki: `docker logs trading_loki`

---

## Performance Tuning

### Prometheus
- Retention: 30 days (default)
- Scrape interval: 15s (default), 5s for backend
- Storage: ~10GB per 1M samples/day

### Grafana
- Refresh: 5s for real-time, 1m for historical
- Query timeout: 30s
- Max data points: 1000

### Loki
- Retention: 30 days
- Compression: Enabled
- Chunk size: 1MB

---

## Security Checklist

- [ ] Change default passwords
- [ ] Enable HTTPS/TLS
- [ ] Configure firewall
- [ ] Set up authentication
- [ ] Restrict network access
- [ ] Encrypt sensitive data
- [ ] Regular backups
- [ ] Monitor access logs

---

## Next Steps

1. ✅ Start monitoring stack
2. ✅ Access Grafana dashboards
3. ✅ Configure alert channels
4. ✅ Customize dashboards
5. ✅ Set up backups
6. ✅ Enable authentication

---

## Resources

- [Prometheus Docs](https://prometheus.io/docs/)
- [Grafana Docs](https://grafana.com/docs/)
- [Loki Docs](https://grafana.com/docs/loki/)
- [AlertManager Docs](https://prometheus.io/docs/alerting/latest/alertmanager/)
