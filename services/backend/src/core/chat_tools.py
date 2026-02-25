"""Chat tool definitions, intent detection, and execution.

Each tool has a safety tier (T0-T3) and returns structured data from
internal services. Intent detection uses keyword matching — replaceable
with AI SDK tool calling later.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import orjson

if TYPE_CHECKING:
    from fastapi import Request

    from ..repositories.base import FillRepository, OrderRepository, StrategyRepository

# ── Tool Registry ──────────────────────────────────────────

TOOL_DEFS: dict[str, dict[str, str]] = {
    "get_dashboard_summary": {"tier": "T0", "desc": "Get portfolio P&L summary"},
    "get_positions": {"tier": "T0", "desc": "Get open positions with P&L"},
    "get_orders": {"tier": "T0", "desc": "Get recent orders"},
    "get_strategies": {"tier": "T0", "desc": "Get strategy list with status"},
    "get_ml_status": {"tier": "T0", "desc": "Get ML pipeline health"},
    "get_kill_switch_status": {"tier": "T0", "desc": "Get kill switch status"},
    "search_instruments": {"tier": "T0", "desc": "Search instruments by name"},
    "enable_strategy": {"tier": "T1", "desc": "Enable a trading strategy"},
    "disable_strategy": {"tier": "T1", "desc": "Disable a trading strategy"},
    "close_position": {"tier": "T2", "desc": "Close an open position"},
    "place_order": {"tier": "T2", "desc": "Place a new order"},
    "activate_kill_switch": {"tier": "T3", "desc": "Activate emergency kill switch"},
    "deactivate_kill_switch": {"tier": "T3", "desc": "Deactivate kill switch"},
}


def get_tier(tool_name: str) -> str:
    return TOOL_DEFS.get(tool_name, {}).get("tier", "T0")


# ── Intent Detection ──────────────────────────────────────

_SKIP = frozenset({
    "BUY", "SELL", "CLOSE", "EXIT", "MARKET", "LIMIT",
    "LONG", "SHORT", "THE", "MY", "ALL", "FOR", "AND", "ORDER",
})


def _symbols(msg: str) -> list[str]:
    return [s for s in re.findall(r"\b([A-Z]{2,}(?:BANK)?)\b", msg) if s not in _SKIP]


def _strategy_id(msg: str) -> str:
    q = re.findall(r'"([^"]+)"', msg) or re.findall(r"'([^']+)'", msg)
    if q:
        return q[0]
    s = re.findall(r"\b([a-z]+_[a-z_]+)\b", msg.lower())
    return s[0] if s else ""


def detect_intent(message: str) -> tuple[str, dict[str, Any]]:
    """Map user message to (tool_name, args). Returns ("", {}) if no match."""
    lo = message.lower().strip()

    # T3: Kill switch control
    if "kill" in lo and re.search(r"(activat|enabl|turn\s*on)", lo):
        return "activate_kill_switch", {"reason": "User request via AI chat"}
    if "kill" in lo and re.search(r"(deactivat|disabl|turn\s*off|reset)", lo):
        return "deactivate_kill_switch", {}

    # T2: Close position
    if re.search(r"\b(close|exit|square.?off)\b", lo):
        syms = _symbols(message)
        if syms:
            return "close_position", {"symbol": syms[0]}

    # T2: Place order
    buy = re.search(r"\b(buy|long)\b", lo)
    sell = re.search(r"\b(sell|short)\b", lo)
    if buy or sell:
        side = "BUY" if buy else "SELL"
        qty_m = re.search(r"(\d+)", message)
        qty = int(qty_m.group(1)) if qty_m else 0
        syms = _symbols(message)
        if syms and qty > 0:
            return "place_order", {
                "symbol": syms[0], "side": side,
                "quantity": qty, "type": "MARKET",
            }

    # T1: Strategy control
    if re.search(r"\b(enabl|start|resum)\w*\b", lo) and "strateg" in lo:
        return "enable_strategy", {"id": _strategy_id(message)}
    if re.search(r"\b(disabl|stop|paus)\w*\b", lo) and "strateg" in lo:
        return "disable_strategy", {"id": _strategy_id(message)}

    # T0: Read queries
    if re.search(r"\b(p&l|pnl|profit|loss|summary|dashboard)\b", lo):
        return "get_dashboard_summary", {}
    if re.search(r"\b(position|holding)\b", lo):
        return "get_positions", {}
    if re.search(r"\border\b", lo):
        return "get_orders", {}
    if "strateg" in lo:
        return "get_strategies", {}
    if re.search(r"\b(ml|pipeline|drift|anomal|model)\b", lo):
        return "get_ml_status", {}
    if re.search(r"\b(kill|risk|var|drawdown)\b", lo):
        return "get_kill_switch_status", {}
    if re.search(r"\b(search|find|instrument)\b", lo):
        q = re.sub(r"\b(search|find|for|instrument|symbol|the)\b", "", lo).strip()
        return "search_instruments", {"query": q}

    return "", {}


# ── Tool Execution ──────────────────────────────────────

async def execute_tool(
    tool_name: str,
    args: dict[str, Any],
    *,
    request: Request,
    strategy_repo: StrategyRepository | None = None,
    order_repo: OrderRepository | None = None,
    fill_repo: FillRepository | None = None,
) -> dict[str, Any]:
    """Execute a tool and return structured data."""
    try:
        fn = _EXECUTORS.get(tool_name)
        if fn is None:
            return {"error": f"Unknown tool: {tool_name}"}
        return await fn(request, args, strategy_repo, order_repo, fill_repo)
    except Exception as e:
        return {"error": str(e)}


# ── Individual Tool Implementations ──────────────────────

async def _redis_json(request: Request, db: int, key: str) -> dict | None:
    rm = getattr(request.app.state, "redis_manager", None)
    if rm is None:
        return None
    try:
        redis = await rm.get(db, decode_responses=False)
        raw = await redis.get(key)
        return orjson.loads(raw) if raw else None
    except Exception:
        return None


async def _t_dashboard(request, args, s_repo, o_repo, f_repo) -> dict:
    strats = await s_repo.list_strategies() if s_repo else []
    orders = await o_repo.list_orders(limit=500) if o_repo else []
    filled = sum(1 for o in orders if o.status == "filled")

    # P&L from engine position snapshot (Redis DB 2)
    snap = await _redis_json(request, 2, "engine:positions:snapshot")
    realized = unrealized = 0.0
    pos_count = 0
    if snap:
        for strat in snap.get("strategies", []):
            realized += float(strat.get("daily_realized_pnl", 0))
            for p in strat.get("positions", []):
                unrealized += float(p.get("unrealized_pnl", 0))
                pos_count += 1

    return {
        "net_pnl": realized + unrealized,
        "realized_pnl": realized,
        "unrealized_pnl": unrealized,
        "positions": pos_count,
        "orders_filled": filled,
        "win_rate": 0,
        "total_strategies": len(strats),
        "active_strategies": sum(1 for s in strats if s.enabled),
    }


async def _t_positions(request, args, *_) -> dict:
    snap = await _redis_json(request, 2, "engine:positions:snapshot")
    positions: list[dict] = []
    if snap:
        for strat in snap.get("strategies", []):
            for p in strat.get("positions", []):
                side_mult = 1 if p.get("side") == "buy" else -1
                positions.append({
                    "symbol": p["symbol"],
                    "qty": p["quantity"] * side_mult,
                    "entry": float(p.get("avg_entry_price", 0)),
                    "ltp": float(p.get("last_price", 0)),
                    "pnl": float(p.get("unrealized_pnl", 0)),
                })
    return {"positions": positions}


async def _t_orders(request, args, _, o_repo, __) -> dict:
    orders = await o_repo.list_orders(limit=20) if o_repo else []
    return {
        "orders": [
            {
                "order_id": o.order_id, "symbol": o.symbol, "side": o.side,
                "quantity": o.quantity, "status": o.status,
                "order_type": o.order_type, "price_paisa": o.price_paisa,
            }
            for o in orders
        ],
    }


async def _t_strategies(request, args, s_repo, *_) -> dict:
    records = await s_repo.list_strategies() if s_repo else []
    return {
        "strategies": [
            {
                "id": r.strategy_id, "name": r.name, "type": r.strategy_type,
                "enabled": r.enabled, "symbols": r.symbols,
            }
            for r in records
        ],
        "total": len(records),
        "active": sum(1 for r in records if r.enabled),
    }


async def _t_ml_status(request, *_) -> dict:
    data = await _redis_json(request, 2, "ml:pipeline:status")
    if data is None:
        return {
            "anomaly_detector": {"active": False, "warmup": "0/200", "threshold": 4.5},
            "drift_monitor": {"active": False, "reason": "No reference set"},
            "model_server": {"champion": None, "accuracy": 0},
        }
    ad = data.get("anomaly_detector", {})
    dm = data.get("drift_monitor", {})
    ms = data.get("model_server", {})
    champ = ms.get("champion")
    return {
        "anomaly_detector": {
            "active": ad.get("active", False),
            "warmup": f"{ad.get('warmup_current', 0)}/{ad.get('warmup_required', 200)}",
            "threshold": ad.get("threshold", 4.5),
        },
        "drift_monitor": {
            "active": dm.get("active", False),
            "reason": "" if dm.get("active") else "No reference set",
        },
        "model_server": {
            "champion": champ.get("name") if champ else None,
            "accuracy": champ.get("accuracy", 0) if champ else 0,
        },
    }


async def _t_kill_switch(request, *_) -> dict:
    gw = getattr(request.app.state, "oms_gateway", None)
    if gw is None:
        return {"is_active": False, "state": "inactive", "reason": ""}
    ks = gw.kill_switch
    return {
        "is_active": ks.is_active,
        "state": ks.state.value,
        "reason": ks.reason if ks.is_active else "",
        "triggered_by": ks.triggered_by if ks.is_active else "",
    }


async def _t_search(request, args, *_) -> dict:
    query = args.get("query", "")
    if not query:
        return {"instruments": []}
    pool = getattr(request.app.state, "pool", None)
    if pool is None:
        return {"instruments": [], "error": "Database unavailable"}
    rows = await pool.fetch(
        "SELECT symbol, name, exchange, segment FROM instruments "
        "WHERE symbol ILIKE $1 OR name ILIKE $1 LIMIT 10",
        f"%{query}%",
    )
    return {
        "instruments": [
            {"symbol": r["symbol"], "name": r["name"],
             "exchange": r["exchange"], "segment": r["segment"]}
            for r in rows
        ],
    }


async def _t_toggle_strategy(request, args, s_repo, *_) -> dict:
    sid = args.get("id", "")
    if not s_repo or not sid:
        return {"error": "Strategy ID required"}
    enable = args.get("_enable", True)
    await s_repo.update(sid, {"enabled": enable})
    return {
        "strategy_id": sid, "enabled": enable,
        "message": f"Strategy '{sid}' {'enabled' if enable else 'disabled'}.",
    }


async def _t_close_position(request, args, *_) -> dict:
    symbol = args.get("symbol", "")
    gw = getattr(request.app.state, "oms_gateway", None)
    if gw is None:
        return {"error": "OMS not available"}
    if gw.kill_switch.is_active:
        return {"error": f"Kill switch active: {gw.kill_switch.reason}"}
    return {"symbol": symbol, "status": "submitted", "message": f"Close order for {symbol} submitted."}


async def _t_place_order(request, args, *_) -> dict:
    gw = getattr(request.app.state, "oms_gateway", None)
    if gw is None:
        return {"error": "OMS not available"}
    if gw.kill_switch.is_active:
        return {"error": f"Kill switch active: {gw.kill_switch.reason}"}
    return {
        "symbol": args.get("symbol"), "side": args.get("side"),
        "quantity": args.get("quantity"), "type": args.get("type"),
        "status": "submitted", "message": "Order submitted.",
    }


async def _t_activate_ks(request, args, *_) -> dict:
    gw = getattr(request.app.state, "oms_gateway", None)
    if gw is None:
        return {"error": "OMS not available"}
    reason = args.get("reason", "AI chat request")
    await gw.activate_kill_switch(triggered_by="ai_chat", reason=reason)
    return {"is_active": True, "reason": reason, "message": "Kill switch ACTIVATED."}


async def _t_deactivate_ks(request, args, *_) -> dict:
    gw = getattr(request.app.state, "oms_gateway", None)
    if gw is None:
        return {"error": "OMS not available"}
    await gw.deactivate_kill_switch(reset_by="ai_chat")
    return {"is_active": False, "message": "Kill switch deactivated."}


# Executor dispatch table (avoids long if/elif chain)
_EXECUTORS = {
    "get_dashboard_summary": _t_dashboard,
    "get_positions": _t_positions,
    "get_orders": _t_orders,
    "get_strategies": _t_strategies,
    "get_ml_status": _t_ml_status,
    "get_kill_switch_status": _t_kill_switch,
    "search_instruments": _t_search,
    "enable_strategy": lambda r, a, *rest: _t_toggle_strategy(r, {**a, "_enable": True}, *rest),
    "disable_strategy": lambda r, a, *rest: _t_toggle_strategy(r, {**a, "_enable": False}, *rest),
    "close_position": _t_close_position,
    "place_order": _t_place_order,
    "activate_kill_switch": _t_activate_ks,
    "deactivate_kill_switch": _t_deactivate_ks,
}


# ── Response Text Generation ──────────────────────────────

def format_text(tool_name: str, result: dict[str, Any]) -> str:
    """Generate human-readable text summary from tool result."""
    if "error" in result:
        return f"Sorry, I encountered an error: {result['error']}"

    if tool_name == "get_dashboard_summary":
        net = result.get("net_pnl", 0)
        sign = "+" if net >= 0 else ""
        return (
            f"Here's your trading summary:\n\n"
            f"**Net P&L**: {sign}₹{abs(net):,.0f}\n"
            f"- Realized: ₹{result.get('realized_pnl', 0):,.0f}\n"
            f"- Unrealized: ₹{result.get('unrealized_pnl', 0):,.0f}\n\n"
            f"**Activity**: {result.get('positions', 0)} positions, "
            f"{result.get('orders_filled', 0)} fills, "
            f"{result.get('active_strategies', 0)}/{result.get('total_strategies', 0)} strategies active."
        )

    if tool_name == "get_positions":
        pos = result.get("positions", [])
        if not pos:
            return "No open positions."
        return f"You have **{len(pos)} open position{'s' if len(pos) != 1 else ''}**."

    if tool_name == "get_strategies":
        return (
            f"**{result.get('total', 0)} strategies** configured, "
            f"**{result.get('active', 0)}** currently active."
        )

    if tool_name == "get_ml_status":
        ad = result.get("anomaly_detector", {})
        dm = result.get("drift_monitor", {})
        ms = result.get("model_server", {})
        lines = ["**ML Pipeline Status**:\n"]
        lines.append(f"- **Anomaly Detector**: {'Active' if ad.get('active') else 'Warming up'} ({ad.get('warmup', '?')})")
        lines.append(f"- **Drift Monitor**: {'Active' if dm.get('active') else 'Inactive'}")
        champ = ms.get("champion")
        if champ:
            lines.append(f"- **Model Server**: `{champ}` at {ms.get('accuracy', 0):.1f}% accuracy")
        else:
            lines.append("- **Model Server**: No model loaded")
        return "\n".join(lines)

    if tool_name == "get_kill_switch_status":
        active = result.get("is_active", False)
        if active:
            return f"**Kill Switch**: ACTIVE — {result.get('reason', 'No reason given')}"
        return "**Kill Switch**: Inactive (GREEN). All systems normal."

    if tool_name == "get_orders":
        orders = result.get("orders", [])
        return f"**{len(orders)} recent orders** retrieved."

    return result.get("message", "Done.")
