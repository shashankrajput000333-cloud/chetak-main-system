"""Messaging layer — typed event schemas and domain-aware routing.

This module formalizes the event contracts between backend services.
Events are frozen dataclasses with serialization support.

QCLAW: Layer 6 (Messaging) — sits between Service and Infrastructure.
"""
from __future__ import annotations
