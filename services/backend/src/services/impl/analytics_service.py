"""Concrete AnalyticsService — performance attribution, drawdown, rolling metrics."""
from __future__ import annotations

import logging
import math
from collections import defaultdict
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from ...repositories.base import TradeLogRepository
from ..base import (
    AnalyticsService,
    DrawdownResult,
    RedisReader,
    RollingMetrics,
)

logger = logging.getLogger(__name__)

# Risk-free rate: RBI repo rate ~7% annualized
_RF_DAILY = 0.07 / 252


# ---------------------------------------------------------------------------
# Pure math helpers (no infra imports)
# ---------------------------------------------------------------------------


def sharpe(returns: list[float], rf_daily: float = _RF_DAILY) -> float:
    """Annualized Sharpe ratio."""
    if len(returns) < 2:
        return 0.0
    n = len(returns)
    mean_r = sum(returns) / n - rf_daily
    variance = sum((r - sum(returns) / n) ** 2 for r in returns) / (n - 1)
    std_r = variance ** 0.5
    if std_r == 0:
        return 0.0
    return round(mean_r / std_r * math.sqrt(252), 2)


def sortino(returns: list[float], rf_daily: float = _RF_DAILY) -> float:
    """Annualized Sortino ratio."""
    if len(returns) < 2:
        return 0.0
    mean_r = sum(returns) / len(returns) - rf_daily
    downside = [r for r in returns if r < 0]
    if not downside:
        return 0.0
    down_std = (sum(r ** 2 for r in downside) / len(downside)) ** 0.5
    if down_std == 0:
        return 0.0
    return round(mean_r / down_std * math.sqrt(252), 2)


def compute_drawdown(
    daily_pnl: dict[str, float],
) -> DrawdownResult:
    """Compute underwater drawdown curve from date-keyed daily PnL."""
    if not daily_pnl:
        return DrawdownResult(max_drawdown_pct=0.0, current_drawdown_pct=0.0, peak_value=0.0)

    sorted_dates = sorted(daily_pnl.keys())
    cumulative = 0.0
    peak = 0.0
    max_dd = 0.0
    dates: list[str] = []
    underwater: list[float] = []
    cum_series: list[float] = []

    for d in sorted_dates:
        cumulative += daily_pnl[d]
        peak = max(peak, cumulative)
        dd = ((cumulative - peak) / peak * 100) if peak > 0 else 0.0
        max_dd = min(max_dd, dd)
        dates.append(d)
        underwater.append(round(dd, 2))
        cum_series.append(round(cumulative, 2))

    current_dd = underwater[-1] if underwater else 0.0
    return DrawdownResult(
        max_drawdown_pct=round(max_dd, 2),
        current_drawdown_pct=current_dd,
        peak_value=round(peak, 2),
        dates=dates,
        underwater_curve=underwater,
        cumulative_pnl=cum_series,
    )


def compute_histogram(pnls: list[float], num_bins: int = 20) -> dict[str, Any]:
    """Compute a histogram of PnL values."""
    filtered = [p for p in pnls if p != 0.0]
    if not filtered:
        return {"bins": [], "mean": 0.0, "median": 0.0, "total_trades": len(pnls)}

    mn, mx = min(filtered), max(filtered)
    if mn == mx:
        return {
            "bins": [{"bin_start": mn, "bin_end": mn, "count": len(filtered)}],
            "mean": mn, "median": mn, "total_trades": len(pnls),
        }

    step = (mx - mn) / num_bins
    bins = []
    for i in range(num_bins):
        lo = mn + i * step
        hi = lo + step
        if i < num_bins - 1:
            cnt = sum(1 for p in filtered if lo <= p < hi)
        else:
            cnt = sum(1 for p in filtered if lo <= p <= hi)
        bins.append({"bin_start": round(lo, 2), "bin_end": round(hi, 2), "count": cnt})

    sorted_pnls = sorted(filtered)
    mean_val = sum(filtered) / len(filtered)
    mid = len(sorted_pnls) // 2
    median_val = sorted_pnls[mid] if len(sorted_pnls) % 2 else (sorted_pnls[mid - 1] + sorted_pnls[mid]) / 2

    return {
        "bins": bins,
        "mean": round(mean_val, 2),
        "median": round(median_val, 2),
        "total_trades": len(pnls),
    }


def compute_time_of_day(trades: list[Any]) -> list[dict[str, Any]]:
    """Group trades by IST hour and compute per-hour PnL/win-rate."""
    ist = timezone(timedelta(hours=5, minutes=30))
    hourly: dict[int, list[float]] = defaultdict(list)

    for t in trades:
        ts = getattr(t, "timestamp", None) or getattr(t, "created_at", None)
        pnl = float(getattr(t, "net_value", 0.0) or 0.0)
        if ts and pnl != 0.0:
            if isinstance(ts, str):
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            elif isinstance(ts, int | float):
                dt = datetime.fromtimestamp(
                    ts / 1000 if ts > 1e12 else ts, tz=UTC,
                )
            elif isinstance(ts, datetime):
                dt = ts if ts.tzinfo else ts.replace(tzinfo=UTC)
            else:
                continue
            hour = dt.astimezone(ist).hour
            if 9 <= hour <= 15:
                hourly[hour].append(pnl)

    entries = []
    for hour in range(9, 16):
        pnls = hourly.get(hour, [])
        if pnls:
            wins = sum(1 for p in pnls if p > 0)
            entries.append({
                "hour": hour,
                "trade_count": len(pnls),
                "avg_pnl": round(sum(pnls) / len(pnls), 2),
                "total_pnl": round(sum(pnls), 2),
                "win_rate": round(wins / len(pnls) * 100, 1),
            })
        else:
            entries.append({"hour": hour, "trade_count": 0, "avg_pnl": 0.0, "total_pnl": 0.0, "win_rate": 0.0})
    return entries


# ---------------------------------------------------------------------------
# Service Implementation
# ---------------------------------------------------------------------------


class AnalyticsServiceImpl(AnalyticsService):
    """Pure Q-Logic analytics service.

    Redis reads happen through the ``RedisReader`` protocol — no direct
    redis import.  Attribution engine is imported lazily.
    """

    def __init__(
        self,
        trade_log_repo: TradeLogRepository,
        redis_reader: RedisReader | None = None,
    ) -> None:
        self._trade_log_repo = trade_log_repo
        self._redis = redis_reader

    async def get_attribution(self, **params: Any) -> dict[str, Any]:
        from ...analytics.performance_attribution import PerformanceAttributionEngine

        trades = await self._trade_log_repo.list_trades(limit=10_000)
        engine = PerformanceAttributionEngine()
        if trades:
            engine.add_trades(trades)
        report = engine.generate_report()
        return {
            "total_pnl": report.total_pnl,
            "total_trades": report.total_trades,
            "win_rate": report.overall_win_rate,
            "sharpe_ratio": report.overall_sharpe,
            "by_strategy": [
                {
                    "strategy_id": s.dimension.removeprefix("strategy:"),
                    "pnl": s.total_pnl,
                    "trade_count": s.trade_count,
                    "win_rate": s.win_rate,
                }
                for s in report.by_strategy
            ],
            "by_symbol": [
                {
                    "symbol": s.dimension.removeprefix("symbol:"),
                    "pnl": s.total_pnl,
                    "trade_count": s.trade_count,
                }
                for s in report.by_symbol
            ],
        }

    async def get_monthly_pnl(self) -> list[dict[str, Any]]:
        return await self._trade_log_repo.aggregate_monthly_pnl()

    async def get_by_strategy(self) -> list[dict[str, Any]]:
        return await self._trade_log_repo.aggregate_by_strategy()

    async def get_drawdown(self) -> DrawdownResult:
        daily_pnl = await self._read_daily_pnl()
        return compute_drawdown(daily_pnl)

    async def get_rolling_metrics(self, windows: list[int] | None = None) -> list[RollingMetrics]:
        windows = windows or [30, 60, 90]
        daily_pnl = await self._read_daily_pnl()
        if not daily_pnl:
            return []

        sorted_dates = sorted(daily_pnl.keys())
        returns = [daily_pnl[d] for d in sorted_dates]
        min_window = min(windows)
        results: list[RollingMetrics] = []

        for i in range(min_window, len(returns)):
            for w in windows:
                window_returns = returns[max(0, i - w): i]
                results.append(RollingMetrics(
                    window_days=w,
                    sharpe=sharpe(window_returns),
                    sortino=sortino(window_returns),
                    calmar=0.0,
                    total_return=round(sum(window_returns), 2),
                ))
        return results

    async def get_returns_histogram(self, num_bins: int = 20) -> dict[str, Any]:
        trades = await self._trade_log_repo.list_trades(limit=10_000)
        pnls = [t.net_value for t in trades if hasattr(t, "net_value")]
        return compute_histogram(pnls, num_bins)

    async def get_sentiment(self) -> dict[str, Any]:
        if self._redis is None:
            return {"market_score": 0.0, "market_direction": "neutral", "symbols": []}

        try:
            import orjson
            keys = await self._redis.scan_keys(3, "sentiment:*")
            symbols = []
            for key in keys:
                raw = await self._redis.get(3, key)
                if not raw:
                    continue
                data = orjson.loads(raw)
                sym = key.split(":")[-1]
                score = float(data.get("score", 0.0))
                direction = "bullish" if score > 0.3 else ("bearish" if score < -0.3 else "neutral")
                symbols.append({
                    "symbol": sym,
                    "score": round(score, 3),
                    "articles": int(data.get("articles", 0)),
                    "direction": direction,
                })
        except Exception:
            logger.warning("get_sentiment Redis read failed", exc_info=True)
            return {"market_score": 0.0, "market_direction": "neutral", "symbols": []}

        if not symbols:
            return {"market_score": 0.0, "market_direction": "neutral", "symbols": []}

        avg = sum(s["score"] for s in symbols) / len(symbols)
        mkt_dir = "bullish" if avg > 0.3 else ("bearish" if avg < -0.3 else "neutral")
        return {"market_score": round(avg, 3), "market_direction": mkt_dir, "symbols": symbols}

    async def get_fill_quality(self) -> dict[str, Any]:
        # FillQualityScorer is wired on OMS gateway — not accessible from service layer.
        # This will be injected via a protocol adapter when endpoint is refactored.
        return {"entries": [], "overall_slippage_bps": 0.0, "overall_fill_rate": 0.0}

    async def get_correlation_risk(self) -> dict[str, Any]:
        if self._redis is None:
            return {"entries": [], "max_penalty": 1.0}

        try:
            import orjson
            raw = await self._redis.get(2, "ml:correlation_penalties")
            if raw:
                data = orjson.loads(raw)
                entries = [
                    {
                        "pair": e.get("pair", ""),
                        "correlation": round(e.get("correlation", 0.0), 3),
                        "penalty": round(e.get("penalty", 1.0), 3),
                    }
                    for e in data.get("pairs", [])
                ]
                max_penalty = min(e["penalty"] for e in entries) if entries else 1.0
                return {"entries": entries, "max_penalty": round(max_penalty, 3)}
        except Exception:
            logger.warning("get_correlation_risk Redis read failed", exc_info=True)

        return {"entries": [], "max_penalty": 1.0}

    async def get_time_of_day(self) -> list[dict[str, Any]]:
        trades = await self._trade_log_repo.list_trades(limit=10_000)
        return compute_time_of_day(trades)

    # ── Private helpers ────────────────────────────────────────────

    async def _read_daily_pnl(self) -> dict[str, float]:
        """Read daily PnL from Redis perf snapshots."""
        if self._redis is None:
            return {}

        daily_pnl: dict[str, float] = defaultdict(float)
        try:
            import orjson
            keys = await self._redis.scan_keys(2, "perf:*")
            for key in keys:
                parts = key.split(":")
                if len(parts) != 3 or len(parts[2]) != 10 or not parts[2][0].isdigit():
                    continue
                raw = await self._redis.get(2, key)
                if raw:
                    snapshot = orjson.loads(raw)
                    daily_pnl[parts[2]] += float(snapshot.get("total_pnl", 0.0))
        except Exception:
            logger.warning("_read_daily_pnl Redis read failed", exc_info=True)

        return dict(daily_pnl)
