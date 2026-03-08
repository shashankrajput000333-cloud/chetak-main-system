from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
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
    # Redis subscriber events
    "signal": GREEN,
    "fill": CYAN,
    "ack_accepted": GREEN,
    "ack_rejected": RED,
    "eod_cancel": YELLOW,
    "eod_cancel_ack": YELLOW,
    "kill_switch": RED + BOLD,
    "strategy_halt": RED,
    "strategy_resume": GREEN,
    "config_update": GREY,
    "token_refresh": GREY,
    "instruments_updated": GREY,
    # Redis watcher events
    "regime_change": MAGENTA,
    "ml_decision": BLUE,
    "ml_model_swap": BLUE + BOLD,
    "ml_penalty_crossing": RED,
    "ml_penalty_recovery": GREEN,
    "ml_pipeline": BLUE,
    "ml_drift": YELLOW,
    "regime_affinity": YELLOW,
    "sector_phase": YELLOW,
    "position_snapshot": WHITE,
    # API reporter events
    "portfolio": WHITE + BOLD,
    "health": CYAN,
    "strategy_board": WHITE,
    "risk_summary": YELLOW,
    "sim_status": GREY,
    "broker_health": CYAN,
    "data_pipeline": GREY,
    # Metrics scraper events
    "signal_rejected": RED,
    "signal_pipeline": GREY,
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


def _safe_float(val: Any, default: float = 0.0) -> float:
    """Convert string/int/float to float safely (handles Redis string prices)."""
    if val is None:
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def format_event(event: Event) -> str:  # noqa: C901 — dispatch by type
    """Produce a human-readable string for a monitor event."""
    ts = _ts(event)
    d = _d(event)
    t = event["type"]

    match t:
        # -- Redis subscriber events ---
        case "signal":
            sl_val = _safe_float(d.get("stop_loss"))
            tgt_val = _safe_float(d.get("target"))
            sl = f" | SL={sl_val:.2f}" if d.get("stop_loss") else ""
            tgt = f" TGT={tgt_val:.2f}" if d.get("target") else ""
            return (
                f"[{ts}] SIGNAL {d.get('side','?')} {d.get('symbol','?')} "
                f"qty={d.get('quantity',0)} @ {_safe_float(d.get('price')):.2f} | "
                f"strategy={d.get('strategy_id','?')}{sl}{tgt}"
            )
        case "fill":
            return (
                f"[{ts}] FILL {d.get('side','?')} {d.get('symbol','?')} "
                f"qty={d.get('fill_qty', d.get('quantity', 0))} "
                f"@ {_safe_float(d.get('fill_price', d.get('price'))):.2f} | "
                f"order={d.get('order_id','?')} | "
                f"slippage={_safe_float(d.get('slippage_bps')):.1f}bps | "
                f"strategy={d.get('strategy_id','?')}"
            )
        case "ack_accepted":
            return f"[{ts}] ORDER ACCEPTED {d.get('order_id','?')} | {d.get('symbol','?')}"
        case "ack_rejected":
            return (
                f"[{ts}] ORDER REJECTED {d.get('order_id','?')} | "
                f"reason={d.get('reason', d.get('message', '?'))}"
            )
        case "eod_cancel":
            return f"[{ts}] EOD CANCEL requested"
        case "eod_cancel_ack":
            return f"[{ts}] EOD CANCEL ACK cancelled={d.get('cancelled',0)} failed={d.get('failed',0)}"
        case "kill_switch":
            return (
                f"[{ts}] KILL SWITCH TRIGGERED | "
                f"source={d.get('source','?')} | reason={d.get('reason','?')}"
            )
        case "strategy_halt":
            return f"[{ts}] STRATEGY HALTED {d.get('strategy_id','?')} | reason={d.get('reason','?')}"
        case "strategy_resume":
            return f"[{ts}] STRATEGY RESUMED {d.get('strategy_id','?')}"
        case "config_update":
            return f"[{ts}] config update {d.get('key','?')}={d.get('value','?')}"
        case "token_refresh":
            return f"[{ts}] token refresh {d.get('broker','?')}"
        case "instruments_updated":
            return f"[{ts}] instruments updated count={d.get('count',0)}"
        # -- Redis watcher events ---
        case "regime_change":
            h = _safe_float(d.get("hurst", 0.5))
            return (
                f"[{ts}] REGIME {d.get('old','?')} -> {d.get('new','?')} | "
                f"hurst={h:.2f} ({hurst_label(h)})"
            )
        case "ml_decision":
            lines = [f"[{ts}] ML DECISION {d.get('action','?')} {d.get('symbol','?')}"]
            for k in ("drift_penalty", "anomaly_penalty", "regime_penalty", "correlation_penalty"):
                if k in d:
                    v = _safe_float(d[k])
                    lines.append(f"  {k:>20}: {penalty_bar(v)} {v:.2f}")
            conf = _safe_float(d.get("final_confidence"))
            if conf > 0:
                color = GREEN if conf > 0.75 else (YELLOW if conf >= 0.5 else RED)
                lines.append(f"  {color}confidence={conf:.2f}{RESET} qty={d.get('quantity', '?')}")
            return "\n".join(lines)
        case "ml_model_swap":
            return f"[{ts}] ML MODEL SWAP {d.get('old','?')} -> {d.get('new','?')}"
        case "ml_penalty_crossing":
            return f"[{ts}] ML PENALTY BELOW 0.5 — {_safe_float(d.get('old')):.2f} -> {_safe_float(d.get('new')):.2f}"
        case "ml_penalty_recovery":
            return f"[{ts}] ML PENALTY RECOVERED — {_safe_float(d.get('old')):.2f} -> {_safe_float(d.get('new')):.2f}"
        case "ml_pipeline":
            return f"[{ts}] ML PIPELINE status changed"
        case "ml_drift":
            sevs = d.get("feature_severities", {})
            top = sorted(sevs.items(), key=lambda x: x[1], reverse=True)[:3] if sevs else []
            parts = " ".join(f"{k}={v:.3f}" for k, v in top)
            return f"[{ts}] ML DRIFT {parts}" if parts else f"[{ts}] ML DRIFT updated"
        case "regime_affinity":
            return (
                f"[{ts}] REGIME PENALTY {d.get('strategy_id','?')} "
                f"penalty={_safe_float(d.get('regime_penalty')):.2f}"
            )
        case "sector_phase":
            return f"[{ts}] SECTOR PHASE {d.get('sector','?')} {d.get('old','?')} -> {d.get('new','?')}"
        case "position_snapshot":
            return f"[{ts}] POSITIONS snapshot updated"
        # -- API reporter events ---
        case "portfolio":
            lines = [f"[{ts}] PORTFOLIO | total_pnl={_safe_float(d.get('total_pnl')):+,.2f}"]
            for pos in d.get("positions", []):
                lines.append(
                    f"  {pos.get('symbol','?'):>20} qty={pos.get('quantity',0):>4} "
                    f"pnl={_safe_float(pos.get('pnl')):+,.2f}"
                )
            return "\n".join(lines)
        case "health":
            return f"[{ts}] SYSTEM HEALTH scout={bool(d.get('scout'))} brain={bool(d.get('brain'))}"
        case "strategy_board":
            lines = [f"[{ts}] STRATEGY BOARD"]
            for i, s in enumerate(d.get("strategies", []), 1):
                lines.append(
                    f"  #{i} {s.get('id','?'):>25} pnl={_safe_float(s.get('pnl')):+,.2f} "
                    f"trades={s.get('trades',0)}"
                )
            return "\n".join(lines)
        case "risk_summary":
            var_data = d.get("var", {})
            margin_data = d.get("margin", {})
            return (
                f"[{ts}] RISK VaR95={_safe_float(var_data.get('var_95')):+,.0f} | "
                f"margin={_safe_float(margin_data.get('used_pct')):.0f}%"
            )
        case "sim_status":
            sessions = d.get("sessions", [])
            backtests = d.get("backtests", [])
            return f"[{ts}] SIM {len(sessions)} paper sessions | {len(backtests)} backtests"
        case "broker_health":
            brokers = d.get("brokers", [])
            parts = [f"{b.get('name','?')}={b.get('status','?')}" for b in brokers[:3]]
            return f"[{ts}] BROKERS {' | '.join(parts)}" if parts else f"[{ts}] BROKERS none"
        case "data_pipeline":
            return f"[{ts}] DATA ticks={d.get('total_ticks', '?')}"
        # -- Metrics scraper events ---
        case "signal_rejected":
            return f"[{ts}] SIGNAL REJECTED delta={d.get('delta',0)} total={_safe_float(d.get('total')):.0f}"
        case "signal_pipeline":
            return (
                f"[{ts}] SIGNAL PIPELINE generated={_safe_float(d.get('generated_total')):.0f} "
                f"rejected={_safe_float(d.get('rejected_total')):.0f}"
            )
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
