"""Response schemas for chat endpoints."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ChatHistoryResponse(BaseModel):
    conversation_id: str = ""
    messages: list[dict[str, Any]] = []


class ToolConfirmResponse(BaseModel):
    status: str = "ok"
    tool_name: str = ""
    result: dict[str, Any] = {}


class ToolRejectResponse(BaseModel):
    rejected: bool = True
    tool_name: str = ""
