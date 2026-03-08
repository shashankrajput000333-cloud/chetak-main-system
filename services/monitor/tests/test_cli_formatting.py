from __future__ import annotations

import time

import pytest

from src.protocols import Event
from src.sinks.cli_sink import (
    CliSink,
    format_event,
    hurst_label,
    penalty_bar,
)


# -- penalty_bar -----------------------------------------------------------

def test_penalty_bar_full() -> None:
    assert penalty_bar(1.0) == "\u2588" * 10


def test_penalty_bar_empty() -> None:
    assert penalty_bar(0.0) == "\u2591" * 10


def test_penalty_bar_partial() -> None:
    result = penalty_bar(0.72)
    assert result == "\u2588" * 7 + "\u2591" * 3


def test_penalty_bar_clamps_above_1() -> None:
    assert penalty_bar(1.5) == "\u2588" * 10


def test_penalty_bar_clamps_below_0() -> None:
    assert penalty_bar(-0.3) == "\u2591" * 10


# -- hurst_label -----------------------------------------------------------

def test_hurst_label_mean_reverting() -> None:
    assert hurst_label(0.40) == "mean-reverting"


def test_hurst_label_random_walk() -> None:
    assert hurst_label(0.50) == "random walk"


def test_hurst_label_trending() -> None:
    assert hurst_label(0.62) == "trending"


# -- format_event ----------------------------------------------------------

def _ev(etype: str, data: dict) -> Event:
    return {"type": etype, "tier": "RICH", "timestamp": time.time(), "data": data}


def test_format_signal_event() -> None:
    text = format_event(_ev("signal", {
        "side": "BUY", "symbol": "NSE:RELIANCE", "quantity": 10,
        "price": 2847.50, "strategy_id": "ema-crossover-1",
        "stop_loss": 2830.0, "target": 2880.0,
    }))
    assert "SIGNAL" in text
    assert "BUY" in text
    assert "NSE:RELIANCE" in text
    assert "2847.50" in text


def test_format_fill_event() -> None:
    text = format_event(_ev("fill", {
        "side": "BUY", "symbol": "NSE:RELIANCE", "quantity": 10,
        "price": 2848.0, "order_id": "ORD-12345",
        "strategy_id": "ema-crossover-1", "broker_fill_id": "FY-123",
    }))
    assert "FILL" in text
    assert "ORD-12345" in text


def test_format_kill_switch_event() -> None:
    text = format_event(_ev("kill_switch", {
        "source": "oms", "reason": "daily_loss_exceeded",
    }))
    assert "KILL SWITCH" in text
    assert "TRIGGERED" in text


def test_format_ml_decision_has_penalty_bars() -> None:
    text = format_event(_ev("ml_decision", {
        "action": "REDUCE", "symbol": "NSE:TCS",
        "drift": 0.6, "anomaly": 0.3, "penalty": 0.8,
    }))
    assert "ML DECISION" in text
    assert "\u2588" in text
    assert "\u2591" in text


def test_format_regime_change_has_hurst() -> None:
    text = format_event(_ev("regime_change", {
        "old": "BULL", "new": "BEAR", "hurst": 0.38,
    }))
    assert "mean-reverting" in text


def test_format_portfolio_event() -> None:
    text = format_event(_ev("portfolio", {
        "total_pnl": 12345.67,
        "positions": [
            {"symbol": "NSE:RELIANCE", "quantity": 10, "pnl": 500.0},
        ],
    }))
    assert "PORTFOLIO" in text
    assert "12,345.67" in text


def test_format_minimal_event_is_short() -> None:
    text = format_event(_ev("config_update", {"key": "x", "value": "y"}))
    assert text.count("\n") <= 1


@pytest.mark.asyncio
async def test_cli_sink_emit_writes_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    sink = CliSink()
    ev = _ev("signal", {
        "side": "BUY", "symbol": "NSE:TCS", "quantity": 5,
        "price": 3500.0, "strategy_id": "test",
    })
    await sink.emit(ev)
    captured = capsys.readouterr()
    assert "SIGNAL" in captured.out
    assert "NSE:TCS" in captured.out
