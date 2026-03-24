"""Pure math helpers for analytics — no infra imports.

All functions are stateless, synchronous, and operate on plain
Python data structures.  Used by ``AnalyticsServiceImpl`` and
tested independently in ``tests/test_analytics_math.py`` and
``tests/test_analytics_v2.py``.
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from ..base import DrawdownResult

# Risk-free rate: RBI repo rate ~7% annualized
_RF_DAILY = 0.07 / 252


# ---------------------------------------------------------------------------
# Core ratio helpers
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


def calmar(returns: list[float], max_dd_pct: float) -> float:
    """Annualized Calmar ratio = CAGR / |max drawdown|."""
    if len(returns) < 2 or max_dd_pct == 0.0:
        return 0.0
    annual_return = sum(returns) / len(returns) * 252
    return round(annual_return / abs(max_dd_pct / 100), 2)


# ---------------------------------------------------------------------------
# Drawdown & histogram
# ---------------------------------------------------------------------------


def compute_drawdown(daily_pnl: dict[str, float]) -> DrawdownResult:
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


# ---------------------------------------------------------------------------
# Time-of-day
# ---------------------------------------------------------------------------


def compute_time_of_day(trades: list[Any]) -> list[dict[str, Any]]:
    """Group trades by IST hour and compute per-hour PnL/win-rate."""
    from chetak_config_common.clock import IST

    hourly: dict[int, list[float]] = defaultdict(list)

    for t in trades:
        ts = getattr(t, "timestamp", None) or getattr(t, "created_at", None)
        pnl = float(getattr(t, "net_value", 0.0) or 0.0)
        if not ts or pnl == 0.0:
            continue
        try:
            if isinstance(ts, str):
                if not ts or ts == "None":
                    continue
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            elif isinstance(ts, int | float):
                dt = datetime.fromtimestamp(
                    ts / 1000 if ts > 1e12 else ts, tz=UTC,
                )
            elif isinstance(ts, datetime):
                dt = ts if ts.tzinfo else ts.replace(tzinfo=UTC)
            else:
                continue
            hour = dt.astimezone(IST).hour
            if 9 <= hour <= 15:
                hourly[hour].append(pnl)
        except (ValueError, TypeError, OSError):
            continue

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
# Tearsheet helpers
# ---------------------------------------------------------------------------


def compute_tearsheet(
    daily_returns: list[float],
    trades: list[Any],
    strategy_id: str,
) -> dict[str, Any]:
    """Compute a professional strategy tearsheet from daily returns and trades."""
    summary = _compute_tearsheet_summary(daily_returns, trades)
    monthly = _compute_monthly_returns(daily_returns, trades)
    yearly = _compute_yearly_returns_from_daily(daily_returns)
    dd_series = _compute_drawdown_series(daily_returns)

    return {
        "summary": summary,
        "monthly_returns": monthly,
        "daily_returns": [round(r * 100, 4) for r in daily_returns],
        "drawdown_series": dd_series,
        "yearly_returns": yearly,
    }


def _compute_tearsheet_summary(
    daily_returns: list[float],
    trades: list[Any],
) -> dict[str, Any]:
    """Core tearsheet summary statistics."""
    if not daily_returns:
        return _empty_tearsheet_summary()

    n = len(daily_returns)
    total_return_pct = ((1 + sum(daily_returns)) - 1) * 100
    cum = 1.0
    for r in daily_returns:
        cum *= (1 + r)
    years = max(n / 252, 1 / 252)
    cagr = (cum ** (1 / years) - 1) * 100 if cum > 0 else 0.0

    sharpe_val = sharpe(daily_returns)
    sortino_val = sortino(daily_returns)

    dd_series = _compute_drawdown_series(daily_returns)
    max_dd = min(dd_series) if dd_series else 0.0
    max_dd_dur = _max_drawdown_duration(dd_series)
    calmar_val = calmar(daily_returns, max_dd) if max_dd != 0.0 else 0.0

    pnls = [float(getattr(t, "net_value", 0.0) or 0.0) for t in trades]
    pnls = [p for p in pnls if p != 0.0]
    total_trades = len(pnls)
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    win_rate = (len(wins) / total_trades * 100) if total_trades > 0 else 0.0
    avg_win = sum(wins) / len(wins) if wins else 0.0
    avg_loss = sum(losses) / len(losses) if losses else 0.0
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else 0.0
    avg_holding = _avg_holding_minutes(trades)

    return {
        "total_return": round(total_return_pct, 2),
        "cagr": round(cagr, 2),
        "sharpe": round(sharpe_val, 2),
        "sortino": round(sortino_val, 2),
        "calmar": round(calmar_val, 2),
        "max_drawdown": round(max_dd, 2),
        "max_drawdown_duration_days": max_dd_dur,
        "win_rate": round(win_rate, 1),
        "profit_factor": round(profit_factor, 2),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
        "total_trades": total_trades,
        "best_trade": round(max(pnls), 2) if pnls else 0.0,
        "worst_trade": round(min(pnls), 2) if pnls else 0.0,
        "avg_holding_minutes": round(avg_holding, 1),
    }


def _empty_tearsheet_summary() -> dict[str, Any]:
    return {
        "total_return": 0.0, "cagr": 0.0, "sharpe": 0.0, "sortino": 0.0,
        "calmar": 0.0, "max_drawdown": 0.0, "max_drawdown_duration_days": 0,
        "win_rate": 0.0, "profit_factor": 0.0, "avg_win": 0.0, "avg_loss": 0.0,
        "total_trades": 0, "best_trade": 0.0, "worst_trade": 0.0,
        "avg_holding_minutes": 0.0,
    }


def _compute_drawdown_series(daily_returns: list[float]) -> list[float]:
    """Compute drawdown percentage series from daily returns."""
    if not daily_returns:
        return []
    equity = 1.0
    peak = 1.0
    dd_series: list[float] = []
    for r in daily_returns:
        equity *= (1 + r)
        peak = max(peak, equity)
        dd_pct = ((equity - peak) / peak * 100) if peak > 0 else 0.0
        dd_series.append(round(dd_pct, 2))
    return dd_series


def _max_drawdown_duration(dd_series: list[float]) -> int:
    """Count max consecutive days in drawdown (dd < 0)."""
    if not dd_series:
        return 0
    max_dur = 0
    current = 0
    for dd in dd_series:
        if dd < 0:
            current += 1
            max_dur = max(max_dur, current)
        else:
            current = 0
    return max_dur


def _avg_holding_minutes(trades: list[Any]) -> float:
    """Estimate average holding time from trade timestamps."""
    opens: dict[str, datetime] = {}
    durations: list[float] = []
    for t in trades:
        ts = getattr(t, "timestamp", None)
        symbol = getattr(t, "symbol", "")
        side = getattr(t, "side", "")
        if ts is None or not symbol or not side:
            continue
        if isinstance(ts, str):
            try:
                ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            except ValueError:
                continue
        elif isinstance(ts, int | float):
            ts = datetime.fromtimestamp(ts / 1000 if ts > 1e12 else ts, tz=UTC)
        if not isinstance(ts, datetime):
            continue
        key = f"{symbol}:{getattr(t, 'strategy_id', '')}"
        if side.upper() == "BUY" and key not in opens:
            opens[key] = ts
        elif side.upper() == "SELL" and key in opens:
            delta = (ts - opens.pop(key)).total_seconds() / 60
            if delta > 0:
                durations.append(delta)
    return sum(durations) / len(durations) if durations else 0.0


def _compute_monthly_returns(
    daily_returns: list[float],
    trades: list[Any],
) -> list[dict[str, Any]]:
    """Group trades into monthly returns."""
    monthly: dict[tuple[int, int], float] = defaultdict(float)
    for t in trades:
        ts = getattr(t, "timestamp", None) or getattr(t, "created_at", None)
        pnl = float(getattr(t, "net_value", 0.0) or 0.0)
        if ts is None:
            continue
        if isinstance(ts, datetime):
            monthly[(ts.year, ts.month)] += pnl
        elif isinstance(ts, str):
            try:
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                monthly[(dt.year, dt.month)] += pnl
            except ValueError:
                continue
    results = []
    for (year, month), pnl in sorted(monthly.items()):
        results.append({"year": year, "month": month, "return_pct": round(pnl, 2)})
    return results


def _compute_yearly_returns_from_daily(daily_returns: list[float]) -> list[dict[str, Any]]:
    """Aggregate daily returns by 252-day chunks."""
    if not daily_returns:
        return []
    from chetak_config_common.clock import IST

    chunk_size = 252
    results: list[dict[str, Any]] = []
    current_year = datetime.now(IST).year
    n_chunks = max(1, math.ceil(len(daily_returns) / chunk_size))
    start_year = current_year - n_chunks + 1

    for i in range(n_chunks):
        chunk = daily_returns[i * chunk_size: (i + 1) * chunk_size]
        if not chunk:
            continue
        ret = sum(chunk) * 100
        results.append({"year": start_year + i, "return_pct": round(ret, 2)})
    return results


# ---------------------------------------------------------------------------
# Q-Q plot helpers (no scipy)
# ---------------------------------------------------------------------------


def compute_qq(returns: list[float]) -> dict[str, Any]:
    """Compute Q-Q plot data comparing observed returns to normal distribution.

    Uses the inverse normal CDF approximation (Beasley-Springer-Moro)
    so no scipy dependency is needed.
    """
    if len(returns) < 5:
        return {
            "theoretical_quantiles": [],
            "observed_quantiles": [],
            "reference_line": {"slope": 1.0, "intercept": 0.0},
            "stats": {"kurtosis": 0.0, "skewness": 0.0, "jarque_bera_pvalue": 1.0, "n_observations": len(returns)},
        }

    n = len(returns)
    sorted_returns = sorted(returns)
    mean_r = sum(returns) / n
    var_r = sum((r - mean_r) ** 2 for r in returns) / (n - 1)
    std_r = var_r ** 0.5 if var_r > 0 else 1e-10

    observed = [(r - mean_r) / std_r for r in sorted_returns]
    theoretical = [_norm_ppf((i + 0.5) / n) for i in range(n)]

    if len(theoretical) >= 2 and (max(theoretical) - min(theoretical)) > 0:
        t_mean = sum(theoretical) / n
        o_mean = sum(observed) / n
        num = sum((t - t_mean) * (o - o_mean) for t, o in zip(theoretical, observed, strict=False))
        den = sum((t - t_mean) ** 2 for t in theoretical)
        slope = num / den if den != 0 else 1.0
        intercept = o_mean - slope * t_mean
    else:
        slope, intercept = 1.0, 0.0

    skewness = _compute_skewness(returns, mean_r, std_r, n)
    kurtosis = _compute_kurtosis(returns, mean_r, std_r, n)
    jb_pvalue = _jarque_bera_pvalue(skewness, kurtosis, n)

    return {
        "theoretical_quantiles": [round(t, 4) for t in theoretical],
        "observed_quantiles": [round(o, 4) for o in observed],
        "reference_line": {"slope": round(slope, 4), "intercept": round(intercept, 4)},
        "stats": {
            "kurtosis": round(kurtosis, 4),
            "skewness": round(skewness, 4),
            "jarque_bera_pvalue": round(jb_pvalue, 4),
            "n_observations": n,
        },
    }


def _norm_ppf(p: float) -> float:
    """Approximate inverse normal CDF (Beasley-Springer-Moro algorithm)."""
    if p <= 0:
        return -8.0
    if p >= 1:
        return 8.0
    a = [
        -3.969683028665376e01, 2.209460984245205e02,
        -2.759285104469687e02, 1.383577518672690e02,
        -3.066479806614716e01, 2.506628277459239e00,
    ]
    b = [
        -5.447609879822406e01, 1.615858368580409e02,
        -1.556989798598866e02, 6.680131188771972e01,
        -1.328068155288572e01,
    ]
    c = [
        -7.784894002430293e-03, -3.223964580411365e-01,
        -2.400758277161838e00, -2.549732539343734e00,
        4.374664141464968e00, 2.938163982698783e00,
    ]
    d = [
        7.784695709041462e-03, 3.224671290700398e-01,
        2.445134137142996e00, 3.754408661907416e00,
    ]

    p_low = 0.02425
    p_high = 1 - p_low

    if p < p_low:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p <= p_high:
        q = p - 0.5
        r = q * q
        return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
               (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
    q = math.sqrt(-2 * math.log(1 - p))
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)


def _compute_skewness(
    values: list[float], mean: float, std: float, n: int,
) -> float:
    """Compute sample skewness."""
    if n < 3 or std == 0:
        return 0.0
    m3 = sum((v - mean) ** 3 for v in values) / n
    return m3 / (std ** 3)


def _compute_kurtosis(
    values: list[float], mean: float, std: float, n: int,
) -> float:
    """Compute excess kurtosis (Fisher definition, normal=0)."""
    if n < 4 or std == 0:
        return 0.0
    m4 = sum((v - mean) ** 4 for v in values) / n
    return m4 / (std ** 4) - 3.0


def _jarque_bera_pvalue(skew: float, kurt: float, n: int) -> float:
    """Approximate Jarque-Bera test p-value using chi-squared(2) survival."""
    if n < 8:
        return 1.0
    jb = n / 6 * (skew ** 2 + kurt ** 2 / 4)
    return round(min(1.0, math.exp(-jb / 2)), 4)
