"""Backtest HTML report generator.

Produces a self-contained HTML report with:
- Key performance metrics (Sharpe, Sortino, Calmar, max DD, etc.)
- Inline SVG equity curve and drawdown chart
- Trade log table
- Configuration summary

No external JS/CSS dependencies -- single-file output.
"""
from __future__ import annotations

import html
import math
from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .engine import BacktestResult, Trade


def generate_report(result: BacktestResult) -> str:
    """Generate a self-contained HTML backtest report."""
    cfg = result.config
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    metrics_html = _metrics_section(result)
    equity_svg = _equity_svg(result.equity_curve, width=820, height=260)
    dd_svg = _drawdown_svg(result.drawdown_curve, width=820, height=160)
    trades_html = _trades_table(result.trades)
    config_html = _config_section(cfg)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Backtest Report -- {html.escape(cfg.strategy_name)}</title>
<style>
  *, *::before, *::after {{ box-sizing: border-box; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
         margin: 0; padding: 24px; background: #fafafa; color: #1a1a1a; }}
  h1 {{ margin: 0 0 4px; font-size: 22px; }}
  .sub {{ color: #666; font-size: 13px; margin-bottom: 20px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
           gap: 12px; margin-bottom: 24px; }}
  .card {{ background: #fff; border: 1px solid #e0e0e0; border-radius: 8px;
           padding: 14px 16px; }}
  .card .label {{ font-size: 11px; text-transform: uppercase; color: #888;
                  letter-spacing: 0.5px; }}
  .card .value {{ font-size: 22px; font-weight: 600; margin-top: 4px; }}
  .positive {{ color: #16a34a; }}
  .negative {{ color: #dc2626; }}
  section {{ margin-bottom: 28px; }}
  section h2 {{ font-size: 16px; margin: 0 0 10px; border-bottom: 1px solid #e0e0e0;
                padding-bottom: 6px; }}
  svg {{ display: block; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th {{ background: #f5f5f5; text-align: left; padding: 8px 10px; font-weight: 600;
       border-bottom: 2px solid #ddd; }}
  td {{ padding: 6px 10px; border-bottom: 1px solid #eee; }}
  tr:hover td {{ background: #f9f9f9; }}
  .cfg-table td:first-child {{ font-weight: 600; width: 200px; }}
  .footer {{ text-align: center; color: #aaa; font-size: 11px; margin-top: 32px; }}
</style>
</head>
<body>
<h1>Backtest Report: {html.escape(cfg.strategy_name)}</h1>
<div class="sub">{html.escape(', '.join(cfg.symbols))} &middot;
{html.escape(cfg.start_date or '?')} to {html.escape(cfg.end_date or '?')} &middot;
Generated {now}</div>

{metrics_html}

<section>
<h2>Equity Curve</h2>
{equity_svg}
</section>

<section>
<h2>Drawdown (%)</h2>
{dd_svg}
</section>

<section>
<h2>Trade Log ({result.total_trades} trades)</h2>
{trades_html}
</section>

{config_html}

<div class="footer">Chetak Trading Platform &middot; Backtest engine v2.0 &middot; elapsed {result.elapsed_ms:.0f} ms</div>
</body>
</html>"""


# ---------------------------------------------------------------------------
# Sections
# ---------------------------------------------------------------------------

def _metrics_section(r: BacktestResult) -> str:
    """Render the key-metrics card grid."""
    pnl_cls = "positive" if r.total_pnl >= 0 else "negative"
    cards = [
        ("Total P&L", f"Rs.{r.total_pnl:,.2f}", pnl_cls),
        ("Trades", str(r.total_trades), ""),
        ("Win Rate", f"{r.win_rate:.1f}%", "positive" if r.win_rate >= 50 else "negative"),
        ("Sharpe", f"{r.sharpe_ratio:.3f}", "positive" if r.sharpe_ratio > 0 else "negative"),
        ("Sortino", f"{r.sortino_ratio:.3f}", "positive" if r.sortino_ratio > 0 else "negative"),
        ("Calmar", f"{r.calmar_ratio:.3f}", "positive" if r.calmar_ratio > 0 else "negative"),
        ("Max Drawdown", f"{r.max_drawdown:.2f}%", "negative" if r.max_drawdown > 5 else ""),
        ("DD Duration", f"{r.max_drawdown_duration_days} bars", ""),
        ("Profit Factor", f"{r.profit_factor:.2f}", "positive" if r.profit_factor > 1 else "negative"),
        ("Avg Win", f"Rs.{r.avg_win:,.2f}", "positive"),
        ("Avg Loss", f"Rs.{r.avg_loss:,.2f}", "negative"),
        ("Avg Hold", f"{r.avg_hold_bars:.1f} bars", ""),
        ("Commission", f"Rs.{r.total_commission:,.2f}", ""),
        ("Slippage", f"Rs.{r.total_slippage:,.2f}", ""),
    ]
    items = "\n".join(
        f'<div class="card"><div class="label">{lbl}</div>'
        f'<div class="value {cls}">{val}</div></div>'
        for lbl, val, cls in cards
    )
    return f'<div class="grid">{items}</div>'


def _config_section(cfg) -> str:
    """Render backtest configuration as a table."""
    rows = [
        ("Strategy", cfg.strategy_name),
        ("Symbols", ", ".join(cfg.symbols)),
        ("Period", f"{cfg.start_date} to {cfg.end_date}"),
        ("Initial Capital", f"Rs.{cfg.initial_capital:,.0f}"),
        ("Slippage", f"{cfg.slippage_bps} bps"),
        ("Max Position Size", str(cfg.max_position_size)),
        ("Allow Short", "Yes" if cfg.allow_short else "No"),
        ("Cost Model", "Indian STT/GST" if cfg.use_indian_cost_model else f"Flat {cfg.flat_commission_pct}%"),
        ("Params", str(cfg.strategy_params)),
    ]
    trs = "\n".join(
        f"<tr><td>{html.escape(k)}</td><td>{html.escape(str(v))}</td></tr>"
        for k, v in rows
    )
    return f"""<section>
<h2>Configuration</h2>
<table class="cfg-table"><tbody>{trs}</tbody></table>
</section>"""


# ---------------------------------------------------------------------------
# SVG charts
# ---------------------------------------------------------------------------

def _equity_svg(curve: list[float], width: int = 820, height: int = 260) -> str:
    """Render equity curve as inline SVG."""
    if len(curve) < 2:
        return "<p>Not enough data for equity curve.</p>"
    pad_l, pad_r, pad_t, pad_b = 70, 10, 10, 30
    w = width - pad_l - pad_r
    h = height - pad_t - pad_b

    mn, mx = min(curve), max(curve)
    rng = mx - mn or 1.0
    n = len(curve)

    def _x(i: int) -> float:
        return pad_l + i / (n - 1) * w

    def _y(v: float) -> float:
        return pad_t + h - (v - mn) / rng * h

    # Polyline points (downsample if > 2000 points)
    step = max(1, n // 2000)
    pts = " ".join(f"{_x(i):.1f},{_y(curve[i]):.1f}" for i in range(0, n, step))

    # Y-axis labels (5 ticks)
    y_labels = ""
    for i in range(5):
        val = mn + rng * i / 4
        y = _y(val)
        y_labels += (
            f'<text x="{pad_l - 6}" y="{y + 4}" text-anchor="end" '
            f'font-size="10" fill="#888">{val:,.0f}</text>'
            f'<line x1="{pad_l}" y1="{y}" x2="{pad_l + w}" y2="{y}" '
            f'stroke="#eee" stroke-width="1"/>'
        )

    return (
        f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'xmlns="http://www.w3.org/2000/svg">'
        f'<rect width="{width}" height="{height}" fill="#fff" rx="4"/>'
        f'{y_labels}'
        f'<polyline points="{pts}" fill="none" stroke="#2563eb" stroke-width="1.5"/>'
        f'</svg>'
    )


def _drawdown_svg(curve: list[float], width: int = 820, height: int = 160) -> str:
    """Render drawdown curve as filled area SVG."""
    if len(curve) < 2:
        return "<p>Not enough data for drawdown chart.</p>"
    pad_l, pad_r, pad_t, pad_b = 70, 10, 10, 30
    w = width - pad_l - pad_r
    h = height - pad_t - pad_b

    mx = max(curve) or 1.0
    n = len(curve)

    def _x(i: int) -> float:
        return pad_l + i / (n - 1) * w

    def _y(v: float) -> float:
        return pad_t + v / mx * h

    step = max(1, n // 2000)
    baseline_y = pad_t
    pts = f"{_x(0):.1f},{baseline_y:.1f} "
    pts += " ".join(f"{_x(i):.1f},{_y(curve[i]):.1f}" for i in range(0, n, step))
    pts += f" {_x(n - 1):.1f},{baseline_y:.1f}"

    # Y-axis labels
    y_labels = ""
    for i in range(4):
        val = mx * i / 3
        y = _y(val)
        y_labels += (
            f'<text x="{pad_l - 6}" y="{y + 4}" text-anchor="end" '
            f'font-size="10" fill="#888">-{val:.1f}%</text>'
            f'<line x1="{pad_l}" y1="{y}" x2="{pad_l + w}" y2="{y}" '
            f'stroke="#eee" stroke-width="1"/>'
        )

    return (
        f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'xmlns="http://www.w3.org/2000/svg">'
        f'<rect width="{width}" height="{height}" fill="#fff" rx="4"/>'
        f'{y_labels}'
        f'<polygon points="{pts}" fill="#fee2e2" stroke="#dc2626" stroke-width="1"/>'
        f'</svg>'
    )


# ---------------------------------------------------------------------------
# Trade log table
# ---------------------------------------------------------------------------

def _trades_table(trades: list[Trade]) -> str:
    """Render trades as an HTML table (max 500 rows)."""
    if not trades:
        return "<p>No trades.</p>"

    header = (
        "<thead><tr>"
        "<th>#</th><th>Symbol</th><th>Side</th><th>Qty</th>"
        "<th>Entry</th><th>Exit</th><th>Gross P&amp;L</th>"
        "<th>Comm</th><th>Net P&amp;L</th><th>Bars</th>"
        "</tr></thead>"
    )

    rows: list[str] = []
    for i, t in enumerate(trades[:500], 1):
        pnl_cls = "positive" if t.pnl >= 0 else "negative"
        entry_dt = datetime.fromtimestamp(t.entry_time / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
        exit_dt = datetime.fromtimestamp(t.exit_time / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
        rows.append(
            f"<tr>"
            f"<td>{i}</td>"
            f"<td>{html.escape(t.symbol)}</td>"
            f"<td>{html.escape(t.side)}</td>"
            f"<td>{t.quantity}</td>"
            f'<td>{entry_dt}<br><small>Rs.{t.entry_price:,.2f}</small></td>'
            f'<td>{exit_dt}<br><small>Rs.{t.exit_price:,.2f}</small></td>'
            f'<td class="{pnl_cls}">{t.gross_pnl:,.2f}</td>'
            f"<td>{t.commission:,.2f}</td>"
            f'<td class="{pnl_cls}">{t.pnl:,.2f}</td>'
            f"<td>{t.hold_bars}</td>"
            f"</tr>"
        )

    truncated = f"<p><em>Showing first 500 of {len(trades)} trades.</em></p>" if len(trades) > 500 else ""
    return f'<div style="overflow-x:auto"><table>{header}<tbody>{"".join(rows)}</tbody></table></div>{truncated}'
