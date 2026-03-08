from __future__ import annotations

import time

import pytest

from src.protocols import Event
from src.sinks.telegram_sink import (
    DigestAccumulator,
    RateLimiter,
    compose_digest,
    format_telegram,
)


def _ev(etype: str, data: dict) -> Event:
    return {"type": etype, "tier": "RICH", "timestamp": time.time(), "data": data}


# -- RateLimiter -----------------------------------------------------------

def test_rate_limiter_allows_within_limit() -> None:
    rl = RateLimiter(max_per_minute=5)
    for _ in range(5):
        assert rl.can_send()
        rl.record_send()


def test_rate_limiter_blocks_over_limit() -> None:
    rl = RateLimiter(max_per_minute=3)
    for _ in range(3):
        rl.record_send()
    assert not rl.can_send()


# -- format_telegram -------------------------------------------------------

def test_format_telegram_signal() -> None:
    text = format_telegram(_ev("signal", {
        "side": "BUY", "symbol": "NSE:RELIANCE", "quantity": 10,
        "price": 2847.5, "strategy_id": "ema-crossover-1",
    }))
    assert "NEW SIGNAL" in text
    assert "ema-crossover-1" in text


def test_format_telegram_kill_switch() -> None:
    text = format_telegram(_ev("kill_switch", {
        "source": "oms", "reason": "daily_loss",
    }))
    assert "KILL SWITCH" in text


def test_format_telegram_truncates_long_messages() -> None:
    long_data = {"msg": "x" * 5000}
    text = format_telegram(_ev("unknown_type", long_data))
    assert len(text) <= 4000


# -- DigestAccumulator -----------------------------------------------------

def test_digest_accumulator_stores_latest() -> None:
    acc = DigestAccumulator()
    acc.ingest(_ev("portfolio", {"total_pnl": 100}))
    assert acc.portfolio is not None
    assert acc.portfolio["total_pnl"] == 100
    acc.ingest(_ev("portfolio", {"total_pnl": 200}))
    assert acc.portfolio["total_pnl"] == 200


def test_digest_accumulator_recent_events() -> None:
    acc = DigestAccumulator(max_recent=3)
    for i in range(5):
        acc.ingest(_ev("signal", {"i": i}))
    assert len(acc.recent) == 3
    assert acc.recent[0]["data"]["i"] == 2


# -- compose_digest --------------------------------------------------------

def test_compose_digest_includes_sections() -> None:
    acc = DigestAccumulator()
    acc.ingest(_ev("portfolio", {
        "total_pnl": 5000, "positions": [{"symbol": "NSE:TCS", "quantity": 5, "pnl": 100}],
    }))
    acc.ingest(_ev("strategy_board", {
        "strategies": [{"id": "ema1", "pnl": 300, "trades": 10}],
    }))
    acc.ingest(_ev("risk_summary", {"otr": 5.2, "margin_pct": 40}))
    acc.ingest(_ev("system_health", {"cpu": 32, "mem": 55}))

    digest = compose_digest(acc)
    assert "CHETAK DASHBOARD" in digest
    assert "PORTFOLIO" in digest
    assert "STRATEGIES" in digest
    assert "RISK" in digest
    assert "SYSTEM" in digest
