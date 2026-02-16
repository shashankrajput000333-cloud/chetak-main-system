"""Order tasks -- reconciliation, EOD settlement.

Reconciles local order DB state against broker API state every 5 minutes
during market hours.  For each open order the worker calls the backend's
internal ``/internal/orders/{broker_order_id}/status`` endpoint (same
Docker network) which in turn queries the broker adapter.  If the broker
status diverges from the local DB status (e.g. broker says "filled" but
DB still says "submitted"), the DB is updated and the mismatch is logged.
"""
from __future__ import annotations

import logging

import httpx

from ..celery_app import app
from ..config import WorkerConfig
from ..db import create_worker_pool

logger = logging.getLogger(__name__)

# The backend runs in the same Docker Compose network as the worker.
_BACKEND_BASE_URL = "http://backend:8000"


def _get_config() -> WorkerConfig:
    return WorkerConfig()


# ---------------------------------------------------------------------------
# Broker status lookup via backend internal API
# ---------------------------------------------------------------------------

async def _fetch_broker_status(
    client: httpx.AsyncClient,
    broker_name: str,
    broker_order_id: str,
) -> str | None:
    """Ask the backend for the broker-side status of an order.

    Returns one of 'open', 'partial', 'filled', 'cancelled', 'rejected'
    or ``None`` if the call fails (network error, backend down, etc.).
    """
    url = f"{_BACKEND_BASE_URL}/internal/orders/{broker_order_id}/status"
    try:
        resp = await client.get(url, params={"broker": broker_name}, timeout=10.0)
        if resp.status_code == 200:
            data = resp.json()
            return data.get("status")
        logger.warning(
            "Backend status API returned %d for broker_order_id=%s",
            resp.status_code,
            broker_order_id,
        )
    except httpx.HTTPError as exc:
        logger.warning(
            "Cannot reach backend for broker status (broker_order_id=%s): %s",
            broker_order_id,
            exc,
        )
    return None


# ---------------------------------------------------------------------------
# Reconciliation
# ---------------------------------------------------------------------------

async def _async_reconcile() -> dict:
    """Async reconciliation logic.

    1. Fetches all orders in SUBMITTED / PARTIAL state from the DB.
    2. For each order that has a ``broker_order_id``, queries the broker
       (via the backend internal API) for the real status.
    3. If the broker reports a terminal state (filled / cancelled / rejected)
       that differs from the local state, updates the DB row.
    4. Flags stale orders (>30 min in 'submitted') as mismatches.
    """
    config = _get_config()
    reconciled = 0
    mismatches = 0
    updated = 0
    errors = 0

    pool = await create_worker_pool(config)
    try:
        async with pool.acquire() as conn:
            # ----- phase 1: active orders from DB ----------------------------
            rows = await conn.fetch(
                """
                SELECT id, broker_order_id, status, broker_id, strategy_id, symbol
                FROM orders
                WHERE status IN ('submitted', 'partial')
                  AND created_at > NOW() - INTERVAL '1 day'
                ORDER BY created_at DESC
                LIMIT 500
                """
            )
            logger.info("Reconciling %d active orders", len(rows))

            # ----- phase 2: compare with broker state -----------------------
            async with httpx.AsyncClient() as client:
                for row in rows:
                    order_id = str(row["id"])
                    broker_order_id = row["broker_order_id"]
                    local_status = row["status"]
                    broker_name = row.get("broker_id", "")

                    if not broker_order_id:
                        continue

                    broker_status = await _fetch_broker_status(
                        client, broker_name, broker_order_id,
                    )
                    reconciled += 1

                    if broker_status is None:
                        # Backend unreachable or adapter not initialised -- skip
                        continue

                    if broker_status == local_status:
                        # In sync -- nothing to do
                        continue

                    # ---- mismatch detected ----------------------------------
                    mismatches += 1
                    logger.warning(
                        "Status mismatch order=%s: local=%s, broker=%s (via %s)",
                        order_id[:8],
                        local_status,
                        broker_status,
                        broker_name,
                    )

                    # Update local DB to match broker truth
                    if broker_status in ("filled", "cancelled", "rejected"):
                        await conn.execute(
                            """
                            UPDATE orders
                            SET status = $1, updated_at = NOW()
                            WHERE id = $2
                            """,
                            broker_status,
                            row["id"],
                        )
                        updated += 1
                        logger.info(
                            "Order %s updated: %s -> %s",
                            order_id[:8],
                            local_status,
                            broker_status,
                        )

            # ----- phase 3: stale order detection ----------------------------
            stale = await conn.fetch(
                """
                SELECT id, broker_order_id, status
                FROM orders
                WHERE status = 'submitted'
                  AND created_at < NOW() - INTERVAL '30 minutes'
                  AND broker_order_id IS NOT NULL
                  AND broker_order_id != ''
                """
            )
            if stale:
                mismatches += len(stale)
                logger.warning(
                    "Found %d stale submitted orders (>30min): %s",
                    len(stale),
                    [str(r["id"])[:8] for r in stale[:10]],
                )
    except Exception:
        logger.exception("Reconciliation DB error")
        errors += 1
    finally:
        await pool.close()

    return {
        "status": "completed",
        "reconciled": reconciled,
        "mismatches": mismatches,
        "updated": updated,
        "errors": errors,
    }


async def _async_eod_settlement() -> dict:
    """Async EOD settlement: finalise P&L, archive day's positions."""
    config = _get_config()
    settled = 0

    pool = await create_worker_pool(config)
    try:
        async with pool.acquire() as conn:
            # Compute daily P&L per strategy session
            rows = await conn.fetch(
                """
                SELECT ss.id, ss.strategy_id,
                       COALESCE(SUM(f.fill_price_paisa * f.quantity), 0) as total_value
                FROM strategy_sessions ss
                LEFT JOIN orders o ON o.strategy_session_id = ss.id
                LEFT JOIN fills f ON f.order_id = o.id
                WHERE ss.started_at::date = CURRENT_DATE
                  AND ss.status = 'active'
                GROUP BY ss.id, ss.strategy_id
                """
            )
            for row in rows:
                session_id = row["id"]
                # Mark session as completed
                await conn.execute(
                    """
                    UPDATE strategy_sessions
                    SET status = 'completed', ended_at = NOW()
                    WHERE id = $1
                    """,
                    session_id,
                )
                settled += 1

            # Insert daily performance snapshot
            await conn.execute(
                """
                INSERT INTO analytics.strategy_performance (
                    strategy_id, session_date, gross_pnl, net_pnl,
                    total_trades, win_count, loss_count
                )
                SELECT
                    s.strategy_id,
                    CURRENT_DATE,
                    COALESCE(SUM(CASE WHEN o.side = 'SELL' THEN f.fill_price_paisa * f.quantity
                                      ELSE -f.fill_price_paisa * f.quantity END), 0) / 100.0,
                    0, -- net_pnl computed separately with fees
                    COUNT(DISTINCT o.id),
                    0, 0  -- win/loss computed separately
                FROM strategy_sessions s
                JOIN orders o ON o.strategy_session_id = s.id
                JOIN fills f ON f.order_id = o.id
                WHERE s.started_at::date = CURRENT_DATE
                GROUP BY s.strategy_id
                ON CONFLICT DO NOTHING
                """
            )
            logger.info("EOD settlement: %d sessions finalised", settled)
    except Exception:
        logger.exception("EOD settlement error")
    finally:
        await pool.close()

    return {"status": "completed", "strategies_settled": settled}


async def _async_sync_positions() -> dict:
    """Sync positions with broker and log discrepancies to audit_log."""
    config = _get_config()
    discrepancies = 0

    pool = await create_worker_pool(config)
    try:
        async with pool.acquire() as conn:
            # Batch-fetch all OMS positions in a single query (avoids N+1)
            oms_positions = await conn.fetch(
                """SELECT strategy_id, symbol, side, current_qty, avg_entry_price_paisa
                   FROM positions WHERE current_qty != 0"""
            )

            # Fetch broker positions via backend internal API
            async with httpx.AsyncClient() as client:
                try:
                    resp = await client.get(
                        f"{_BACKEND_BASE_URL}/internal/positions",
                        timeout=15.0,
                    )
                    broker_positions = resp.json() if resp.status_code == 200 else []
                except httpx.HTTPError:
                    logger.warning("Cannot reach backend for position sync")
                    broker_positions = []

            # Compare
            oms_by_symbol: dict[str, int] = {}
            for row in oms_positions:
                sym = row["symbol"]
                oms_by_symbol[sym] = oms_by_symbol.get(sym, 0) + row["current_qty"]

            broker_by_symbol: dict[str, int] = {}
            for bp in broker_positions:
                sym = bp.get("symbol", "")
                broker_by_symbol[sym] = broker_by_symbol.get(sym, 0) + int(bp.get("quantity", 0))

            all_symbols = set(oms_by_symbol.keys()) | set(broker_by_symbol.keys())
            for sym in all_symbols:
                oms_qty = oms_by_symbol.get(sym, 0)
                broker_qty = broker_by_symbol.get(sym, 0)
                if oms_qty != broker_qty:
                    discrepancies += 1
                    await conn.execute(
                        """INSERT INTO audit_log (action, resource_type, resource_id, details)
                           VALUES ('position_discrepancy', 'position', $1, $2)""",
                        sym,
                        f'{{"oms_qty": {oms_qty}, "broker_qty": {broker_qty}}}',
                    )
                    logger.warning(
                        "Position discrepancy %s: OMS=%d broker=%d", sym, oms_qty, broker_qty,
                    )

            if discrepancies > 3:
                # Trigger alert for high discrepancy count
                from .notification_tasks import alert_risk_breach
                alert_risk_breach.delay("system", "position_sync", f"{discrepancies} position discrepancies detected")

    except Exception:
        logger.exception("Position sync error")
    finally:
        await pool.close()

    return {"status": "completed", "discrepancies": discrepancies}


@app.task(
    name="worker.reconcile_orders",
    autoretry_for=(ConnectionError, TimeoutError, OSError),
    max_retries=3,
    retry_backoff=True,
    retry_backoff_max=300,
)
def reconcile_orders() -> dict:
    """Reconcile orders between OMS and broker records."""
    import asyncio

    logger.info("Running order reconciliation...")
    return asyncio.get_event_loop().run_until_complete(_async_reconcile())


@app.task(
    name="worker.sync_positions",
    autoretry_for=(ConnectionError, TimeoutError, OSError),
    max_retries=3,
    retry_backoff=True,
    retry_backoff_max=300,
)
def sync_positions() -> dict:
    """Sync positions with broker, log discrepancies to audit_log."""
    import asyncio

    logger.info("Running position sync...")
    return asyncio.get_event_loop().run_until_complete(_async_sync_positions())


@app.task(
    name="worker.eod_settlement",
    autoretry_for=(ConnectionError, TimeoutError, OSError),
    max_retries=2,
    retry_backoff=True,
    retry_backoff_max=120,
)
def eod_settlement() -> dict:
    """End-of-day settlement processing."""
    import asyncio

    logger.info("Running EOD settlement...")
    return asyncio.get_event_loop().run_until_complete(_async_eod_settlement())
