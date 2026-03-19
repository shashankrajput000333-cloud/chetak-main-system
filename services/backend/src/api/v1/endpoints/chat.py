"""AI Chat endpoints -- conversational trading assistant.

POST /chat/message    — process user message, execute tools, return response
GET  /chat/history/{id} — get conversation history
POST /chat/confirm/{id} — confirm a pending T1-T3 tool action (with PIN)
POST /chat/reject/{id}  — reject a pending tool action
"""
from __future__ import annotations

import logging
import time
import uuid
from collections import OrderedDict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.chat_tools import (
    detect_intent,
    execute_tool,
    format_text,
    get_tier,
)
from ....core.rate_limit import rate_limiter
from ....repositories.base import FillRepository, OrderRepository, StrategyRepository
from ...deps import get_fill_repo, get_order_repo, get_strategy_repo
from ..schemas.chat import ChatHistoryResponse, ToolConfirmResponse, ToolRejectResponse

logger = logging.getLogger(__name__)

router = APIRouter()
chat_limiter = rate_limiter.dependency("chat", max_requests=30, window_seconds=60)

# ── Models ──────────────────────────────────────────────────

_MAX_CONVERSATIONS = 200


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None
    provider: str | None = "claude"


class TextPart(BaseModel):
    type: str = "text"
    text: str


class ToolCallPart(BaseModel):
    type: str = "tool_call"
    tool_name: str
    tool_id: str
    args: dict[str, Any]
    tier: str


class ToolResultPart(BaseModel):
    type: str = "tool_result"
    tool_id: str
    result: dict[str, Any]
    status: str


class ChatMessage(BaseModel):
    id: str
    role: str
    parts: list[dict[str, Any]]
    timestamp: str


class ChatResponse(BaseModel):
    conversation_id: str
    message: ChatMessage


class ConfirmRequest(BaseModel):
    tool_id: str
    pin: str | None = None


class RejectRequest(BaseModel):
    tool_id: str


# ── Conversation Store (in-memory, per-process) ────────────

_conversations: OrderedDict[str, dict[str, Any]] = OrderedDict()


def _get_or_create_conversation(conv_id: str | None) -> tuple[str, dict]:
    if conv_id and conv_id in _conversations:
        _conversations.move_to_end(conv_id)
        return conv_id, _conversations[conv_id]
    cid = conv_id or str(uuid.uuid4())
    conv = {"id": cid, "messages": [], "pending_tools": {}, "created_at": time.time()}
    _conversations[cid] = conv
    # Evict oldest if over limit
    while len(_conversations) > _MAX_CONVERSATIONS:
        _conversations.popitem(last=False)
    return cid, conv


def _make_msg(role: str, parts: list[dict]) -> ChatMessage:
    return ChatMessage(
        id=f"msg_{uuid.uuid4().hex[:12]}",
        role=role,
        parts=parts,
        timestamp=time.strftime("%Y-%m-%dT%H:%M:%S"),
    )


_HELP_TEXT = (
    "I can help you with:\n\n"
    "- **Portfolio**: P&L, positions, orders, strategy performance\n"
    "- **Trading**: Place orders, close positions, manage strategies\n"
    "- **Risk**: Kill switch status, VaR, drawdown\n"
    "- **ML**: Pipeline status, drift monitoring, anomaly detection\n\n"
    'Try asking: *"What\'s my P&L today?"* or *"Show open positions"*'
)


# ── Endpoints ────────────────────────────────────────────

@router.post("/message", response_model=ChatResponse)
async def send_message(
    request: Request,
    req: ChatRequest,
    user: dict = Depends(require_roles("admin", "trader")),
    _: None = Depends(chat_limiter),
    strategy_repo: StrategyRepository = Depends(get_strategy_repo),
    order_repo: OrderRepository = Depends(get_order_repo),
    fill_repo: FillRepository = Depends(get_fill_repo),
):
    """Process a user message: detect intent, execute tools, return response."""
    conv_id, conv = _get_or_create_conversation(req.conversation_id)

    # Store user message
    user_msg = _make_msg("user", [{"type": "text", "text": req.message}])
    conv["messages"].append(user_msg.model_dump())

    # Detect intent
    tool_name, args = detect_intent(req.message)

    if not tool_name:
        # No tool match — return help
        assistant_msg = _make_msg("assistant", [{"type": "text", "text": _HELP_TEXT}])
        conv["messages"].append(assistant_msg.model_dump())
        return ChatResponse(conversation_id=conv_id, message=assistant_msg)

    tier = get_tier(tool_name)
    tool_id = f"tc_{uuid.uuid4().hex[:8]}"

    tool_call_part: dict[str, Any] = {
        "type": "tool_call",
        "tool_name": tool_name,
        "tool_id": tool_id,
        "args": args,
        "tier": tier,
    }

    # T0: Execute immediately, return result
    if tier == "T0":
        result = await execute_tool(
            tool_name, args, request=request,
            strategy_repo=strategy_repo,
            order_repo=order_repo,
            fill_repo=fill_repo,
        )
        result_part: dict[str, Any] = {
            "type": "tool_result",
            "tool_id": tool_id,
            "result": result,
            "status": "error" if "error" in result else "success",
        }
        text = format_text(tool_name, result)
        parts = [tool_call_part, result_part, {"type": "text", "text": text}]
        assistant_msg = _make_msg("assistant", parts)
        conv["messages"].append(assistant_msg.model_dump())
        return ChatResponse(conversation_id=conv_id, message=assistant_msg)

    # T1-T3: Return proposal, await confirmation
    conv["pending_tools"][tool_id] = {
        "tool_name": tool_name, "args": args, "tier": tier,
    }

    confirm_text = _confirmation_text(tool_name, args, tier)
    parts = [{"type": "text", "text": confirm_text}, tool_call_part]
    assistant_msg = _make_msg("assistant", parts)
    conv["messages"].append(assistant_msg.model_dump())
    return ChatResponse(conversation_id=conv_id, message=assistant_msg)


@router.get("/history/{conversation_id}", response_model=ChatHistoryResponse)
async def get_history(
    conversation_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
):
    """Get conversation message history."""
    if conversation_id not in _conversations:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"messages": _conversations[conversation_id]["messages"]}


@router.post("/confirm/{conversation_id}", response_model=ToolConfirmResponse)
async def confirm_tool(
    request: Request,
    conversation_id: str,
    req: ConfirmRequest,
    user: dict = Depends(require_roles("admin", "trader")),
    _: None = Depends(chat_limiter),
    strategy_repo: StrategyRepository = Depends(get_strategy_repo),
    order_repo: OrderRepository = Depends(get_order_repo),
    fill_repo: FillRepository = Depends(get_fill_repo),
):
    """Confirm and execute a pending T1-T3 tool action."""
    if conversation_id not in _conversations:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conv = _conversations[conversation_id]
    pending = conv["pending_tools"].pop(req.tool_id, None)
    if pending is None:
        raise HTTPException(status_code=404, detail="No pending tool with this ID")

    tier = pending["tier"]

    # T2/T3 require PIN verification
    if tier in ("T2", "T3") and not req.pin:
        conv["pending_tools"][req.tool_id] = pending  # Re-add
        raise HTTPException(status_code=400, detail="PIN required for this action")

    if tier in ("T2", "T3") and req.pin:
        from ....core.auth import _trading_pin
        if req.pin != _trading_pin:
            conv["pending_tools"][req.tool_id] = pending
            raise HTTPException(status_code=401, detail="Invalid trading PIN")

    # Execute the tool
    result = await execute_tool(
        pending["tool_name"], pending["args"], request=request,
        strategy_repo=strategy_repo,
        order_repo=order_repo,
        fill_repo=fill_repo,
    )

    # Record result in conversation
    result_msg = _make_msg("assistant", [
        {
            "type": "tool_result",
            "tool_id": req.tool_id,
            "result": result,
            "status": "error" if "error" in result else "success",
        },
        {"type": "text", "text": format_text(pending["tool_name"], result)},
    ])
    conv["messages"].append(result_msg.model_dump())

    username = user.get("sub", "unknown")
    logger.info(
        "AI chat tool confirmed: user=%s tool=%s args=%s",
        username, pending["tool_name"], pending["args"],
    )
    return {"success": "error" not in result, "result": result}


@router.post("/reject/{conversation_id}", response_model=ToolRejectResponse)
async def reject_tool(
    conversation_id: str,
    req: RejectRequest,
    _: dict = Depends(require_roles("admin", "trader")),
):
    """Reject a pending tool action."""
    if conversation_id not in _conversations:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conv = _conversations[conversation_id]
    pending = conv["pending_tools"].pop(req.tool_id, None)
    if pending is None:
        raise HTTPException(status_code=404, detail="No pending tool with this ID")

    cancel_msg = _make_msg("assistant", [
        {
            "type": "tool_result",
            "tool_id": req.tool_id,
            "result": {"message": "Action cancelled by user."},
            "status": "cancelled",
        },
        {"type": "text", "text": "Action cancelled. Is there anything else I can help with?"},
    ])
    conv["messages"].append(cancel_msg.model_dump())
    return {"success": True}


# ── Helpers ────────────────────────────────────────────────

def _confirmation_text(tool_name: str, args: dict, tier: str) -> str:
    """Generate confirmation prompt for T1-T3 tools."""
    if tool_name == "close_position":
        return f"I'll close your **{args.get('symbol', '?')}** position. Please confirm with PIN."
    if tool_name == "place_order":
        return (
            f"I'll place a **{args.get('side', '?')}** order: "
            f"{args.get('quantity', 0)} {args.get('symbol', '?')} at {args.get('type', 'MARKET')}. "
            "Please confirm with PIN."
        )
    if tool_name == "enable_strategy":
        return f"I'll enable strategy **{args.get('id', '?')}**. Please confirm."
    if tool_name == "disable_strategy":
        return f"I'll disable strategy **{args.get('id', '?')}**. Please confirm."
    if tool_name == "activate_kill_switch":
        return "**WARNING**: I'll activate the kill switch. This halts ALL trading. Confirm with PIN."
    if tool_name == "deactivate_kill_switch":
        return "I'll deactivate the kill switch and resume trading. Confirm with PIN."
    return f"This action ({tool_name}) requires confirmation."
