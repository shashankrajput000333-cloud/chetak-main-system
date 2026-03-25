"""Common response schemas shared across domains."""
from __future__ import annotations

import os
from datetime import datetime, time as dt_time
from typing import Any

from pydantic import BaseModel

from chetak_config_common.clock import IST, now_ms

# ---------------------------------------------------------------------------
# Market session detection
# ---------------------------------------------------------------------------

# NSE trading session phases (IST, no DST in India)
_PHASE_PRE_MARKET = "pre_market"     # 09:00 - 09:15
_PHASE_OPEN = "open"                  # 09:15 - 15:30
_PHASE_POST_MARKET = "post_market"    # 15:30 - 16:00
_PHASE_CLOSED = "closed"              # 16:00 - 09:00

# Client polling hints per phase (milliseconds)
_REFRESH_MS: dict[str, int] = {
    _PHASE_OPEN: 3_000,
    _PHASE_PRE_MARKET: 10_000,
    _PHASE_POST_MARKET: 30_000,
    _PHASE_CLOSED: 300_000,
}

# Staleness threshold per phase (milliseconds)
_STALE_THRESHOLD_MS: dict[str, int] = {
    _PHASE_OPEN: 60_000,         # 1 min during market
    _PHASE_PRE_MARKET: 300_000,  # 5 min pre-market
    _PHASE_POST_MARKET: 600_000, # 10 min post-market
    _PHASE_CLOSED: 0,            # Never stale when closed (data is "closing")
}


def get_market_phase() -> str:
    """Determine current NSE market phase from IST wall clock."""
    now = datetime.now(IST).time()
    if dt_time(9, 0) <= now < dt_time(9, 15):
        return _PHASE_PRE_MARKET
    if dt_time(9, 15) <= now < dt_time(15, 30):
        return _PHASE_OPEN
    if dt_time(15, 30) <= now < dt_time(16, 0):
        return _PHASE_POST_MARKET
    return _PHASE_CLOSED


def get_trading_mode() -> str:
    """Return 'paper' or 'live' based on OMS_MODE env var."""
    oms_mode = os.environ.get("OMS_MODE", "local")
    # 'local' = paper, 'remote' = live (connects to real broker)
    return "live" if oms_mode == "remote" else "paper"


# ---------------------------------------------------------------------------
# Response Meta Envelope
# ---------------------------------------------------------------------------

class ResponseMeta(BaseModel):
    """Standard metadata envelope for ALL API responses.

    Follows production patterns from Alpaca, Bloomberg, Grafana:
    - market_phase: tells frontend if market is active
    - data_freshness: tells frontend if data is real-time or stale
    - next_refresh_ms: tells frontend how often to poll
    - trading_mode: tells frontend if this is paper or live
    """

    timestamp_ms: int
    market_phase: str          # pre_market|open|post_market|closed
    data_freshness: str        # live|delayed|closing|stale
    prices_as_of_ms: int | None = None
    next_refresh_ms: int
    trading_mode: str          # paper|live
    is_stale: bool


def build_response_meta(
    prices_as_of_ms: int | None = None,
    phase: str | None = None,
    trading_mode: str | None = None,
) -> ResponseMeta:
    """Build a ResponseMeta for the current moment.

    Usage in endpoints::

        meta = build_response_meta(prices_as_of_ms=last_tick_ts)
        return {"data": result, "meta": meta.model_dump()}
    """
    phase = phase or get_market_phase()
    ts = now_ms()
    mode = trading_mode or get_trading_mode()

    stale = False
    freshness = "live"

    if phase == _PHASE_CLOSED:
        freshness = "closing"
    elif phase == _PHASE_POST_MARKET:
        freshness = "closing"
    elif prices_as_of_ms is not None:
        age_ms = ts - prices_as_of_ms
        threshold = _STALE_THRESHOLD_MS.get(phase, 60_000)
        if threshold > 0 and age_ms > threshold:
            stale = True
            freshness = "stale"
        elif age_ms > 15_000:
            freshness = "delayed"
    elif phase == _PHASE_OPEN:
        # No price data during market hours = stale
        freshness = "stale"
        stale = True

    return ResponseMeta(
        timestamp_ms=ts,
        market_phase=phase,
        data_freshness=freshness,
        prices_as_of_ms=prices_as_of_ms,
        next_refresh_ms=_REFRESH_MS.get(phase, 300_000),
        trading_mode=mode,
        is_stale=stale,
    )


class StatusResponse(BaseModel):
    """Generic status response for actions."""
    status: str = "ok"
    message: str = ""


class OverrideResponse(BaseModel):
    status: str = "ok"
    expires_in: str = "24h"


class AlphaAttributionResponse(BaseModel):
    date: str = ""
    attributions: list[dict[str, Any]] = []
    total_alpha: float = 0.0


class BrinsonAttributionResponse(BaseModel):
    period_days: int = 0
    portfolio_return: float = 0.0
    benchmark_return: float = 0.0
    active_return: float = 0.0
    allocation_effect: float = 0.0
    selection_effect: float = 0.0
    interaction_effect: float = 0.0
    sectors: list[dict[str, Any]] = []
