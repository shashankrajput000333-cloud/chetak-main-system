"""Response schemas for trading endpoints."""
from __future__ import annotations

from pydantic import BaseModel


class WebhookAckResponse(BaseModel):
    status: str = "accepted"
    message: str = ""
