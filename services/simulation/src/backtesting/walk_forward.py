"""Walk-forward optimization for strategy backtesting."""
from __future__ import annotations
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

@dataclass(slots=True)
class WalkForwardWindow:
    train_start: int
    train_end: int
    test_start: int
    test_end: int
    best_params: dict = field(default_factory=dict)
    test_return: float = 0.0

class WalkForwardOptimizer:
    """Run walk-forward optimization on strategy parameters.
    
    Splits data into train/test windows, optimizes parameters on training
    data, and evaluates on test data.
    """
    
    def __init__(self, train_pct: float = 0.7, n_windows: int = 5):
        self._train_pct = train_pct
        self._n_windows = n_windows
    
    def create_windows(self, start_ts: int, end_ts: int) -> list[WalkForwardWindow]:
        """Create train/test windows for the given time range."""
        total = end_ts - start_ts
        window_size = total // self._n_windows
        windows = []
        for i in range(self._n_windows):
            w_start = start_ts + i * window_size
            w_end = w_start + window_size
            train_end = w_start + int(window_size * self._train_pct)
            windows.append(WalkForwardWindow(
                train_start=w_start, train_end=train_end,
                test_start=train_end, test_end=w_end,
            ))
        return windows
