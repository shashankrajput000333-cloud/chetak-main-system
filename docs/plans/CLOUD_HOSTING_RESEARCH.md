# Chetak Trading Platform — Cloud Hosting Research (India)

> **Date**: 2026-03-13 | **Status**: Research Complete
> **Goal**: Identify the cheapest cloud hosting in India to deploy the full Chetak Docker stack

---

## 1. Chetak Stack Hardware Requirements Analysis

### 1.1 Container Topology

The full Chetak stack runs **14 containers** by default, expandable to **22** with all optional profiles:

| Tier | Containers | Services |
|------|-----------|----------|
| Infrastructure (3) | vault (TimescaleDB), pulse (Redis), herald (Kafka KRaft) | Core data stores |
| Data Plane (1) | scout (Feed Processor) | 4 broker WebSockets, gRPC tick feed |
| Application (8) | forge, brain, rider, guru, scribe, sentinel, forge-init, herald-init | OMS, strategy engine, workers |
| Observability (2) | watchtower (Prometheus), mirror (Grafana) | Metrics & dashboards |
| Frontend (1) | visor (React + Nginx) | Web UI |
| Optional (+5) | chronicle (Loki), tracker (Promtail), tracer (Tempo), messenger (Telegram), hawkeye (Monitor) | Logging, tracing, alerts |

### 1.2 Resource Limits from docker-compose.yml

| Service | Container | CPU Limit | Memory Limit | Ports |
|---------|-----------|-----------|-------------|-------|
| TimescaleDB | chetak-vault | 2.0 | 4 GB | 5432 |
| Redis 7.2 | chetak-pulse | 1.0 | 1 GB | 6379 |
| Kafka 3.6 KRaft | chetak-herald | 2.0 | 4 GB | 9092 |
| Feed Processor | chetak-scout | 3.0 | 4 GB | 8001, 50051 |
| Backend/OMS | chetak-forge | 2.0 | 2 GB | 8000 |
| Strategy Engine | chetak-brain | 2.0 | 2 GB | 8002 |
| Worker (Celery) | chetak-rider | 2.0 | 2 GB | 9100 |
| Worker ML | chetak-guru | 2.0 | 4 GB | — |
| Projection | chetak-scribe | 1.0 | 1 GB | 9101 |
| Compliance | chetak-sentinel | 0.5 | 512 MB | 9102 |
| Simulation | chetak-arena | 2.0 | 2 GB | 8003 |
| Prometheus | chetak-watchtower | 0.5 | 1 GB | 9090 |
| Grafana | chetak-mirror | 0.5 | 512 MB | 3001 |
| Frontend | chetak-visor | 0.5 | 512 MB | 3000 |

### 1.3 Aggregate Resource Summary

| Profile | CPU Cores | RAM | Container Count |
|---------|-----------|-----|-----------------|
| **Core only** (default) | ~14.5 | ~24 GB | 14 |
| **+ monitoring-full** | ~15.75 | ~26 GB | 17 |
| **+ telegram + monitor** | ~16.5 | ~27 GB | 19 |
| **All profiles** | ~18 | ~30 GB | 22 |

### 1.4 Storage Requirements

| Volume | Purpose | Estimated Size (1 year) |
|--------|---------|------------------------|
| vault-data | TimescaleDB (ticks, OHLCV, orders, ML) | ~600 GB |
| herald-data | Kafka partition logs (7-day rolling + audit 1yr) | ~200 GB |
| watchtower-data | Prometheus TSDB (7-day retention) | ~50 GB |
| pulse-data | Redis AOF persistence | ~2 GB |
| mirror-data | Grafana dashboards | ~1 GB |
| chronicle-data | Loki logs (optional, 30-day) | ~100 GB |
| **Total** | | **~1 TB minimum** |

### 1.5 Network Requirements

| Metric | Value |
|--------|-------|
| Outbound peak | ~500 Mbps (broker WebSockets + API) |
| Inbound peak | ~200 Mbps |
| Latency to NSE/BSE brokers | < 100 ms (Mumbai datacenter preferred) |
| Open ports | 3000, 3001, 5432, 6379, 8000-8003, 9090-9102 |

### 1.6 ML/GPU Requirements

The ML worker (guru) uses **CPU-only PyTorch** by default. No GPU is required unless you switch to CUDA wheels for faster training. CPU-only is sufficient for daily model retraining at 22:00 IST.

---

## 2. Recommended Server Specifications

### Minimum Viable (Paper Trading / Dev)

| Spec | Value |
|------|-------|
| CPU | 8 vCPU (shared OK) |
| RAM | 32 GB |
| Storage | 500 GB NVMe SSD |
| Bandwidth | 1 TB/month |
| OS | Ubuntu 22.04/24.04 LTS |

### Production (Live Trading)

| Spec | Value |
|------|-------|
| CPU | 16 vCPU (dedicated preferred) |
| RAM | 32-64 GB |
| Storage | 1-2 TB NVMe SSD |
| Bandwidth | 5+ TB/month |
| Network | 1 Gbps port, Mumbai datacenter |
| OS | Ubuntu 22.04/24.04 LTS |

---

## 3. Cloud Hosting Comparison (India, March 2026)

### 3.1 Top Picks — Cheapest to Most Expensive

#### Tier 1: Best Value (Under $40/month)

| Provider | Plan | vCPU | RAM | Storage | Bandwidth | Price | DC Location |
|----------|------|------|-----|---------|-----------|-------|-------------|
| **Contabo** | Cloud VPS 30 | 8 (shared) | 24 GB | 200 GB NVMe | Unlimited | **~$12-16/mo** | Navi Mumbai |
| **Contabo** | Cloud VPS 50 | 16 (shared) | 64 GB | 300 GB NVMe | Unlimited | **~$37/mo** | Navi Mumbai |
| **Contabo** | Cloud VDS M | 4 (dedicated) | 32 GB | 240 GB NVMe | Unlimited | **~$36/mo** | Navi Mumbai |

#### Tier 2: Mid-Range ($40-80/month)

| Provider | Plan | vCPU | RAM | Storage | Bandwidth | Price | DC Location |
|----------|------|------|-----|---------|-----------|-------|-------------|
| **Hetzner** | CPX51 | 16 (shared) | 32 GB | 320 GB SSD | 0.5 TB | ~€55-65/mo | Singapore |
| **Hetzner** | CCX33 | 8 (dedicated) | 32 GB | 240 GB SSD | 3 TB | ~€75/mo (→€84 Apr) | Singapore |
| **DigitalOcean** | Premium 16 vCPU | 16 (shared) | 32 GB | 640 GB SSD | 7 TB | ~$96/mo | Bangalore |
| **Utho Cloud** | Custom | Varies | Varies | Varies | Varies | ~60% cheaper than AWS | India (multiple) |

#### Tier 3: Enterprise ($100+/month)

| Provider | Plan | vCPU | RAM | Storage | Bandwidth | Price | DC Location |
|----------|------|------|-----|---------|-----------|-------|-------------|
| **Hetzner** | CCX43 | 16 (dedicated) | 64 GB | 360 GB SSD | 4 TB | ~€138/mo (→€153 Apr) | Singapore |
| **Contabo** | Dedicated AMD Ryzen | 12 cores | 64 GB | 1 TB NVMe | Unlimited | ~$129/mo | Navi Mumbai |
| **AWS Lightsail** | XXL | 8 vCPU | 32 GB | 640 GB SSD | 7 TB | ~$120/mo | Mumbai (ap-south-1) |
| **AWS EC2** | m6i.2xlarge | 8 vCPU | 32 GB | EBS (extra) | Pay-per-GB | ~$150+/mo | Mumbai |

### 3.2 Detailed Provider Analysis

#### **CONTABO (Navi Mumbai) — RECOMMENDED FOR BUDGET**

**Why it's the best value:**
- Only provider with a **Mumbai datacenter** at this price point
- **Unlimited bandwidth** (no egress charges)
- Enterprise-grade AMD hardware (Lenovo servers)
- Carrier-neutral facility with 4 fiber paths (redundant)
- Pings as low as 1 ms within India
- 99.996% uptime SLA

**Recommended configuration:**
- **Paper trading**: Cloud VPS 30 (8 vCPU, 24 GB, 200 GB) + 400 GB extra storage = ~$20/mo
- **Live trading**: Cloud VPS 50 (16 vCPU, 64 GB, 300 GB) + 700 GB extra storage = ~$50/mo

**Drawbacks:**
- Shared vCPUs (noisy neighbor possible)
- Storage limited on base plans (need add-on volumes)
- Support can be slow

---

#### **HETZNER (Singapore)**

**Why it's strong:**
- Best raw CPU performance per dollar globally
- Dedicated vCPU options (CCX series) — no noisy neighbors
- Excellent network infrastructure in Singapore
- Good submarine cable connectivity to India

**Drawbacks:**
- **No India datacenter** — Singapore adds ~30-50 ms latency
- Only 0.5 TB included traffic (Singapore); overage €7.40/TB
- **30-35% price increase coming April 2026**
- Higher latency to NSE/BSE brokers vs Mumbai

**Best for:** Non-latency-critical workloads, backtesting, development

---

#### **DIGITALOCEAN (Bangalore)**

**Why it's solid:**
- Indian datacenter (Bangalore)
- Excellent developer experience & documentation
- Managed databases available (Postgres from $15/mo)
- Predictable billing, no surprise charges

**Drawbacks:**
- More expensive than Contabo for same specs
- Bangalore, not Mumbai (slightly higher broker latency)
- No dedicated CPU at budget tier

---

#### **AWS (Mumbai)**

**Why consider it:**
- Mumbai region (ap-south-1) — lowest latency to exchanges
- Best ecosystem (RDS, S3, CloudWatch, etc.)
- Auto-scaling, multi-AZ for production HA
- Lightsail for predictable pricing

**Drawbacks:**
- **Most expensive option** for equivalent specs
- Egress charges add up ($90/TB)
- Complex billing — easy to overspend
- Lightsail instances are underpowered for this stack

---

#### **UTHO CLOUD (India-native)**

**Why consider it:**
- Indian company, INR billing, UPI payments
- Claims 60% lower cost than AWS
- Multiple Indian datacenters
- Kubernetes support

**Drawbacks:**
- Relatively new provider, less proven track record
- Limited documentation compared to global players
- Smaller community & fewer tutorials

---

## 4. Deployment Strategy Recommendations

### Strategy A: Single-Server Budget Deploy (Recommended Start)

**Provider:** Contabo Cloud VPS 50 (Navi Mumbai)
**Cost:** ~$37/month + storage add-ons (~$50-60/month total)

```
Single VPS (16 vCPU, 64 GB RAM, 1 TB NVMe)
├── All 14+ Docker containers
├── docker-compose.yml (single node)
├── Automated backups (Contabo snapshots)
└── Let's Encrypt for HTTPS
```

**Pros:** Simplest setup, cheapest, all containers communicate over localhost
**Cons:** Single point of failure, no horizontal scaling

### Strategy B: Split Infrastructure + App

**Provider:** Contabo (2 servers in Navi Mumbai)
**Cost:** ~$30-50/month total

```
Server 1: Infrastructure (VPS 30: 8 vCPU, 24 GB)
├── TimescaleDB (vault)
├── Redis (pulse)
├── Kafka (herald)
└── Prometheus + Grafana

Server 2: Application (VPS 30: 8 vCPU, 24 GB)
├── forge, brain, scout, rider, guru
├── scribe, sentinel, arena
├── visor (frontend)
└── messenger, hawkeye (optional)
```

**Pros:** DB isolation, can upgrade independently
**Cons:** Need private networking, slightly more complex setup

### Strategy C: Hybrid (Budget + AWS)

**Cost:** ~$50-80/month total

```
Contabo VPS 50 (Navi Mumbai): All application services
AWS RDS (Mumbai): Managed TimescaleDB (for production reliability)
```

**Pros:** Managed database backups, point-in-time recovery
**Cons:** Cross-provider latency, more complex networking

---

## 5. Indian Providers Deep-Dive (INR Billing)

### 5.1 CloudMinister (India, Fully Managed)

Website: https://cloudminister.com/vps-hosting/
Datacenters: India (multiple locations)
Billing: INR, fully managed with 24x7 support, 99.99% uptime SLA

| Plan | vCPU | RAM | Storage | Bandwidth | Price (₹/mo) |
|------|------|-----|---------|-----------|--------------|
| Cloud VPS IN 2 | 1 | 2 GB | 40 GB NVMe | 3 TB | ₹1,200 |
| Cloud VPS IN 4 | 2 | 4 GB | 80 GB NVMe | 3 TB | ₹2,000 |
| Cloud VPS IN 8 | 4 | 8 GB | 150 GB NVMe | Unlimited | ₹3,500 |
| Cloud VPS IN 16 | 6 | 16 GB | 200 GB NVMe | Unlimited | ₹4,500 |
| **Cloud VPS IN 32** | **8** | **32 GB** | **500 GB NVMe** | **Unlimited** | **₹7,000** |

**Assessment for Chetak:**
- The **Cloud VPS IN 32** (₹7,000/mo) is the only plan with enough RAM (32 GB) for the core stack
- 8 vCPU is tight but workable for paper trading (stack needs ~14.5 vCPU at full limits)
- 500 GB NVMe is good — covers DB + Kafka for months without add-ons
- Fully managed = they handle OS patches, security, backups
- **Limitation**: 8 vCPU may cause CPU contention under load; no 16 vCPU option listed

### 5.2 EzerHost (India, Budget Leader)

Website: https://www.ezerhost.com/vps-hosting/vps-hosting-india/
Datacenters: Mumbai, Greater Noida, Pune (Tier 3/4 facilities)
Billing: INR, 1 Gbps port, no overselling policy

**Self-Managed Plans (Best Value — you manage the OS):**

| Plan | vCPU | RAM | Storage | Bandwidth | Price (₹/mo) |
|------|------|-----|---------|-----------|--------------|
| SM 50 | 1 | 4 GB | 50 GB NVMe | 4 TB | ₹299 |
| SM 100 | 2 | 8 GB | 100 GB NVMe | 8 TB | ₹569 |
| SM 200 | 4 | 16 GB | 200 GB NVMe | 16 TB | ₹779 |
| **SM 400** | **8** | **32 GB** | **400 GB NVMe** | **16 TB** | **₹2,899** (billing price) |

**Managed Plans (EzerHost manages OS/security):**

| Plan | vCPU | RAM | Storage | Bandwidth | Price (₹/mo) |
|------|------|-----|---------|-----------|--------------|
| NVME 20 | 1 | 1 GB | 20 GB NVMe | 500 GB | ₹299 |
| NVME 50 | 2 | 2 GB | 50 GB NVMe | 750 GB | ₹549 |
| NVME 80 | 2 | 4 GB | 80 GB NVMe | 1 TB | ₹799 |
| NVME 100 | 4 | 6 GB | 100 GB NVMe | 1 TB | ₹1,149 |
| NVME 160 | 6 | 8 GB | 160 GB NVMe | 1 TB | ₹1,499 |
| NVME 200 | 6 | 12 GB | 200 GB NVMe | 1.5 TB | ₹1,999 |
| NVME 300 | 8 | 16 GB | 300 GB NVMe | 2 TB | ₹2,299 |

**Assessment for Chetak:**
- The **SM 400** actual billing price is **₹2,899/mo** (marketing page shows ₹1,679 — typical hosting upsell)
- Still competitive at ₹2,899 — cheaper than Contabo VPS 50 (~₹3,100)
- Self-managed = you install Docker, handle updates, security yourself
- Delhi NCR / Mumbai datacenter available — low latency to brokers
- **Limitation**: 8 vCPU (shared), 400 GB storage may need expansion for long-term Kafka/DB
- **Risk**: Smaller company (since 2019), less proven at scale; managed plans cap at 16 GB RAM

**✅ PURCHASED** (2026-03-13): SM 400 — Ubuntu 24.04 LTS, No Control Panel, Delhi NCR — ₹2,899/mo

### 5.3 Indian Provider Comparison vs Contabo

| Spec | EzerHost SM 400 | CloudMinister IN 32 | Contabo VPS 50 |
|------|----------------|--------------------|--------------------|
| vCPU | 8 (shared) | 8 (shared) | 16 (shared) |
| RAM | 32 GB | 32 GB | 64 GB |
| Storage | 400 GB NVMe | 500 GB NVMe | 300 GB NVMe |
| Bandwidth | 16 TB | Unlimited | Unlimited |
| Price | **₹2,899/mo** | ₹7,000/mo | ~₹3,100/mo ($37) |
| Managed | No (self) | Yes (fully) | No (self) |
| DC Location | Mumbai/Noida/Pune | India | Navi Mumbai |
| Support | 24/7 | 24/7 managed | Ticket-based |

---

## 6. Cost Comparison Summary

| # | Setup | Monthly Cost | Annual Cost | Best For |
|---|-------|-------------|-------------|----------|
| 1 | **EzerHost SM 400 (Delhi NCR) ✅** | **₹2,899** | **₹34,788** | **PURCHASED — paper trading, dev** |
| 2 | Contabo VPS 30 + storage | ~₹1,700 ($20) | ~₹20,000 ($240) | Budget dev (tight RAM) |
| 3 | Contabo VPS 50 + storage | ~₹5,000 ($60) | ~₹60,000 ($720) | Live trading (best specs) |
| 4 | CloudMinister IN 32 | ₹7,000 | ₹84,000 | Fully managed, hands-off |
| 5 | Hetzner CCX33 (Singapore) | ~₹7,500 (€75) | ~₹90,000 (€900) | Backtesting, dev |
| 6 | DigitalOcean 16 vCPU | ~₹8,000 ($96) | ~₹96,000 ($1,152) | Balanced (India DC) |
| 7 | AWS Lightsail XXL | ~₹10,000 ($120) | ~₹1,20,000 ($1,440) | Enterprise, HA needed |
| 8 | Contabo Dedicated + storage | ~₹12,000 ($145) | ~₹1,44,000 ($1,740) | Live trading (performance) |
| 9 | AWS EC2 m6i.2xlarge | ~₹12,500 ($150+) | ~₹1,50,000+ ($1,800+) | Full AWS ecosystem |

---

## 7. Final Decision

### ✅ Purchased (2026-03-13): EzerHost SM 400

> **EzerHost SM 400** in Delhi NCR — 8 vCPU, 32 GB RAM, 400 GB NVMe, 16 TB bandwidth
> **OS**: Ubuntu Server 24.04 LTS (no control panel)
> **Cost: ₹2,899/month**
> **Annual: ₹34,788/year**

This meets Chetak's minimum 32 GB RAM requirement, provides 400 GB NVMe for DB + Kafka storage, and costs less than Contabo VPS 50 while billing natively in INR. Delhi NCR datacenter adds ~5-10ms vs Mumbai for broker connections — negligible for the current order flow.

### Setup Checklist (Post-Provisioning):

- [ ] SSH into server, update packages (`apt update && apt upgrade`)
- [ ] Install Docker Engine + Docker Compose v2
- [ ] Configure firewall (ufw: allow 22, 3000, 8000, 9090, 3001)
- [ ] Clone chetak-main-system repo
- [ ] `cp .env.example .env` and configure credentials
- [ ] `./scripts/build.sh` to build all images
- [ ] `docker compose -f infrastructure/docker/docker-compose.yml up -d`
- [ ] `bash scripts/bootstrap.sh --password <pw>` for first-run setup
- [ ] `bash scripts/pre-live-check.sh` to verify stack health
- [ ] Set up daily backups (TimescaleDB pg_dump + Redis RDB)

### Upgrade Path:

1. **Now**: EzerHost SM 400, single server, all containers (₹2,899/mo)
2. **Scale**: Add second EzerHost VPS for infra separation (vault+pulse+herald)
3. **Production**: Contabo Dedicated or AWS with managed RDS
4. **Enterprise**: Multi-AZ AWS with auto-scaling groups

---

## 8. Sources

- [Contabo India — Navi Mumbai DC](https://contabo.com/en/locations/india/)
- [Contabo VPS Pricing](https://contabo.com/en/vps-server/)
- [Hetzner Cloud Pricing](https://www.hetzner.com/cloud/pricing/)
- [Hetzner Singapore Announcement](https://www.hetzner.com/pressroom/new-location-singapore/)
- [Hetzner 2026 Price Increase](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/)
- [DigitalOcean India Hosting](https://www.digitalocean.com/solutions/web-hosting-india)
- [DigitalOcean VPS Plans](https://www.digitalocean.com/solutions/vps-hosting)
- [Utho Cloud](https://utho.com/)
- [HostAdvice — Best Indian VPS 2026](https://hostadvice.com/vps/india/)
- [HostAdvice — Cheap Cloud Hosting India](https://hostadvice.com/cloud-hosting/india/cheap/)
- [Purvaco — 10 Cheap Cloud Hosting India](https://purvaco.com/blog/cloud-hosting/10-cheap-cloud-hosting-providers-in-india/)
- [ServerAvatar — Budget VPS 2026](https://serveravatar.com/budget-friendly-cloud-vps/)
- [BSO Mumbai Connect (Low-Latency Trading)](https://www.bso.co/all-insights/low-latency-mumbai-india-connectivity)
- [Contabo VPS Pricing Analysis](https://affinco.com/contabo-pricing/)
- [CloudMinister VPS Hosting India](https://cloudminister.com/vps-hosting/)
- [CloudMinister Order Page](https://manage.cloudminister.com/store/cloud-vps-india-new)
- [EzerHost VPS Hosting India](https://www.ezerhost.com/vps-hosting/vps-hosting-india/)
- [EzerHost Self-Managed VPS](https://www.ezerhost.com/self-manage-vps-hosting/)
