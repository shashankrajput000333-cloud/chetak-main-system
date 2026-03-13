# Gap Features v2.4 Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Implement 7 feature groups across 3 phases — NLP/Sentiment, Factor Attribution, Portfolio Optimization, Celery Monitoring, Options Strategies, Bhavcopy/Scanner/VaR wiring, tsfresh features.

**Architecture:** All features follow QCLAW layering. Pre-built libraries (FinBERT, PyPortfolioOpt, QuantLib, tsfresh, newspaper4k, quantstats-lumi, jugaad-data) for commodity math. Custom code only for wiring and domain-specific logic. Existing code extended, not duplicated.

**Tech Stack:** Python 3.12, FastAPI, Celery, TimescaleDB, Redis, Kafka, Docker Compose, pytest, ruff

**Design Doc:** `docs/plans/2026-03-13-gap-features-design.md`

**Capital:** Rs 10,000 (intraday cash equity, F&O deferred until ~Rs 15K+)

---

## Phase 1 — Infrastructure & Wiring (No Dependencies)

> Tasks 1-5 can run in parallel. Zero inter-task dependencies.

---

### Task 1: Celery Monitoring — Flower + celery-exporter

**Files:**
- Modify: `infrastructure/docker/docker-compose.yml`
- Modify: `monitoring/prometheus/prometheus.yml`
- Modify: `scripts/docker-verify.sh:74-85`
- Create: `monitoring/grafana/provisioning/dashboards/celery.json`

**Step 1: Add Flower and celery-exporter to docker-compose.yml**

After the existing `tracer` service block (under `monitoring-full` profile), add:

```yaml
  # ── Celery Monitoring (monitoring-full profile) ──────────────────────
  flower:
    container_name: chetak-flower
    image: mher/flower:2.0
    environment:
      CELERY_BROKER_URL: "redis://pulse:6379/0"
      FLOWER_PORT: "5555"
      FLOWER_BASIC_AUTH: "admin:${FLOWER_PASSWORD:-admin123}"
    ports:
      - "5555:5555"
    networks:
      - chetak-infra
    depends_on:
      pulse:
        condition: service_healthy
    profiles:
      - monitoring-full
    deploy:
      resources:
        limits:
          cpus: "0.5"
          memory: 256M
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:5555/healthcheck"]
      interval: 30s
      timeout: 10s
      retries: 3

  celery-exporter:
    container_name: chetak-celery-exporter
    image: danihodovic/celery-exporter:latest
    environment:
      CE_BROKER_URL: "redis://pulse:6379/0"
    ports:
      - "9808:9808"
    networks:
      - chetak-infra
    depends_on:
      pulse:
        condition: service_healthy
    profiles:
      - monitoring-full
    deploy:
      resources:
        limits:
          cpus: "0.25"
          memory: 128M
```

**Step 2: Add `-E` flag to worker commands**

In docker-compose.yml, find each worker service (`rider`, `guru`, `scribe`, `sentinel`) and add `-E` to the celery command so Flower receives task events. Example for rider:

```yaml
    command: celery -A src.celery_app worker -E -B -Q celery,data,orders,maintenance,notifications,simulation,compliance --loglevel=info
```

**Step 3: Add Prometheus scrape target**

In `monitoring/prometheus/prometheus.yml`, add to `scrape_configs`:

```yaml
  - job_name: 'celery'
    static_configs:
      - targets: ['celery-exporter:9808']
```

**Step 4: Update docker-verify.sh container arrays**

In `scripts/docker-verify.sh`, line 79-81, add flower and celery-exporter:

```bash
if [[ "$PROFILE_FLAGS" == *"monitoring-full"* ]]; then
    HEALTHY_CONTAINERS+=(chronicle tracer flower)
    RUNNING_CONTAINERS+=(tracker celery-exporter)
fi
```

**Step 5: Create minimal Celery Grafana dashboard**

Create `monitoring/grafana/provisioning/dashboards/celery.json` with a provisioned Grafana dashboard showing task throughput, latency, queue depth, and worker status from celery-exporter Prometheus metrics.

**Step 6: Commit**

```bash
git add infrastructure/docker/docker-compose.yml monitoring/prometheus/prometheus.yml scripts/docker-verify.sh monitoring/grafana/provisioning/dashboards/celery.json
git commit -m "feat(monitoring): add Flower + celery-exporter for Celery observability"
```

---

### Task 2: Bhavcopy Download Task

**Files:**
- Create: `services/worker/src/tasks/bhavcopy_tasks.py`
- Modify: `services/worker/src/celery_app.py` (add beat schedule)
- Modify: `infrastructure/timescaledb/init.sql` (add bhavcopy table)
- Modify: `services/worker/requirements.txt` (add jugaad-data)
- Create: `services/worker/tests/test_bhavcopy_tasks.py`

**Step 1: Write the failing tests**

Create `services/worker/tests/test_bhavcopy_tasks.py`:

```python
"""Tests for NSE Bhavcopy download and parsing."""
from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestBhavcopyParser:
    """Test UDiFF bhavcopy CSV parsing."""

    def test_parse_valid_row(self):
        from src.tasks.bhavcopy_tasks import parse_bhavcopy_row

        row = {
            "TckrSymb": "RELIANCE",
            "OpnPric": "2450.00",
            "HghPric": "2480.00",
            "LwPric": "2440.00",
            "ClsPric": "2465.50",
            "TtlTradgVol": "5000000",
            "DlvryQty": "2500000",
        }
        result = parse_bhavcopy_row(row, date(2026, 3, 13))
        assert result["symbol"] == "RELIANCE"
        assert result["close"] == 2465.50
        assert result["delivery_pct"] == pytest.approx(50.0, abs=0.01)
        assert result["trade_date"] == date(2026, 3, 13)

    def test_parse_zero_volume_skips(self):
        from src.tasks.bhavcopy_tasks import parse_bhavcopy_row

        row = {
            "TckrSymb": "SOMESYM",
            "OpnPric": "100.00",
            "HghPric": "100.00",
            "LwPric": "100.00",
            "ClsPric": "100.00",
            "TtlTradgVol": "0",
            "DlvryQty": "0",
        }
        result = parse_bhavcopy_row(row, date(2026, 3, 13))
        assert result is None

    def test_parse_missing_delivery_sets_zero(self):
        from src.tasks.bhavcopy_tasks import parse_bhavcopy_row

        row = {
            "TckrSymb": "XYZ",
            "OpnPric": "100.00",
            "HghPric": "105.00",
            "LwPric": "99.00",
            "ClsPric": "103.00",
            "TtlTradgVol": "1000",
            "DlvryQty": "",
        }
        result = parse_bhavcopy_row(row, date(2026, 3, 13))
        assert result is not None
        assert result["delivery_pct"] == 0.0

    def test_compute_delivery_score(self):
        from src.tasks.bhavcopy_tasks import compute_delivery_score

        history = [40.0, 45.0, 50.0, 55.0, 60.0]  # avg = 50.0
        today = 70.0  # 40% above avg
        score = compute_delivery_score(today, history)
        assert score > 0  # Positive = accumulation signal
        assert score <= 1.0

    def test_compute_delivery_score_below_avg(self):
        from src.tasks.bhavcopy_tasks import compute_delivery_score

        history = [40.0, 45.0, 50.0, 55.0, 60.0]
        today = 30.0  # Below avg
        score = compute_delivery_score(today, history)
        assert score < 0  # Negative = distribution signal
```

**Step 2: Run tests to verify they fail**

Run: `cd services/worker && python -m pytest tests/test_bhavcopy_tasks.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.tasks.bhavcopy_tasks'`

**Step 3: Add bhavcopy table to init.sql**

In `infrastructure/timescaledb/init.sql`, after the `data_quality` table in the `market_data` schema, add:

```sql
CREATE TABLE IF NOT EXISTS market_data.bhavcopy (
    symbol TEXT NOT NULL,
    trade_date DATE NOT NULL,
    open NUMERIC(15,2),
    high NUMERIC(15,2),
    low NUMERIC(15,2),
    close NUMERIC(15,2),
    total_traded_qty BIGINT,
    delivery_qty BIGINT,
    delivery_pct NUMERIC(5,2) DEFAULT 0.0,
    PRIMARY KEY (symbol, trade_date)
);
SELECT create_hypertable('market_data.bhavcopy', 'trade_date',
    chunk_time_interval => INTERVAL '1 month', if_not_exists => TRUE);
```

**Step 4: Add jugaad-data to requirements**

In `services/worker/requirements.txt`, add:

```
jugaad-data>=0.29
```

**Step 5: Write minimal implementation**

Create `services/worker/src/tasks/bhavcopy_tasks.py`:

```python
"""NSE Bhavcopy download and delivery percentage tracking.

Downloads UDiFF format bhavcopy after market close.
Parses delivery percentage as institutional accumulation signal.
Stores in market_data.bhavcopy hypertable.
"""
from __future__ import annotations

import asyncio
import csv
import io
import logging
import zipfile
from datetime import date, datetime, timedelta
from typing import Any

import orjson

from src.celery_app import app

logger = logging.getLogger(__name__)


def parse_bhavcopy_row(row: dict[str, str], trade_date: date) -> dict[str, Any] | None:
    """Parse a single UDiFF bhavcopy CSV row.

    UDiFF columns: TckrSymb, OpnPric, HghPric, LwPric, ClsPric,
    TtlTradgVol, DlvryQty (and others we ignore).

    Returns None for zero-volume rows.
    """
    total_vol = int(row.get("TtlTradgVol", "0") or "0")
    if total_vol == 0:
        return None

    delivery_qty_str = row.get("DlvryQty", "") or "0"
    delivery_qty = int(delivery_qty_str) if delivery_qty_str else 0
    delivery_pct = (delivery_qty / total_vol * 100) if total_vol > 0 else 0.0

    return {
        "symbol": row["TckrSymb"],
        "trade_date": trade_date,
        "open": float(row.get("OpnPric", "0")),
        "high": float(row.get("HghPric", "0")),
        "low": float(row.get("LwPric", "0")),
        "close": float(row.get("ClsPric", "0")),
        "total_traded_qty": total_vol,
        "delivery_qty": delivery_qty,
        "delivery_pct": round(delivery_pct, 2),
    }


def compute_delivery_score(today_pct: float, history: list[float]) -> float:
    """Score delivery percentage relative to historical average.

    Returns -1.0 to +1.0:
      Positive = above average (institutional accumulation)
      Negative = below average (distribution)
    """
    if not history:
        return 0.0
    avg = sum(history) / len(history)
    if avg == 0:
        return 0.0
    deviation = (today_pct - avg) / avg
    return max(-1.0, min(1.0, deviation))


async def _download_bhavcopy(trade_date: date) -> list[dict[str, Any]]:
    """Download and parse UDiFF CM bhavcopy for given date."""
    try:
        from jugaad_data.nse import bhavcopy_save, bhavcopy_raw
    except ImportError:
        logger.warning("jugaad-data not installed, using direct download")
        return await _download_direct(trade_date)

    # jugaad-data handles NSE cookie/header dance
    try:
        data = bhavcopy_raw(trade_date)
    except Exception:
        logger.exception("Bhavcopy download failed for %s", trade_date)
        return []

    reader = csv.DictReader(io.StringIO(data))
    rows = []
    for row in reader:
        parsed = parse_bhavcopy_row(row, trade_date)
        if parsed:
            rows.append(parsed)
    return rows


async def _download_direct(trade_date: date) -> list[dict[str, Any]]:
    """Fallback: direct download from NSE archives."""
    import httpx

    date_str = trade_date.strftime("%Y%m%d")
    url = (
        f"https://nsearchives.nseindia.com/content/cm/"
        f"BhavCopy_NSE_CM_0_0_0_{date_str}_F_0000.csv.zip"
    )
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/html,application/xhtml+xml",
    }

    async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
        resp = await client.get(url, headers=headers)
        resp.raise_for_status()

    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        csv_name = zf.namelist()[0]
        with zf.open(csv_name) as f:
            text = f.read().decode("utf-8")

    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for row in reader:
        parsed = parse_bhavcopy_row(row, trade_date)
        if parsed:
            rows.append(parsed)
    return rows


async def _store_bhavcopy(rows: list[dict[str, Any]]) -> int:
    """Bulk insert bhavcopy rows into market_data.bhavcopy."""
    if not rows:
        return 0

    import asyncpg

    from src.tasks.data_tasks import _get_db_url

    pool = await asyncpg.create_pool(_get_db_url(), min_size=1, max_size=2)
    try:
        async with pool.acquire() as conn:
            count = 0
            for row in rows:
                await conn.execute(
                    """INSERT INTO market_data.bhavcopy
                    (symbol, trade_date, open, high, low, close,
                     total_traded_qty, delivery_qty, delivery_pct)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                    ON CONFLICT (symbol, trade_date) DO UPDATE SET
                        delivery_qty = EXCLUDED.delivery_qty,
                        delivery_pct = EXCLUDED.delivery_pct
                    """,
                    row["symbol"], row["trade_date"],
                    row["open"], row["high"], row["low"], row["close"],
                    row["total_traded_qty"], row["delivery_qty"],
                    row["delivery_pct"],
                )
                count += 1
            return count
    finally:
        await pool.close()


async def _cache_delivery_scores(rows: list[dict[str, Any]]) -> None:
    """Cache delivery scores to Redis DB 3 with 24h TTL."""
    import aioredis

    redis = aioredis.from_url("redis://pulse:6379/3")
    try:
        for row in rows:
            key = f"delivery:{row['symbol']}"
            payload = orjson.dumps({
                "delivery_pct": row["delivery_pct"],
                "trade_date": str(row["trade_date"]),
                "total_traded_qty": row["total_traded_qty"],
            })
            await redis.set(key, payload, ex=86400)  # 24h TTL
    finally:
        await redis.close()


@app.task(name="tasks.bhavcopy_tasks.download_bhavcopy")
def download_bhavcopy(date_str: str | None = None) -> dict[str, Any]:
    """Celery task: download and store NSE bhavcopy."""
    if date_str:
        trade_date = date.fromisoformat(date_str)
    else:
        trade_date = date.today()

    rows = asyncio.run(_download_bhavcopy(trade_date))
    stored = asyncio.run(_store_bhavcopy(rows))
    asyncio.run(_cache_delivery_scores(rows))

    logger.info("Bhavcopy %s: %d symbols stored", trade_date, stored)
    return {"trade_date": str(trade_date), "symbols_stored": stored}
```

**Step 6: Add Celery beat schedule**

In `services/worker/src/celery_app.py`, add to `beat_schedule`:

```python
    "download-bhavcopy-daily": {
        "task": "tasks.bhavcopy_tasks.download_bhavcopy",
        "schedule": crontab(hour=19, minute=0),
        "options": {"queue": "data"},
    },
```

**Step 7: Run tests to verify they pass**

Run: `cd services/worker && python -m pytest tests/test_bhavcopy_tasks.py -v`
Expected: 5 PASSED

**Step 8: Commit**

```bash
git add services/worker/src/tasks/bhavcopy_tasks.py services/worker/tests/test_bhavcopy_tasks.py services/worker/src/celery_app.py infrastructure/timescaledb/init.sql services/worker/requirements.txt
git commit -m "feat(worker): bhavcopy download task with delivery percentage tracking"
```

---

### Task 3: Pre-Market Scanner Celery Task

**Files:**
- Create: `services/worker/src/tasks/scanner_tasks.py`
- Modify: `services/worker/src/celery_app.py`
- Create: `services/worker/tests/test_scanner_tasks.py`

**Step 1: Write the failing test**

Create `services/worker/tests/test_scanner_tasks.py`:

```python
"""Tests for pre-market scanner Celery wrapper."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest


class TestPreMarketScanner:
    def test_scanner_task_returns_result_count(self):
        from src.tasks.scanner_tasks import run_premarket_scan

        with patch("src.tasks.scanner_tasks._run_scan", new_callable=AsyncMock) as mock_scan:
            mock_scan.return_value = {"symbols": ["RELIANCE", "TCS", "INFY"], "scan_type": "momentum"}
            result = run_premarket_scan()
            assert result["symbol_count"] == 3
            assert result["scan_type"] == "momentum"

    def test_scanner_task_caches_to_redis(self):
        from src.tasks.scanner_tasks import run_premarket_scan

        with (
            patch("src.tasks.scanner_tasks._run_scan", new_callable=AsyncMock) as mock_scan,
            patch("src.tasks.scanner_tasks._cache_results", new_callable=AsyncMock) as mock_cache,
        ):
            mock_scan.return_value = {"symbols": ["RELIANCE"], "scan_type": "momentum"}
            run_premarket_scan()
            mock_cache.assert_called_once()
```

**Step 2: Run to verify failure**

Run: `cd services/worker && python -m pytest tests/test_scanner_tasks.py -v`
Expected: FAIL

**Step 3: Write implementation**

Create `services/worker/src/tasks/scanner_tasks.py`:

```python
"""Pre-market scanner Celery task.

Wraps ChartinkScanner logic into a scheduled Celery beat task.
Results cached in Redis DB 3 for ChartInk920Strategy consumption.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date
from typing import Any

import orjson

from src.celery_app import app

logger = logging.getLogger(__name__)

_DEFAULT_SCAN_CONDITION = (
    "( {cash} ( latest close > latest sma ( close,20 ) and "
    "latest volume > 1.5 * latest sma ( volume,20 ) and "
    "latest rsi ( 14 ) > 55 ) )"
)


async def _run_scan() -> dict[str, Any]:
    """Execute Chartink momentum scan."""
    import httpx

    url = "https://chartink.com/screener/process"
    payload = {"scan_clause": _DEFAULT_SCAN_CONDITION}
    headers = {
        "X-Csrf-Token": "",
        "User-Agent": "Mozilla/5.0",
    }

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            # Get CSRF token
            page = await client.get("https://chartink.com/screener")
            if "csrf-token" in page.text:
                import re
                match = re.search(r'meta name="csrf-token" content="([^"]+)"', page.text)
                if match:
                    headers["X-Csrf-Token"] = match.group(1)
                    headers["Cookie"] = "; ".join(
                        f"{k}={v}" for k, v in page.cookies.items()
                    )

            resp = await client.post(url, data=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        symbols = [
            f"NSE:{row[0]}" for row in data.get("data", [])
            if row and row[0]
        ]
        return {"symbols": symbols, "scan_type": "momentum"}

    except Exception:
        logger.exception("Chartink scan failed")
        return {"symbols": [], "scan_type": "momentum"}


async def _cache_results(results: dict[str, Any]) -> None:
    """Cache scan results to Redis DB 3."""
    import aioredis

    redis = aioredis.from_url("redis://pulse:6379/3")
    try:
        key = f"scanner:premarket:{date.today().isoformat()}"
        await redis.set(key, orjson.dumps(results), ex=86400)
    finally:
        await redis.close()


@app.task(name="tasks.scanner_tasks.run_premarket_scan")
def run_premarket_scan() -> dict[str, Any]:
    """Celery task: run pre-market momentum scan at 08:30 IST."""
    results = asyncio.run(_run_scan())
    asyncio.run(_cache_results(results))

    count = len(results.get("symbols", []))
    logger.info("Pre-market scan: %d symbols found", count)
    return {
        "symbol_count": count,
        "scan_type": results.get("scan_type", "momentum"),
    }
```

**Step 4: Add beat schedule**

In `services/worker/src/celery_app.py`, add:

```python
    "run-scanner-premarket": {
        "task": "tasks.scanner_tasks.run_premarket_scan",
        "schedule": crontab(hour=8, minute=30),
        "options": {"queue": "data"},
    },
```

**Step 5: Run tests, verify pass**

Run: `cd services/worker && python -m pytest tests/test_scanner_tasks.py -v`
Expected: 2 PASSED

**Step 6: Commit**

```bash
git add services/worker/src/tasks/scanner_tasks.py services/worker/tests/test_scanner_tasks.py services/worker/src/celery_app.py
git commit -m "feat(worker): pre-market scanner Celery task wrapping ChartinkScanner"
```

---

### Task 4: VaR Monitor Periodic Task

**Files:**
- Create: `services/worker/src/tasks/risk_tasks.py`
- Modify: `services/worker/src/celery_app.py`
- Create: `services/worker/tests/test_risk_tasks.py`

**Step 1: Write the failing test**

Create `services/worker/tests/test_risk_tasks.py`:

```python
"""Tests for VaR monitor periodic task."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestVaRMonitor:
    def test_var_breach_publishes_alert(self):
        from src.tasks.risk_tasks import _check_var_breach

        var_result = {
            "var_95_1d": -0.08,  # 8% loss
            "portfolio_value": 10000.0,
        }
        threshold = 0.05  # 5% threshold
        breach = _check_var_breach(var_result, threshold)
        assert breach is True

    def test_var_within_threshold_no_alert(self):
        from src.tasks.risk_tasks import _check_var_breach

        var_result = {
            "var_95_1d": -0.03,  # 3% loss
            "portfolio_value": 10000.0,
        }
        threshold = 0.05
        breach = _check_var_breach(var_result, threshold)
        assert breach is False

    def test_task_returns_var_summary(self):
        from src.tasks.risk_tasks import compute_portfolio_var

        with patch("src.tasks.risk_tasks._compute_var", new_callable=AsyncMock) as mock:
            mock.return_value = {
                "var_95_1d": -0.04,
                "var_99_1d": -0.07,
                "portfolio_value": 10000.0,
            }
            result = compute_portfolio_var()
            assert "var_95_1d" in result
            assert result["breach"] is False
```

**Step 2: Run to verify failure**

Run: `cd services/worker && python -m pytest tests/test_risk_tasks.py -v`
Expected: FAIL

**Step 3: Write implementation**

Create `services/worker/src/tasks/risk_tasks.py`:

```python
"""Portfolio VaR monitor — periodic risk assessment.

Wires existing PortfolioRiskEngine.compute_var() (services/backend/src/risk/portfolio_risk.py)
into a 5-minute Celery beat task. Publishes breach alerts to risk.events Kafka topic.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import orjson

from src.celery_app import app

logger = logging.getLogger(__name__)

VAR_BREACH_THRESHOLD = 0.05  # 5% daily VaR threshold


def _check_var_breach(var_result: dict[str, Any], threshold: float = VAR_BREACH_THRESHOLD) -> bool:
    """Check if VaR exceeds threshold."""
    var_95 = abs(var_result.get("var_95_1d", 0.0))
    return var_95 > threshold


async def _compute_var() -> dict[str, Any]:
    """Compute portfolio VaR from current positions."""
    import asyncpg

    from src.tasks.data_tasks import _get_db_url

    pool = await asyncpg.create_pool(_get_db_url(), min_size=1, max_size=2)
    try:
        async with pool.acquire() as conn:
            # Get current positions
            rows = await conn.fetch(
                """SELECT symbol, quantity, avg_entry_price, sector
                FROM positions WHERE quantity != 0"""
            )

            if not rows:
                return {"var_95_1d": 0.0, "var_99_1d": 0.0, "portfolio_value": 0.0}

            # Get recent daily returns for VaR calculation
            symbols = [r["symbol"] for r in rows]
            returns_data = await conn.fetch(
                """SELECT symbol,
                       (close - LAG(close) OVER (PARTITION BY symbol ORDER BY timestamp)) /
                       NULLIF(LAG(close) OVER (PARTITION BY symbol ORDER BY timestamp), 0) as daily_return
                FROM market_data.ohlcv_daily
                WHERE symbol = ANY($1)
                AND timestamp >= NOW() - INTERVAL '60 days'
                ORDER BY symbol, timestamp""",
                symbols,
            )

            # Simple historical VaR
            import numpy as np

            returns = [float(r["daily_return"]) for r in returns_data if r["daily_return"] is not None]
            if len(returns) < 10:
                return {"var_95_1d": 0.0, "var_99_1d": 0.0, "portfolio_value": 0.0}

            portfolio_value = sum(
                float(r["quantity"]) * float(r["avg_entry_price"]) for r in rows
            )
            var_95 = float(np.percentile(returns, 5))  # 5th percentile = 95% VaR
            var_99 = float(np.percentile(returns, 1))

            return {
                "var_95_1d": round(var_95, 6),
                "var_99_1d": round(var_99, 6),
                "portfolio_value": round(portfolio_value, 2),
            }
    finally:
        await pool.close()


async def _publish_breach_alert(var_result: dict[str, Any]) -> None:
    """Publish VaR breach to Redis alert key and Kafka."""
    import aioredis

    redis = aioredis.from_url("redis://pulse:6379/5")
    try:
        await redis.set(
            "risk:var_breach",
            orjson.dumps(var_result),
            ex=300,  # 5 min TTL
        )
    finally:
        await redis.close()

    logger.warning(
        "VaR BREACH: 95%% 1d VaR = %.2f%%, threshold = %.2f%%",
        abs(var_result["var_95_1d"]) * 100,
        VAR_BREACH_THRESHOLD * 100,
    )


@app.task(name="tasks.risk_tasks.compute_portfolio_var")
def compute_portfolio_var() -> dict[str, Any]:
    """Celery task: compute portfolio VaR every 5 minutes during market hours."""
    var_result = asyncio.run(_compute_var())

    breach = _check_var_breach(var_result)
    if breach:
        asyncio.run(_publish_breach_alert(var_result))

    var_result["breach"] = breach
    return var_result
```

**Step 4: Add beat schedule**

In `services/worker/src/celery_app.py`, add:

```python
    "var-monitor-5m": {
        "task": "tasks.risk_tasks.compute_portfolio_var",
        "schedule": 300.0,
        "options": {"queue": "compliance"},
    },
```

**Step 5: Run tests, verify pass**

Run: `cd services/worker && python -m pytest tests/test_risk_tasks.py -v`
Expected: 3 PASSED

**Step 6: Commit**

```bash
git add services/worker/src/tasks/risk_tasks.py services/worker/tests/test_risk_tasks.py services/worker/src/celery_app.py
git commit -m "feat(worker): VaR monitor 5-min periodic task with breach alerting"
```

---

### Task 5: tsfresh Feature Engineering

**Files:**
- Modify: `services/worker/src/ml/feature_engineering.py` (extend OfflineFeatureEngineer)
- Modify: `services/worker/requirements.txt`
- Create: `services/worker/tests/test_tsfresh_features.py`

**Step 1: Write the failing test**

Create `services/worker/tests/test_tsfresh_features.py`:

```python
"""Tests for tsfresh feature extraction integration."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


class TestTsfreshFeatures:
    def _make_ohlcv(self, n: int = 100) -> pd.DataFrame:
        """Create synthetic OHLCV data."""
        np.random.seed(42)
        close = 100 + np.cumsum(np.random.randn(n) * 0.5)
        return pd.DataFrame({
            "timestamp": pd.date_range("2026-01-01", periods=n, freq="1min"),
            "open": close + np.random.randn(n) * 0.1,
            "high": close + abs(np.random.randn(n) * 0.5),
            "low": close - abs(np.random.randn(n) * 0.5),
            "close": close,
            "volume": np.random.randint(1000, 10000, n),
            "symbol": "NSE:RELIANCE",
        })

    def test_tsfresh_features_extracted(self):
        from src.ml.feature_engineering import compute_tsfresh_features

        df = self._make_ohlcv(200)
        features = compute_tsfresh_features(df)
        assert isinstance(features, pd.DataFrame)
        assert len(features.columns) > 10  # At least 10 features
        assert not features.empty

    def test_tsfresh_feature_names_stable(self):
        from src.ml.feature_engineering import TSFRESH_FINANCIAL_PARAMS

        assert "autocorrelation" in TSFRESH_FINANCIAL_PARAMS
        assert "sample_entropy" in TSFRESH_FINANCIAL_PARAMS
        assert "kurtosis" in TSFRESH_FINANCIAL_PARAMS

    def test_tsfresh_handles_short_series(self):
        from src.ml.feature_engineering import compute_tsfresh_features

        df = self._make_ohlcv(10)  # Very short series
        features = compute_tsfresh_features(df)
        # Should not crash, may have NaN features
        assert isinstance(features, pd.DataFrame)

    def test_combined_feature_count(self):
        from src.ml.feature_engineering import OfflineFeatureEngineer

        eng = OfflineFeatureEngineer(use_tsfresh=True)
        assert eng.feature_count > 42  # More than pandas-ta alone

    def test_without_tsfresh_fallback(self):
        from src.ml.feature_engineering import OfflineFeatureEngineer

        eng = OfflineFeatureEngineer(use_tsfresh=False)
        assert eng.feature_count > 0
```

**Step 2: Run to verify failure**

Run: `cd services/worker && python -m pytest tests/test_tsfresh_features.py -v`
Expected: FAIL

**Step 3: Add tsfresh to requirements**

In `services/worker/requirements.txt`, add:

```
tsfresh>=0.20.0
```

**Step 4: Extend feature_engineering.py**

In `services/worker/src/ml/feature_engineering.py`, add the following after the existing imports (around line 10):

```python
from __future__ import annotations

import logging
from typing import Any, ClassVar

import pandas as pd

logger = logging.getLogger(__name__)
```

Add the tsfresh constants and function after the existing `IndicatorComputer` class:

```python
# Financially-relevant tsfresh feature subset
TSFRESH_FINANCIAL_PARAMS: dict[str, Any] = {
    "autocorrelation": [{"lag": i} for i in range(1, 11)],
    "partial_autocorrelation": [{"lag": i} for i in range(1, 6)],
    "sample_entropy": None,
    "c3": [{"lag": 1}, {"lag": 2}, {"lag": 3}],
    "number_peaks": [{"n": 3}, {"n": 5}, {"n": 10}],
    "skewness": None,
    "kurtosis": None,
    "longest_strike_above_mean": None,
    "longest_strike_below_mean": None,
    "agg_autocorrelation": [
        {"f_agg": "mean", "maxlag": 10},
        {"f_agg": "var", "maxlag": 10},
    ],
    "change_quantiles": [
        {"ql": 0.1, "qh": 0.9, "isabs": True, "f_agg": "mean"},
    ],
    "approximate_entropy": [{"m": 2, "r": 0.1}],
}


def compute_tsfresh_features(ohlcv_df: pd.DataFrame) -> pd.DataFrame:
    """Extract tsfresh features from close+volume series.

    Uses curated financial feature subset (~50 features).
    Falls back to empty DataFrame if tsfresh unavailable.
    """
    try:
        from tsfresh import extract_features
    except ImportError:
        logger.warning("tsfresh not installed, skipping temporal features")
        return pd.DataFrame()

    # tsfresh expects long-format with id, time, value columns
    df = ohlcv_df[["symbol", "timestamp", "close", "volume"]].copy()
    df = df.melt(
        id_vars=["symbol", "timestamp"],
        value_vars=["close", "volume"],
        var_name="kind",
        value_name="value",
    )

    try:
        features = extract_features(
            df,
            column_id="symbol",
            column_sort="timestamp",
            column_kind="kind",
            column_value="value",
            default_fc_parameters=TSFRESH_FINANCIAL_PARAMS,
            n_jobs=1,
            disable_progressbar=True,
        )
        return features.fillna(0.0)
    except Exception:
        logger.exception("tsfresh extraction failed")
        return pd.DataFrame()
```

Modify the existing `OfflineFeatureEngineer.__init__` to accept `use_tsfresh` parameter and update `feature_count`:

```python
class OfflineFeatureEngineer:
    def __init__(self, use_tsfresh: bool = False):
        self._feature_computer = FeatureComputer()
        self._indicator_computer = IndicatorComputer()
        self._use_tsfresh = use_tsfresh
        self._tsfresh_count = 0
        if use_tsfresh:
            try:
                import tsfresh
                self._tsfresh_count = len(TSFRESH_FINANCIAL_PARAMS) * 3  # ~50 features
            except ImportError:
                self._use_tsfresh = False

    @property
    def feature_count(self) -> int:
        return self._feature_computer.feature_count + self._tsfresh_count
```

**Step 5: Run tests, verify pass**

Run: `cd services/worker && python -m pytest tests/test_tsfresh_features.py -v`
Expected: 5 PASSED

**Step 6: Commit**

```bash
git add services/worker/src/ml/feature_engineering.py services/worker/tests/test_tsfresh_features.py services/worker/requirements.txt
git commit -m "feat(ml): tsfresh temporal feature extraction with curated financial subset"
```

---

## Phase 2 — Analytics Extensions

> Tasks 6-7 depend on Phase 1 DB tables being present. Can run in parallel with each other.

---

### Task 6: Factor Attribution — Extend PerformanceAttributionEngine

**Files:**
- Modify: `services/backend/src/analytics/performance_attribution.py` (add brinson_decompose)
- Modify: `services/backend/src/api/v1/endpoints/analytics.py` (add /brinson endpoint)
- Modify: `services/worker/src/celery_app.py` (add beat schedule)
- Create: `services/worker/src/tasks/attribution_tasks.py`
- Modify: `services/worker/requirements.txt` (add quantstats-lumi)
- Modify: `infrastructure/timescaledb/init.sql` (add factor_attribution table)
- Create: `services/backend/tests/test_brinson_attribution.py`
- Create: `services/worker/tests/test_attribution_tasks.py`

**Step 1: Write failing tests for Brinson math**

Create `services/backend/tests/test_brinson_attribution.py`:

```python
"""Tests for Brinson-Fachler factor attribution."""
from __future__ import annotations

import pytest


class TestBrinsonFachler:
    def test_allocation_effect(self):
        """When we overweight a good sector, allocation effect is positive."""
        from src.analytics.performance_attribution import brinson_decompose

        result = brinson_decompose(
            portfolio_weights={"IT": 0.6, "Finance": 0.4},
            benchmark_weights={"IT": 0.4, "Finance": 0.6},
            portfolio_returns={"IT": 0.05, "Finance": 0.02},
            benchmark_returns={"IT": 0.04, "Finance": 0.03},
        )
        # Overweighted IT (good sector) → positive allocation
        assert result.allocation_effect > 0

    def test_selection_effect(self):
        """When our stock picks beat benchmark in a sector, selection is positive."""
        from src.analytics.performance_attribution import brinson_decompose

        result = brinson_decompose(
            portfolio_weights={"IT": 0.5, "Finance": 0.5},
            benchmark_weights={"IT": 0.5, "Finance": 0.5},
            portfolio_returns={"IT": 0.08, "Finance": 0.03},
            benchmark_returns={"IT": 0.04, "Finance": 0.03},
        )
        # Same weights but better IT picks → positive selection
        assert result.selection_effect > 0
        assert result.allocation_effect == pytest.approx(0.0, abs=1e-10)

    def test_total_active_return_decomposition(self):
        """Allocation + selection + interaction = total active return."""
        from src.analytics.performance_attribution import brinson_decompose

        result = brinson_decompose(
            portfolio_weights={"IT": 0.7, "Finance": 0.3},
            benchmark_weights={"IT": 0.4, "Finance": 0.6},
            portfolio_returns={"IT": 0.10, "Finance": 0.02},
            benchmark_returns={"IT": 0.06, "Finance": 0.04},
        )
        total = result.allocation_effect + result.selection_effect + result.interaction_effect
        assert total == pytest.approx(result.active_return, abs=1e-10)

    def test_empty_sectors(self):
        from src.analytics.performance_attribution import brinson_decompose

        result = brinson_decompose(
            portfolio_weights={}, benchmark_weights={},
            portfolio_returns={}, benchmark_returns={},
        )
        assert result.active_return == 0.0

    def test_single_sector(self):
        from src.analytics.performance_attribution import brinson_decompose

        result = brinson_decompose(
            portfolio_weights={"IT": 1.0},
            benchmark_weights={"IT": 1.0},
            portfolio_returns={"IT": 0.05},
            benchmark_returns={"IT": 0.03},
        )
        assert result.active_return == pytest.approx(0.02, abs=1e-10)
        assert result.selection_effect == pytest.approx(0.02, abs=1e-10)
        assert result.allocation_effect == pytest.approx(0.0, abs=1e-10)

    def test_sector_contributions_returned(self):
        from src.analytics.performance_attribution import brinson_decompose

        result = brinson_decompose(
            portfolio_weights={"IT": 0.6, "Finance": 0.4},
            benchmark_weights={"IT": 0.5, "Finance": 0.5},
            portfolio_returns={"IT": 0.05, "Finance": 0.03},
            benchmark_returns={"IT": 0.04, "Finance": 0.02},
        )
        assert len(result.sectors) == 2
        assert result.sectors[0].sector in ("IT", "Finance")
```

**Step 2: Run to verify failure**

Run: `cd services/backend && python -m pytest tests/test_brinson_attribution.py -v`
Expected: FAIL with `cannot import name 'brinson_decompose'`

**Step 3: Add Brinson math to existing engine**

In `services/backend/src/analytics/performance_attribution.py`, add dataclasses and function after the existing `PerformanceAttributionEngine` class:

```python
@dataclass(frozen=True, slots=True)
class SectorAttribution:
    """Attribution breakdown for a single sector."""
    sector: str
    portfolio_weight: float
    benchmark_weight: float
    portfolio_return: float
    benchmark_return: float
    allocation_effect: float
    selection_effect: float
    interaction_effect: float


@dataclass(frozen=True, slots=True)
class BrinsonResult:
    """Brinson-Fachler attribution result."""
    portfolio_return: float
    benchmark_return: float
    active_return: float
    allocation_effect: float
    selection_effect: float
    interaction_effect: float
    sectors: list[SectorAttribution]


def brinson_decompose(
    portfolio_weights: dict[str, float],
    benchmark_weights: dict[str, float],
    portfolio_returns: dict[str, float],
    benchmark_returns: dict[str, float],
) -> BrinsonResult:
    """Brinson-Fachler return attribution.

    Decomposes active return into:
    - Allocation effect: right sectors? (wp - wb) * (rb_sector - rb_total)
    - Selection effect: right stocks? wb * (rp_sector - rb_sector)
    - Interaction effect: cross-term (wp - wb) * (rp_sector - rb_sector)

    Pure math — no I/O, no infrastructure imports.
    """
    all_sectors = set(portfolio_weights) | set(benchmark_weights)
    if not all_sectors:
        return BrinsonResult(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, [])

    # Total benchmark return
    rb_total = sum(
        benchmark_weights.get(s, 0.0) * benchmark_returns.get(s, 0.0)
        for s in all_sectors
    )
    rp_total = sum(
        portfolio_weights.get(s, 0.0) * portfolio_returns.get(s, 0.0)
        for s in all_sectors
    )

    sectors: list[SectorAttribution] = []
    total_alloc = 0.0
    total_select = 0.0
    total_interact = 0.0

    for sector in sorted(all_sectors):
        wp = portfolio_weights.get(sector, 0.0)
        wb = benchmark_weights.get(sector, 0.0)
        rp = portfolio_returns.get(sector, 0.0)
        rb = benchmark_returns.get(sector, 0.0)

        alloc = (wp - wb) * (rb - rb_total)
        select = wb * (rp - rb)
        interact = (wp - wb) * (rp - rb)

        total_alloc += alloc
        total_select += select
        total_interact += interact

        sectors.append(SectorAttribution(
            sector=sector,
            portfolio_weight=wp,
            benchmark_weight=wb,
            portfolio_return=rp,
            benchmark_return=rb,
            allocation_effect=alloc,
            selection_effect=select,
            interaction_effect=interact,
        ))

    active = rp_total - rb_total

    return BrinsonResult(
        portfolio_return=rp_total,
        benchmark_return=rb_total,
        active_return=active,
        allocation_effect=total_alloc,
        selection_effect=total_select,
        interaction_effect=total_interact,
        sectors=sectors,
    )
```

**Step 4: Run tests, verify pass**

Run: `cd services/backend && python -m pytest tests/test_brinson_attribution.py -v`
Expected: 6 PASSED

**Step 5: Add factor_attribution table to init.sql**

In `infrastructure/timescaledb/init.sql`, add in the `analytics` schema:

```sql
CREATE TABLE IF NOT EXISTS analytics.factor_attribution (
    trade_date DATE NOT NULL,
    period_days INTEGER NOT NULL,
    portfolio_return NUMERIC(10,6),
    benchmark_return NUMERIC(10,6),
    active_return NUMERIC(10,6),
    allocation_effect NUMERIC(10,6),
    selection_effect NUMERIC(10,6),
    interaction_effect NUMERIC(10,6),
    sector_details JSONB,
    computed_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (trade_date, period_days)
);
```

**Step 6: Add /brinson endpoint to analytics.py**

In `services/backend/src/api/v1/endpoints/analytics.py`, add:

```python
@router.get("/attribution/brinson")
@limiter.limit("10/minute")
async def get_brinson_attribution(
    request: Request,
    period: int = Query(default=20, ge=1, le=252),
    db=Depends(get_db_pool),
    _user=Depends(require_roles("admin", "trader")),
):
    """Brinson-Fachler factor attribution vs Nifty 50 benchmark."""
    from ..analytics.performance_attribution import brinson_decompose
    # Load portfolio trades, compute sector weights/returns,
    # load Nifty 50 benchmark from ohlcv_daily, call brinson_decompose
    ...
```

**Step 7: Add quantstats-lumi to worker requirements**

In `services/worker/requirements.txt`: `quantstats-lumi>=1.1.0`

**Step 8: Create attribution Celery task**

Create `services/worker/src/tasks/attribution_tasks.py` (daily at 16:15 IST).

**Step 9: Add beat schedule**

```python
    "factor-attribution-daily": {
        "task": "tasks.attribution_tasks.compute_attribution",
        "schedule": crontab(hour=16, minute=15),
        "options": {"queue": "data"},
    },
```

**Step 10: Commit**

```bash
git add services/backend/src/analytics/performance_attribution.py services/backend/tests/test_brinson_attribution.py services/backend/src/api/v1/endpoints/analytics.py infrastructure/timescaledb/init.sql services/worker/src/tasks/attribution_tasks.py services/worker/src/celery_app.py services/worker/requirements.txt
git commit -m "feat(analytics): Brinson-Fachler factor attribution extending existing engine"
```

---

### Task 7: Portfolio Optimization — PyPortfolioOpt Wrapper

**Files:**
- Create: `packages/chetak-analytics-common/src/chetak_analytics_common/portfolio_optimizer.py`
- Modify: `services/worker/src/tasks/autopilot_tasks.py`
- Modify: `services/worker/requirements.txt`
- Create: `packages/chetak-analytics-common/tests/test_portfolio_optimizer.py`

**Step 1: Write failing tests**

Create `packages/chetak-analytics-common/tests/test_portfolio_optimizer.py`:

```python
"""Tests for PyPortfolioOpt wrapper."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


class TestPortfolioOptimizer:
    def _make_returns(self, n_assets: int = 5, n_days: int = 60) -> pd.DataFrame:
        np.random.seed(42)
        return pd.DataFrame(
            np.random.randn(n_days, n_assets) * 0.02,
            columns=[f"strategy_{i}" for i in range(n_assets)],
        )

    def test_hrp_returns_valid_weights(self):
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        opt = PortfolioOptimizer()
        returns = self._make_returns()
        weights = opt.optimize_hrp(returns)
        assert isinstance(weights, dict)
        assert len(weights) == 5
        assert all(0 <= w <= 1 for w in weights.values())
        assert abs(sum(weights.values()) - 1.0) < 0.01

    def test_efficient_frontier_max_sharpe(self):
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        opt = PortfolioOptimizer()
        returns = self._make_returns()
        weights = opt.optimize_efficient_frontier(returns, target="max_sharpe")
        assert isinstance(weights, dict)
        assert abs(sum(weights.values()) - 1.0) < 0.01

    def test_efficient_frontier_min_vol(self):
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        opt = PortfolioOptimizer()
        returns = self._make_returns()
        weights = opt.optimize_efficient_frontier(returns, target="min_volatility")
        assert isinstance(weights, dict)

    def test_black_litterman_with_views(self):
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        opt = PortfolioOptimizer()
        returns = self._make_returns()
        views = {"strategy_0": 0.10, "strategy_1": -0.05}
        weights = opt.optimize_black_litterman(returns, views)
        assert isinstance(weights, dict)

    def test_compare_methods(self):
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        opt = PortfolioOptimizer()
        returns = self._make_returns()
        comparison = opt.compare_methods(returns)
        assert "hrp" in comparison
        assert "max_sharpe" in comparison

    def test_risk_free_rate_india(self):
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        opt = PortfolioOptimizer()
        assert opt.RISK_FREE_RATE == 0.07  # India 10Y ~7%

    def test_too_few_assets_returns_equal_weight(self):
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        opt = PortfolioOptimizer()
        returns = self._make_returns(n_assets=2, n_days=10)
        weights = opt.optimize_hrp(returns)
        # HRP should still work with 2 assets
        assert len(weights) == 2
```

**Step 2: Run to verify failure**

Run: `cd packages/chetak-analytics-common && python -m pytest tests/test_portfolio_optimizer.py -v`
Expected: FAIL

**Step 3: Add pyportfolioopt to requirements**

In `services/worker/requirements.txt`: `pyportfolioopt>=1.5.4`

Also add to `packages/chetak-analytics-common/setup.cfg` under `install_requires` or `extras_require`:
```
[options.extras_require]
optimization = pyportfolioopt>=1.5.4
```

**Step 4: Write implementation**

Create `packages/chetak-analytics-common/src/chetak_analytics_common/portfolio_optimizer.py`:

```python
"""Portfolio optimization via PyPortfolioOpt.

Wraps HRP, Efficient Frontier, and Black-Litterman for strategy allocation.
Pure Q-Logic — PyPortfolioOpt is a math library, no I/O.
Risk-free rate: 7% (India 10Y government bond yield).

Usage:
    optimizer = PortfolioOptimizer()
    weights = optimizer.optimize_hrp(returns_df)  # Most robust for small portfolios
"""
from __future__ import annotations

import logging
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)


class PortfolioOptimizer:
    """Strategy allocation via PyPortfolioOpt.

    Three optimization methods:
    - HRP: No covariance inversion needed. Best for <50 assets, short history.
    - Efficient Frontier: Classic Markowitz. Needs stable covariance.
    - Black-Litterman: Incorporates quant views (backtest Sharpe ratios).

    Falls back to equal weight if optimization fails.
    """

    RISK_FREE_RATE: float = 0.07  # India 10Y ~7%

    def optimize_hrp(self, returns: pd.DataFrame) -> dict[str, float]:
        """Hierarchical Risk Parity — most robust for our use case."""
        try:
            from pypfopt import HRPOpt

            hrp = HRPOpt(returns)
            weights = hrp.optimize()
            return dict(weights)
        except Exception:
            logger.exception("HRP optimization failed, falling back to equal weight")
            return self._equal_weight(returns.columns)

    def optimize_efficient_frontier(
        self, returns: pd.DataFrame, target: str = "max_sharpe",
    ) -> dict[str, float]:
        """Mean-Variance Optimization with Ledoit-Wolf shrinkage."""
        try:
            from pypfopt import EfficientFrontier, expected_returns, risk_models

            mu = expected_returns.mean_historical_return(
                returns, compounding=True, frequency=252,
            )
            cov = risk_models.CovarianceShrinkage(returns).ledoit_wolf()
            ef = EfficientFrontier(mu, cov, weight_bounds=(0, 1))

            if target == "max_sharpe":
                ef.max_sharpe(risk_free_rate=self.RISK_FREE_RATE)
            elif target == "min_volatility":
                ef.min_volatility()
            elif target == "max_quadratic_utility":
                ef.max_quadratic_utility(risk_aversion=2.5)
            else:
                ef.max_sharpe(risk_free_rate=self.RISK_FREE_RATE)

            return ef.clean_weights()
        except Exception:
            logger.exception("EF optimization failed, falling back to equal weight")
            return self._equal_weight(returns.columns)

    def optimize_black_litterman(
        self, returns: pd.DataFrame,
        views: dict[str, float],
        view_confidences: list[float] | None = None,
    ) -> dict[str, float]:
        """Black-Litterman with quant views from backtest/live Sharpe."""
        try:
            from pypfopt import BlackLittermanModel, EfficientFrontier, risk_models

            cov = risk_models.CovarianceShrinkage(returns).ledoit_wolf()
            omega = "idzorek" if view_confidences else "default"
            bl = BlackLittermanModel(
                cov, absolute_views=views, omega=omega,
                view_confidences=view_confidences, tau=0.05,
            )
            bl_returns = bl.bl_returns()
            ef = EfficientFrontier(bl_returns, cov)
            ef.max_sharpe(risk_free_rate=self.RISK_FREE_RATE)
            return ef.clean_weights()
        except Exception:
            logger.exception("BL optimization failed, falling back to HRP")
            return self.optimize_hrp(returns)

    def compare_methods(self, returns: pd.DataFrame) -> dict[str, dict[str, float]]:
        """Compare all optimization methods side-by-side."""
        return {
            "hrp": self.optimize_hrp(returns),
            "max_sharpe": self.optimize_efficient_frontier(returns, "max_sharpe"),
            "min_volatility": self.optimize_efficient_frontier(returns, "min_volatility"),
        }

    @staticmethod
    def _equal_weight(columns: pd.Index) -> dict[str, float]:
        n = len(columns)
        if n == 0:
            return {}
        w = 1.0 / n
        return {col: w for col in columns}
```

**Step 5: Wire into autopilot_tasks.py**

In `services/worker/src/tasks/autopilot_tasks.py`, add HRP upgrade path:

```python
# After existing allocation logic, add:
import os
optimization_method = os.environ.get("PORTFOLIO_OPTIMIZATION_METHOD", "half_kelly")
if optimization_method == "hrp" and len(active_strategies) >= 5:
    from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer
    optimizer = PortfolioOptimizer()
    weights = optimizer.optimize_hrp(returns_df)
    # ... convert weights to allocation decisions
```

**Step 6: Run tests, verify pass**

Run: `cd packages/chetak-analytics-common && python -m pytest tests/test_portfolio_optimizer.py -v`
Expected: 7 PASSED

**Step 7: Commit**

```bash
git add packages/chetak-analytics-common/src/chetak_analytics_common/portfolio_optimizer.py packages/chetak-analytics-common/tests/test_portfolio_optimizer.py services/worker/src/tasks/autopilot_tasks.py services/worker/requirements.txt
git commit -m "feat(analytics): PyPortfolioOpt wrapper with HRP/EF/BL optimization"
```

---

## Phase 3 — New Pipelines (Heaviest)

> Tasks 8-9 are independent and can run in parallel.

---

### Task 8: NLP/Sentiment Pipeline — Data Models + Scorer

**Files:**
- Create: `packages/chetak-models/src/chetak_models/sentiment.py`
- Create: `services/worker/src/ml/sentiment_scorer.py`
- Create: `services/worker/tests/test_sentiment_scorer.py`
- Modify: `services/worker/requirements.txt`

**Step 1: Write failing tests**

Create `services/worker/tests/test_sentiment_scorer.py`:

```python
"""Tests for FinBERT sentiment scorer."""
from __future__ import annotations

import pytest


class TestSentimentScorer:
    def test_to_numeric_positive(self):
        from src.ml.sentiment_scorer import SentimentScorer

        scorer = SentimentScorer.__new__(SentimentScorer)  # Skip model loading
        assert scorer.to_numeric("positive", 0.95) == pytest.approx(0.95)

    def test_to_numeric_negative(self):
        from src.ml.sentiment_scorer import SentimentScorer

        scorer = SentimentScorer.__new__(SentimentScorer)
        assert scorer.to_numeric("negative", 0.80) == pytest.approx(-0.80)

    def test_to_numeric_neutral(self):
        from src.ml.sentiment_scorer import SentimentScorer

        scorer = SentimentScorer.__new__(SentimentScorer)
        assert scorer.to_numeric("neutral", 0.70) == pytest.approx(0.0)

    def test_aggregate_scores_weighted(self):
        from src.ml.sentiment_scorer import aggregate_sentiment_scores

        scores = [
            {"score": 0.8, "confidence": 0.9, "recency_weight": 1.0},
            {"score": -0.3, "confidence": 0.7, "recency_weight": 0.5},
        ]
        result = aggregate_sentiment_scores(scores)
        assert -1.0 <= result["score"] <= 1.0
        assert result["article_count"] == 2

    def test_aggregate_empty_returns_neutral(self):
        from src.ml.sentiment_scorer import aggregate_sentiment_scores

        result = aggregate_sentiment_scores([])
        assert result["score"] == 0.0
        assert result["confidence"] == 0.0

    def test_score_clamped(self):
        from src.ml.sentiment_scorer import SentimentScorer

        scorer = SentimentScorer.__new__(SentimentScorer)
        assert scorer.to_numeric("positive", 1.5) == pytest.approx(1.0)
        assert scorer.to_numeric("negative", 1.5) == pytest.approx(-1.0)
```

**Step 2: Write implementation**

Create `services/worker/src/ml/sentiment_scorer.py`:

```python
"""FinBERT-based financial sentiment scorer.

Uses ProsusAI/finbert (438MB, 110M params) for financial text classification.
CPU-only inference. Model loaded once at startup, cached.
Memory: ~500MB model + ~200MB inference overhead.
Latency: ~50-200ms per sentence on CPU.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class SentimentScorer:
    """FinBERT sentiment scorer with batch inference.

    Lazy-loads transformers pipeline on first use.
    """

    def __init__(self) -> None:
        self._pipe = None

    def _ensure_model(self) -> None:
        if self._pipe is not None:
            return
        from transformers import pipeline

        logger.info("Loading FinBERT model (ProsusAI/finbert)...")
        self._pipe = pipeline(
            "text-classification",
            model="ProsusAI/finbert",
            tokenizer="ProsusAI/finbert",
            device=-1,
            batch_size=16,
            truncation=True,
            max_length=512,
        )
        logger.info("FinBERT model loaded.")

    def score_batch(self, texts: list[str]) -> list[tuple[str, float]]:
        """Score batch of texts. Returns [(label, confidence), ...]."""
        self._ensure_model()
        assert self._pipe is not None
        results = self._pipe(texts)
        return [(r["label"], r["score"]) for r in results]

    def to_numeric(self, label: str, confidence: float) -> float:
        """Convert label+confidence to -1.0..+1.0 score."""
        confidence = min(max(confidence, 0.0), 1.0)
        if label == "positive":
            return confidence
        elif label == "negative":
            return -confidence
        return 0.0


def aggregate_sentiment_scores(scores: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate multiple article scores into a single symbol sentiment.

    Weights by confidence × recency_weight.
    """
    if not scores:
        return {"score": 0.0, "confidence": 0.0, "article_count": 0}

    total_weight = 0.0
    weighted_score = 0.0
    total_confidence = 0.0

    for s in scores:
        w = s.get("confidence", 0.5) * s.get("recency_weight", 1.0)
        weighted_score += s["score"] * w
        total_confidence += s.get("confidence", 0.5)
        total_weight += w

    if total_weight == 0:
        return {"score": 0.0, "confidence": 0.0, "article_count": len(scores)}

    return {
        "score": max(-1.0, min(1.0, weighted_score / total_weight)),
        "confidence": total_confidence / len(scores),
        "article_count": len(scores),
    }
```

Create `packages/chetak-models/src/chetak_models/sentiment.py`:

```python
"""Sentiment data models."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class NewsArticle:
    url: str
    title: str
    text: str
    source: str
    published_at: datetime
    symbols: list[str]


@dataclass(frozen=True, slots=True)
class SentimentResult:
    symbol: str
    score: float
    confidence: float
    article_count: int
    source_breakdown: dict[str, float]
    computed_at: datetime
```

**Step 3: Add dependencies**

In `services/worker/requirements.txt`:
```
transformers>=4.40.0
newspaper4k>=0.9.3
feedparser>=6.0.0
```

**Step 4: Run tests, verify pass**

Run: `cd services/worker && python -m pytest tests/test_sentiment_scorer.py -v`
Expected: 6 PASSED

**Step 5: Commit**

```bash
git add services/worker/src/ml/sentiment_scorer.py services/worker/tests/test_sentiment_scorer.py packages/chetak-models/src/chetak_models/sentiment.py services/worker/requirements.txt
git commit -m "feat(ml): FinBERT sentiment scorer with aggregation"
```

---

### Task 9: NLP/Sentiment Pipeline — News Collector + Celery Tasks + Signal Integration

**Files:**
- Create: `services/worker/src/ml/news_collector.py`
- Create: `services/worker/src/ml/symbol_extractor.py`
- Create: `services/worker/src/tasks/sentiment_tasks.py`
- Modify: `services/worker/src/celery_app.py`
- Modify: `services/strategy-engine/src/services/signal_service.py`
- Modify: `infrastructure/timescaledb/init.sql`
- Create: `services/worker/tests/test_news_collector.py`
- Create: `services/worker/tests/test_symbol_extractor.py`

This task wires the full sentiment pipeline end-to-end: RSS collection → article extraction → symbol mapping → FinBERT scoring → Redis cache → brain signal modifier.

**Step 1: Write tests for news collector and symbol extractor**

**Step 2: Implement NewsCollector (newspaper4k + feedparser for Indian RSS)**

**Step 3: Implement SymbolExtractor (maps articles to NSE symbols via instruments cache)**

**Step 4: Create sentiment Celery tasks (collect-news + score-sentiment)**

**Step 5: Add beat schedules (08:50 IST, */30 min 09:00-16:00)**

**Step 6: Add sentiment_scores table to init.sql**

**Step 7: Wire signal_service.py sentiment modifier (ml_penalty *= 1 + score*0.2)**

**Step 8: Run all tests, commit**

```bash
git commit -m "feat(sentiment): end-to-end NLP pipeline — RSS → FinBERT → signal modifier"
```

---

### Task 10: Options Strategies — QuantLib Pricer

**Files:**
- Create: `packages/chetak-analytics-common/src/chetak_analytics_common/options/quantlib_pricer.py`
- Create: `packages/chetak-analytics-common/tests/test_quantlib_pricer.py`

**Step 1: Write failing tests (price, Greeks, IV against known BS values)**

**Step 2: Implement QuantLibPricer wrapping QuantLib v1.41 (lazy import, fallback to existing BlackScholesModel)**

**Step 3: Cross-validate QuantLib vs existing BlackScholesModel (delta, gamma, theta must agree within 1%)**

**Step 4: Run tests, commit**

```bash
git commit -m "feat(options): QuantLib pricer with fallback to custom BlackScholesModel"
```

---

### Task 11: Options Strategies — 4 Concrete Implementations

**Files:**
- Create: `packages/chetak-strategies/src/chetak_strategies/options/covered_call.py`
- Create: `packages/chetak-strategies/src/chetak_strategies/options/bull_call_spread.py`
- Create: `packages/chetak-strategies/src/chetak_strategies/options/iron_condor.py`
- Create: `packages/chetak-strategies/src/chetak_strategies/options/straddle.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/options/__init__.py`
- Create: `packages/chetak-strategies/tests/test_covered_call.py`
- Create: `packages/chetak-strategies/tests/test_bull_call_spread.py`
- Create: `packages/chetak-strategies/tests/test_iron_condor.py`
- Create: `packages/chetak-strategies/tests/test_straddle.py`

Each strategy follows the pattern:
1. Inherits `OptionsStrategy` base class
2. Registered via `@register_strategy("name")`
3. Has `regime_affinity` dict and `adjust_for_regime()` method
4. Uses existing `MultiLegBuilder` for leg construction
5. Uses `InstrumentMetadataCache.lot_size` for dynamic lot sizes
6. ~80-120 lines per strategy

**Step 1: Write 8 tests per strategy (entry signal, exit signal, regime adjustment, strike selection, max loss, profit target, leg construction, edge cases)**

**Step 2: Implement each strategy one at a time, verifying tests pass after each**

**Step 3: Register all 4 in `__init__.py`**

**Step 4: Run full strategy test suite, commit**

```bash
git commit -m "feat(options): 4 concrete strategies — covered call, bull spread, iron condor, straddle"
```

---

## Phase 4 — Documentation & Verification

---

### Task 12: Update Documentation + CHANGELOG

**Files:**
- Modify: `CHANGELOG.md`
- Modify: `CLAUDE.md` (root)
- Modify: `docs/design/IMPLEMENTATION_STATUS.md`
- Modify: `docs/DATA_FLOWS.md`

**Step 1: Add CHANGELOG entry for v2.4.0**

**Step 2: Update CLAUDE.md Quick Reference (add flower port 5555, celery-exporter 9808)**

**Step 3: Update CLAUDE.md Celery Beat section with 6 new tasks**

**Step 4: Update CLAUDE.md Redis DB sections with new keys**

**Step 5: Update DATA_FLOWS.md with new Kafka topic (trading.events.sentiment)**

**Step 6: Update IMPLEMENTATION_STATUS.md with new feature status**

**Step 7: Commit**

```bash
git commit -m "docs: update CHANGELOG, CLAUDE.md, DATA_FLOWS for v2.4 gap features"
```

---

### Task 13: Docker Verify + Integration Test

**Step 1: Run lint**

```bash
ruff check --config pyproject.toml services/ packages/
```

**Step 2: Run all unit tests**

```bash
cd services/backend && pytest tests/ -v
cd services/worker && pytest tests/ -v
cd packages/chetak-analytics-common && pytest tests/ -v
cd packages/chetak-strategies && pytest tests/ -v
cd packages/chetak-models && pytest tests/ -v
```

**Step 3: Verify test count baseline (target: ~2,609 from 2,499 + ~110 new)**

**Step 4: Docker stack verification (if Docker available)**

```bash
bash scripts/docker-verify.sh --skip-build --skip-bootstrap
```

**Step 5: Final commit with test count update**

```bash
git commit -m "chore: verify all tests pass, update test count baseline to ~2,609"
```

---

## Summary

| Phase | Tasks | New Files | Modified Files | New Tests | Dependencies Added |
|-------|-------|-----------|----------------|-----------|-------------------|
| 1 | 1-5 | 8 | 6 | ~25 | jugaad-data, tsfresh |
| 2 | 6-7 | 3 | 5 | ~13 | quantstats-lumi, pyportfolioopt |
| 3 | 8-11 | 12 | 4 | ~60 | transformers, newspaper4k, feedparser, QuantLib |
| 4 | 12-13 | 0 | 6 | 0 | — |
| **Total** | **13** | **~23** | **~21** | **~98** | **8 packages** |

Estimated test count: 2,499 → ~2,597

---

## Execution Notes

- **Parallel execution**: Tasks 1-5 (Phase 1) have zero dependencies — dispatch as parallel agents
- **Heavy deps first**: Install transformers + QuantLib in deps-base Docker image before Phase 3
- **Feature flags**: `PORTFOLIO_OPTIMIZATION_METHOD=half_kelly|hrp` controls optimizer (Task 7)
- **Lazy imports**: All heavy libraries (transformers, QuantLib, tsfresh, pypfopt) use lazy import — tests pass without them installed
- **FinBERT model**: 438MB download on first use. Set `TRANSFORMERS_CACHE=/app/.cache` in guru Docker env
- **NSE blocks bare requests**: Bhavcopy uses jugaad-data (handles cookie dance) or User-Agent headers
