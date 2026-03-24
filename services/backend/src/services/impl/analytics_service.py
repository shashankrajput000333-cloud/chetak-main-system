"""Concrete AnalyticsService — performance attribution, drawdown, rolling metrics.

Pure math helpers live in ``analytics_math.py`` (same package).
This module contains only the service class and its Redis-reading
private helpers.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from ...core.error_handling import NotFoundError
from ...repositories.base import FillRepository, OrderRepository, TradeLogRepository
from ..base import (
    AnalyticsService,
    DrawdownResult,
    RedisReader,
    RollingMetrics,
)
from .analytics_math import (
    _compute_drawdown_series,
    calmar,
    compute_drawdown,
    compute_histogram,
    compute_qq,
    compute_tearsheet,
    compute_time_of_day,
    sharpe,
    sortino,
)

logger = logging.getLogger(__name__)


# Re-export math helpers so existing ``from analytics_service import sharpe``
# continues to work (backward compat with test_analytics_math.py).
__all__ = [
    "AnalyticsServiceImpl",
    "sharpe", "sortino", "calmar",
    "compute_drawdown", "compute_histogram", "compute_time_of_day",
    "compute_qq", "compute_tearsheet",
    "_compute_drawdown_series",
]


class AnalyticsServiceImpl(AnalyticsService):
    """Pure Q-Logic analytics service.

    Redis reads happen through the ``RedisReader`` protocol -- no direct
    redis import.  Attribution engine is imported lazily.
    """

    def __init__(
        self,
        trade_log_repo: TradeLogRepository,
        redis_reader: RedisReader | None = None,
        order_repo: OrderRepository | None = None,
        fill_repo: FillRepository | None = None,
    ) -> None:
        self._trade_log_repo = trade_log_repo
        self._redis = redis_reader
        self._order_repo = order_repo
        self._fill_repo = fill_repo

    # ── v1 Analytics ──────────────────────────────────────────────

    async def get_attribution(self, **params: Any) -> dict[str, Any]:
        _empty = {
            "total_pnl": 0.0, "total_trades": 0, "win_rate": 0.0,
            "sharpe_ratio": 0.0, "by_strategy": [], "by_symbol": [],
        }
        trades = await self._trade_log_repo.list_trades(limit=10_000)
        if not trades:
            return _empty

        try:
            from ...analytics.performance_attribution import PerformanceAttributionEngine

            engine = PerformanceAttributionEngine()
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
        except Exception:
            logger.warning("Attribution engine failed, computing from trade_log", exc_info=True)
            pnls = [float(t.net_value or 0) for t in trades]
            non_zero = [p for p in pnls if p != 0.0]
            wins = sum(1 for p in non_zero if p > 0)
            return {
                "total_pnl": round(sum(pnls), 2),
                "total_trades": len(non_zero),
                "win_rate": round(wins / max(len(non_zero), 1) * 100, 1),
                "sharpe_ratio": sharpe(pnls) if len(pnls) >= 2 else 0.0,
                "by_strategy": [],
                "by_symbol": [],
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

    # ── v2 Analytics ──────────────────────────────────────────────

    async def get_regime_equity_curve(
        self, strategy_id: str, days: int = 30,
    ) -> dict[str, Any]:
        """Equity curve annotated with regime labels per date."""
        daily_pnl = await self._read_daily_pnl_for_strategy(strategy_id, days)
        regime_map = await self._read_regime_history()

        if not daily_pnl:
            return {"data": [], "regime_stats": {}}

        sorted_dates = sorted(daily_pnl.keys())
        equity = 0.0
        data: list[dict[str, Any]] = []
        regime_buckets: dict[str, list[float]] = defaultdict(list)

        for d in sorted_dates:
            equity += daily_pnl[d]
            regime = regime_map.get(d, "UNKNOWN")
            data.append({
                "date": d,
                "equity": round(equity, 2),
                "benchmark": 0.0,
                "regime": regime,
            })
            regime_buckets[regime].append(daily_pnl[d])

        regime_stats: dict[str, dict[str, Any]] = {}
        for regime, returns in regime_buckets.items():
            avg_ret = sum(returns) / len(returns) if returns else 0.0
            regime_stats[regime] = {
                "days": len(returns),
                "avg_return": round(avg_ret, 4),
                "sharpe": sharpe(returns) if len(returns) >= 2 else 0.0,
            }

        return {"data": data, "regime_stats": regime_stats}

    async def get_tearsheet(
        self, strategy_id: str, start_date: str | None = None,
    ) -> dict[str, Any]:
        """Compute a professional-grade strategy tearsheet."""
        trades = await self._trade_log_repo.list_trades(
            strategy_id=strategy_id, limit=10_000,
        )
        if start_date and trades:
            try:
                cutoff = datetime.fromisoformat(start_date).replace(tzinfo=UTC)
                filtered = []
                for t in trades:
                    ts = t.timestamp
                    if ts is None:
                        filtered.append(t)
                        continue
                    if isinstance(ts, datetime):
                        cmp = ts if ts.tzinfo else ts.replace(tzinfo=UTC)
                    else:
                        cmp = cutoff
                    if cmp >= cutoff:
                        filtered.append(t)
                trades = filtered
            except ValueError:
                pass

        daily_returns = await self._read_daily_returns_for_strategy(strategy_id)
        return compute_tearsheet(daily_returns, trades, strategy_id)

    async def get_qq_plot(
        self, strategy_id: str, return_type: str = "daily",
    ) -> dict[str, Any]:
        """Compute Q-Q plot data for the strategy's return distribution."""
        if return_type == "trade":
            trades = await self._trade_log_repo.list_trades(
                strategy_id=strategy_id, limit=10_000,
            )
            returns = [
                float(getattr(t, "net_value", 0.0) or 0.0)
                for t in trades
            ]
            returns = [r for r in returns if r != 0.0]
        else:
            returns = await self._read_daily_returns_for_strategy(strategy_id)
        return compute_qq(returns)

    async def get_strategy_funnel(
        self, strategy_id: str, days: int = 30,
    ) -> dict[str, Any]:
        """Strategy conversion funnel from available data."""
        trades = await self._trade_log_repo.list_trades(
            strategy_id=strategy_id, limit=10_000,
        )
        if trades and days < 365:
            cutoff = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
            from datetime import timedelta
            cutoff = cutoff - timedelta(days=days)
            recent: list[Any] = []
            for t in trades:
                ts = t.timestamp
                if ts is None:
                    recent.append(t)
                    continue
                if isinstance(ts, datetime):
                    cmp = ts if ts.tzinfo else ts.replace(tzinfo=UTC)
                    if cmp >= cutoff:
                        recent.append(t)
            trades = recent

        executed = len(trades)
        pnls = [float(getattr(t, "net_value", 0.0) or 0.0) for t in trades]
        profitable = sum(1 for p in pnls if p > 0)
        closed = sum(1 for p in pnls if p != 0.0)

        # Estimate earlier funnel stages from known ratios.
        # TODO: wire to signal-level counters when decision audit (BE-2) is done
        estimated_risk_passed = int(executed * 1.3) if executed > 0 else 0
        estimated_ml_passed = int(estimated_risk_passed * 1.4) if estimated_risk_passed > 0 else 0
        estimated_signals = int(estimated_ml_passed * 1.8) if estimated_ml_passed > 0 else 0

        stages = [
            {"name": "Signals Generated", "count": estimated_signals},
            {"name": "ML Filter Passed", "count": estimated_ml_passed},
            {"name": "Risk Check Passed", "count": estimated_risk_passed},
            {"name": "Orders Executed", "count": executed},
            {"name": "Trades Closed", "count": closed},
            {"name": "Profitable Trades", "count": profitable},
        ]
        return {"stages": stages}

    async def get_yearly_returns(self, strategy_id: str) -> dict[str, Any]:
        """Aggregate performance by calendar year from trade log."""
        trades = await self._trade_log_repo.list_trades(
            strategy_id=strategy_id, limit=10_000,
        )
        daily_returns = await self._read_daily_returns_for_strategy(strategy_id)

        yearly: dict[int, dict[str, Any]] = defaultdict(
            lambda: {"pnl": 0.0, "trades": 0, "returns": []},
        )
        for t in trades:
            ts = t.timestamp
            if ts is None:
                continue
            year = ts.year if isinstance(ts, datetime) else 0
            if year == 0:
                continue
            pnl = float(getattr(t, "net_value", 0.0) or 0.0)
            yearly[year]["pnl"] += pnl
            yearly[year]["trades"] += 1

        years: list[dict[str, Any]] = []
        for year in sorted(yearly.keys()):
            yr = yearly[year]
            yr_returns = yr["returns"] if yr["returns"] else daily_returns
            sharpe_val = sharpe(yr_returns) if len(yr_returns) >= 2 else 0.0
            dd = _compute_drawdown_series(yr_returns)
            max_dd = min(dd) if dd else 0.0

            years.append({
                "year": year,
                "return_pct": round(yr["pnl"], 2),
                "sharpe": sharpe_val,
                "max_dd": round(max_dd, 2),
                "trades": yr["trades"],
            })

        return {"years": years}

    # ── Decision Audit ──────────────────────────────────────────────

    async def get_decision_audit(self, order_id: str) -> dict[str, Any]:
        """Return full decision context for a specific trade.

        Reads from the ``orders`` table ``metadata`` JSONB column (populated
        by signal_service when the order is created) and joins with fills.
        """
        if self._order_repo is None:
            raise NotFoundError("Order", order_id)

        record = await self._order_repo.get_by_id(order_id)
        if record is None:
            raise NotFoundError("Order", order_id)

        # Parse metadata JSONB -- may be dict, str, or absent
        metadata: dict[str, Any] = {}
        raw_meta = getattr(record, "metadata", None)
        if raw_meta:
            if isinstance(raw_meta, dict):
                metadata = raw_meta
            elif isinstance(raw_meta, str):
                import orjson

                try:
                    metadata = orjson.loads(raw_meta)
                except Exception:
                    metadata = {}

        # Enrich with fill data
        fills_data: list[dict[str, Any]] = []
        if self._fill_repo is not None:
            try:
                fills = await self._fill_repo.get_by_order_id(order_id)
                fills_data = [
                    {
                        "fill_id": f.fill_id,
                        "quantity": f.quantity,
                        "price_paisa": f.price_paisa,
                        "side": f.side,
                        "timestamp": str(f.timestamp) if f.timestamp else None,
                    }
                    for f in fills
                ]
            except Exception:
                logger.debug("Decision audit: fill query failed for %s", order_id)

        # Extract structured decision fields from metadata
        signal = metadata.get("signal", {})
        indicators = metadata.get("indicators", {})
        filters = metadata.get("filters", {})
        sizing = metadata.get("sizing", {})
        expected_impact = metadata.get("expected_impact", {})

        return {
            "order_id": order_id,
            "timestamp_ms": record.created_at,
            "action": record.side.upper() if record.side else "",
            "symbol": record.symbol,
            "strategy_id": record.strategy_id,
            "signal": signal,
            "indicators": indicators,
            "filters": filters,
            "sizing": sizing,
            "expected_impact": expected_impact,
            "fills": fills_data,
            "raw_metadata": metadata,
        }

    # ── Private Redis helpers ─────────────────────────────────────

    async def _read_daily_pnl(self) -> dict[str, float]:
        """Read daily PnL from Redis perf snapshots (all strategies)."""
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

    async def _read_daily_pnl_for_strategy(
        self, strategy_id: str, days: int = 90,
    ) -> dict[str, float]:
        """Read daily PnL from Redis perf snapshots for a specific strategy."""
        if self._redis is None:
            return {}

        daily_pnl: dict[str, float] = {}
        try:
            import orjson
            pattern = f"perf:{strategy_id}:*"
            keys = await self._redis.scan_keys(2, pattern)
            for key in keys:
                parts = key.split(":")
                if len(parts) != 3 or len(parts[2]) != 10 or not parts[2][0].isdigit():
                    continue
                raw = await self._redis.get(2, key)
                if raw:
                    snapshot = orjson.loads(raw)
                    daily_pnl[parts[2]] = float(snapshot.get("total_pnl", 0.0))
        except Exception:
            logger.warning("_read_daily_pnl_for_strategy Redis read failed", exc_info=True)

        if len(daily_pnl) > days:
            sorted_dates = sorted(daily_pnl.keys(), reverse=True)[:days]
            daily_pnl = {d: daily_pnl[d] for d in sorted_dates}

        return daily_pnl

    async def _read_daily_returns_for_strategy(
        self, strategy_id: str,
    ) -> list[float]:
        """Read daily returns array from Redis.

        Key: perf:{strategy_id}:daily_returns (JSON array, STRING type).
        """
        if self._redis is None:
            return []
        try:
            import orjson
            key = f"perf:{strategy_id}:daily_returns"
            raw = await self._redis.get(2, key)
            if raw:
                data = orjson.loads(raw)
                return [float(x) for x in data]
        except Exception:
            logger.warning("_read_daily_returns_for_strategy Redis failed", exc_info=True)
        return []

    async def _read_regime_history(self) -> dict[str, str]:
        """Read current regime from Redis.

        No persistent regime history table exists yet, so we use the
        current regime for all recent dates (best available proxy).
        """
        if self._redis is None:
            return {}
        try:
            import orjson
            raw = await self._redis.get(2, "engine:regime")
            if raw:
                data = orjson.loads(raw)
                regime = data.get("regime", "UNKNOWN")
                return defaultdict(lambda: regime)  # type: ignore[return-value]
        except Exception:
            logger.warning("_read_regime_history Redis read failed", exc_info=True)
        return {}
