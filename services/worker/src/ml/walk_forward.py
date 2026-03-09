"""Walk-forward validation engine for honest out-of-sample evaluation.

Generates rolling train/test windows with a 1-day gap to prevent leakage.
Pure Q-Logic — no infrastructure imports.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from statistics import mean


@dataclass(frozen=True, slots=True)
class WalkForwardConfig:
    """Configuration for walk-forward window generation."""

    train_window_days: int = 120
    test_window_days: int = 20
    step_days: int = 20
    min_train_samples: int = 1000
    min_aggregate_sharpe: float = 0.3


def generate_windows(
    start: dt.date,
    end: dt.date,
    config: WalkForwardConfig,
) -> list[dict[str, dt.date]]:
    """Generate rolling train/test windows.

    Each window has train_start..train_end then a 1-day gap before
    test_start..test_end.  Windows advance by *step_days*.

    Returns a list of dicts with keys:
        train_start, train_end, test_start, test_end
    """
    windows: list[dict[str, dt.date]] = []
    train_start = start

    while True:
        train_end = train_start + dt.timedelta(days=config.train_window_days - 1)
        test_start = train_end + dt.timedelta(days=1)  # 1-day gap
        test_end = test_start + dt.timedelta(days=config.test_window_days - 1)

        if test_end > end:
            break

        windows.append(
            {
                "train_start": train_start,
                "train_end": train_end,
                "test_start": test_start,
                "test_end": test_end,
            }
        )

        train_start += dt.timedelta(days=config.step_days)

    return windows


def is_viable(
    window_sharpes: list[float],
    min_aggregate_sharpe: float = 0.3,
    max_bad_window_sharpe: float = -0.5,
) -> bool:
    """Check whether walk-forward results are viable for deployment.

    Viable when:
    - aggregate (mean) Sharpe >= *min_aggregate_sharpe*
    - no single window Sharpe < *max_bad_window_sharpe*
    """
    if not window_sharpes:
        return False
    avg = mean(window_sharpes)
    if avg < min_aggregate_sharpe:
        return False
    if any(s < max_bad_window_sharpe for s in window_sharpes):
        return False
    return True


def aggregate_sharpe(window_sharpes: list[float]) -> float:
    """Return the mean Sharpe ratio across walk-forward windows."""
    if not window_sharpes:
        return 0.0
    return mean(window_sharpes)
