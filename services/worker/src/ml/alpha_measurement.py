"""Alpha measurement framework — walk-forward layer comparison.

Runs 4 configurations of the ML pipeline in walk-forward mode and
compares Sharpe ratios + DSR across pyramid layers:
  1. Baseline (42 features, per-symbol)
  2. + Multi-TF (82 features)
  3. + Cross-sectional (universe model)
  4. + Alt data + order flow (full pyramid)

Produces a report (not hard CI assertions per Review Amendment #8).
CI only checks for severe regressions (delta < -0.2 Sharpe).

QCLAW: Q-Logic layer — pure math.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date

import numpy as np

from .deflated_sharpe import deflated_sharpe_ratio, sharpe_ratio
from .feature_stability import compute_feature_stability

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LayerResult:
    """Result of evaluating one pyramid layer."""

    name: str
    feature_count: int
    sharpe: float
    dsr: float
    n_trades: int = 0
    win_rate: float = 0.0
    max_drawdown: float = 0.0


@dataclass(frozen=True, slots=True)
class AlphaReport:
    """Full alpha pyramid comparison report."""

    date: str
    layers: list[LayerResult] = field(default_factory=list)
    feature_stability: float = 0.0
    n_trials: int = 4
    regression_detected: bool = False
    regression_details: str = ""


def run_alpha_comparison(
    layer_returns: dict[str, np.ndarray],
    feature_counts: dict[str, int],
    shap_history: list[dict[str, float]] | None = None,
    n_trials: int = 4,
    risk_free_daily: float = 0.07 / 252,
) -> AlphaReport:
    """Run alpha comparison across pyramid layers.

    Parameters
    ----------
    layer_returns:
        {layer_name: daily_returns_array} for each layer.
    feature_counts:
        {layer_name: number_of_features} for each layer.
    shap_history:
        Optional SHAP importance history for stability measurement.
    n_trials:
        Number of configurations tested (for DSR deflation).
    risk_free_daily:
        Daily risk-free rate (default: 7% / 252).

    Returns
    -------
    AlphaReport with per-layer metrics and regression detection.
    """
    layers: list[LayerResult] = []

    for name in ["baseline", "multi_tf", "cross_sectional", "full_pyramid"]:
        returns = layer_returns.get(name)
        if returns is None or len(returns) < 30:
            layers.append(LayerResult(
                name=name,
                feature_count=feature_counts.get(name, 0),
                sharpe=0.0,
                dsr=0.0,
            ))
            continue

        sr = sharpe_ratio(returns, risk_free=risk_free_daily)
        dsr = deflated_sharpe_ratio(returns, n_trials=n_trials, risk_free=risk_free_daily)

        # Trade-level metrics
        n_trades = int(np.sum(returns != 0))
        wins = int(np.sum(returns > 0))
        win_rate = wins / max(n_trades, 1)

        # Max drawdown
        cum = np.cumsum(returns)
        running_max = np.maximum.accumulate(cum)
        dd = running_max - cum
        max_dd = float(np.max(dd)) if len(dd) > 0 else 0.0

        layers.append(LayerResult(
            name=name,
            feature_count=feature_counts.get(name, 0),
            sharpe=sr,
            dsr=dsr,
            n_trades=n_trades,
            win_rate=win_rate,
            max_drawdown=max_dd,
        ))

    # Check for regressions (delta < -0.2 between consecutive layers)
    regression = False
    regression_msg = ""
    for i in range(1, len(layers)):
        delta = layers[i].sharpe - layers[i - 1].sharpe
        if delta < -0.2:
            regression = True
            regression_msg += (
                f"Layer '{layers[i].name}' regressed by {delta:.4f} "
                f"vs '{layers[i - 1].name}'. "
            )

    # Feature stability
    stability = 1.0
    if shap_history and len(shap_history) >= 2:
        stability = compute_feature_stability(shap_history)

    return AlphaReport(
        date=date.today().isoformat(),
        layers=layers,
        feature_stability=stability,
        n_trials=n_trials,
        regression_detected=regression,
        regression_details=regression_msg,
    )


def generate_alpha_report_text(report: AlphaReport) -> str:
    """Generate human-readable markdown report."""
    lines = [
        f"# Alpha Pyramid Report — {report.date}",
        "",
        f"**Trials tested:** {report.n_trials}",
        f"**Feature stability:** {report.feature_stability:.3f}",
        "",
        "| Layer | Features | Sharpe | DSR | Trades | Win Rate | Max DD |",
        "|-------|----------|--------|-----|--------|----------|--------|",
    ]
    for layer in report.layers:
        lines.append(
            f"| {layer.name} | {layer.feature_count} | "
            f"{layer.sharpe:.4f} | {layer.dsr:.4f} | "
            f"{layer.n_trades} | {layer.win_rate:.1%} | "
            f"{layer.max_drawdown:.4f} |"
        )

    if report.regression_detected:
        lines.extend(["", f"**REGRESSION DETECTED:** {report.regression_details}"])
    else:
        lines.extend(["", "No severe regressions detected."])

    return "\n".join(lines)
