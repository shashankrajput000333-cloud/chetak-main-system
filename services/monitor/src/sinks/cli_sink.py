from __future__ import annotations

import sys
from datetime import datetime, timezone, timedelta
from typing import Any

from src.protocols import Event

# -- ANSI colours -------------------------------------------------------
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
MAGENTA = "\033[95m"
CYAN = "\033[96m"
WHITE = "\033[97m"
GREY = "\033[90m"

COLOR_MAP: dict[str, str] = {
    "signal": GREEN,
    "fill": CYAN,
    "rejection": RED,
    "kill_switch": RED + BOLD,
    "strategy_halt": RED,
    "strategy_resume": GREEN,
    "regime_change": MAGENTA,
    "ml_decision": BLUE,
    "ml_retrain": BLUE,
    "anomaly": YELLOW,
    "drift": YELLOW,
    "pnl_update": GREEN,
    "portfolio": WHITE + BOLD,
    "strategy_board": WHITE,
    "risk_summary": YELLOW,
    "otr_alert": RED,
    "margin_alert": RED,
    "daily_loss_alert": RED,
    "correlation_alert": YELLOW,
    "heartbeat": GREY,
    "heartbeat_lost": RED,
    "connection_status": CYAN,
    "token_refresh": GREY,
    "instruments_updated": GREY,
    "config_update": GREY,
    "system_health": CYAN,
    "error": RED + BOLD,
}

_IST = timezone(timedelta(hours=5, minutes=30))
_BAR_LEN = 10
_FILLED = "\u2588"  # █
_EMPTY = "\u2591"  # ░


def penalty_bar(value: float) -> str:
    """Render a 10-char bar: filled portion + empty portion, clamped 0-1."""
    clamped = max(0.0, min(1.0, value))
    filled = round(clamped * _BAR_LEN)
    return _FILLED * filled + _EMPTY * (_BAR_LEN - filled)


def hurst_label(hurst: float) -> str:
    """Human-readable interpretation of Hurst exponent."""
    if hurst < 0.45:
        return "mean-reverting"
    if hurst > 0.55:
        return "trending"
    return "random walk"


def _ts(event: Event) -> str:
    """Format event timestamp as IST HH:MM:SS."""
    dt = datetime.fromtimestamp(event["timestamp"], tz=_IST)
    return dt.strftime("%H:%M:%S")


def _d(event: Event) -> dict[str, Any]:
    return event["data"]


def format_event(event: Event) -> str:  # noqa: C901 — dispatch by type
    """Produce a human-readable string for a monitor event."""
    ts = _ts(event)
    d = _d(event)
    t = event["type"]

    match t:
        case "signal":
            sl = f" | SL={d['stop_loss']:.2f}" if d.get("stop_loss") else ""
            tgt = f" TGT={d['target']:.2f}" if d.get("target") else ""
            return (
                f"[{ts}] SIGNAL {d.get('side','?')} {d.get('symbol','?')} "
                f"qty={d.get('quantity',0)} @ {d.get('price',0):.2f} | "
                f"strategy={d.get('strategy_id','?')}{sl}{tgt}"
            )
        case "fill":
            return (
                f"[{ts}] FILL {d.get('side','?')} {d.get('symbol','?')} "
                f"qty={d.get('quantity',0)} @ {d.get('price',0):.2f} | "
                f"order={d.get('order_id','?')} | "
                f"strategy={d.get('strategy_id','?')} | "
                f"broker_fill={d.get('broker_fill_id','?')}"
            )
        case "rejection":
            return (
                f"[{ts}] REJECTED {d.get('symbol','?')} | "
                f"reason={d.get('reason','?')} | guard={d.get('guard','?')}"
            )
        case "kill_switch":
            return (
                f"[{ts}] KILL SWITCH TRIGGERED | "
                f"source={d.get('source','?')} | reason={d.get('reason','?')}"
            )
        case "strategy_halt":
            return f"[{ts}] STRATEGY HALTED {d.get('strategy_id','?')} | reason={d.get('reason','?')}"
        case "strategy_resume":
            return f"[{ts}] STRATEGY RESUMED {d.get('strategy_id','?')}"
        case "regime_change":
            h = d.get("hurst", 0.5)
            return (
                f"[{ts}] REGIME {d.get('old','?')} -> {d.get('new','?')} | "
                f"hurst={h:.2f} ({hurst_label(h)})"
            )
        case "ml_decision":
            lines = [f"[{ts}] ML DECISION {d.get('action','?')} {d.get('symbol','?')}"]
            for k in ("drift", "anomaly", "penalty"):
                if k in d:
                    lines.append(f"  {k:>8}: {penalty_bar(d[k])} {d[k]:.2f}")
            return "\n".join(lines)
        case "ml_retrain":
            return f"[{ts}] ML RETRAIN model={d.get('model','?')} | accuracy={d.get('accuracy',0):.3f}"
        case "anomaly":
            return f"[{ts}] ANOMALY {d.get('symbol','?')} score={d.get('score',0):.2f}"
        case "drift":
            return f"[{ts}] DRIFT {d.get('feature','?')} psi={d.get('psi',0):.3f}"
        case "pnl_update":
            return f"[{ts}] PnL {d.get('strategy_id','all')}: {d.get('pnl',0):+,.2f}"
        case "portfolio":
            lines = [f"[{ts}] PORTFOLIO | total_pnl={d.get('total_pnl',0):+,.2f}"]
            for pos in d.get("positions", []):
                lines.append(
                    f"  {pos.get('symbol','?'):>20} qty={pos.get('quantity',0):>4} "
                    f"pnl={pos.get('pnl',0):+,.2f}"
                )
            return "\n".join(lines)
        case "strategy_board":
            lines = [f"[{ts}] STRATEGY BOARD"]
            for i, s in enumerate(d.get("strategies", []), 1):
                lines.append(
                    f"  #{i} {s.get('id','?'):>25} pnl={s.get('pnl',0):+,.2f} "
                    f"trades={s.get('trades',0)}"
                )
            return "\n".join(lines)
        case "risk_summary":
            return (
                f"[{ts}] RISK otr={d.get('otr',0):.1f} margin_used={d.get('margin_pct',0):.0f}% "
                f"daily_loss={d.get('daily_loss',0):+,.2f}"
            )
        case "otr_alert":
            return f"[{ts}] OTR ALERT ratio={d.get('ratio',0):.1f} limit={d.get('limit',50)}"
        case "margin_alert":
            return f"[{ts}] MARGIN ALERT used={d.get('used_pct',0):.0f}%"
        case "daily_loss_alert":
            return f"[{ts}] DAILY LOSS ALERT loss={d.get('loss',0):+,.2f}"
        case "correlation_alert":
            return f"[{ts}] CORRELATION ALERT pairs={d.get('pairs','?')}"
        case "heartbeat":
            return f"[{ts}] HEARTBEAT {d.get('service','?')} ok"
        case "heartbeat_lost":
            return f"[{ts}] HEARTBEAT LOST {d.get('service','?')} last_seen={d.get('last_seen','?')}"
        case "connection_status":
            return f"[{ts}] CONNECTION {d.get('broker','?')} {d.get('status','?')}"
        case "token_refresh":
            return f"[{ts}] token refresh {d.get('broker','?')}"
        case "instruments_updated":
            return f"[{ts}] instruments updated count={d.get('count',0)}"
        case "config_update":
            return f"[{ts}] config update {d.get('key','?')}={d.get('value','?')}"
        case "system_health":
            return f"[{ts}] SYSTEM cpu={d.get('cpu',0):.0f}% mem={d.get('mem',0):.0f}%"
        case "error":
            return f"[{ts}] ERROR {d.get('service','?')}: {d.get('message','?')}"
        case _:
            return f"[{ts}] {t.upper()} {d}"


def colorize(event: Event, text: str) -> str:
    """Wrap text in ANSI color codes based on event type."""
    color = COLOR_MAP.get(event["type"], WHITE)
    return f"{color}{text}{RESET}"


class CliSink:
    """Writes coloured, formatted events to stdout."""

    async def emit(self, event: Event) -> None:
        text = format_event(event)
        sys.stdout.write(colorize(event, text) + "\n")
        sys.stdout.flush()

    async def close(self) -> None:
        pass
