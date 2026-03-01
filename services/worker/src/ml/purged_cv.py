"""Purged time-series cross-validation (De Prado).

Prevents information leakage in time-series ML by:
1. **Purging** — removing training samples near test-fold boundaries
2. **Embargo** — enforcing a gap after each test fold before training resumes

Pure numpy — Q-Logic layer, no infrastructure imports.

Reference: Advances in Financial Machine Learning, Chapter 7 (De Prado, 2018).
"""
from __future__ import annotations

from collections.abc import Generator

import numpy as np

__all__ = ["PurgedTimeSeriesCV"]


class PurgedTimeSeriesCV:
    """K-fold cross-validator with purge and embargo for time-series data.

    Each fold is a contiguous chronological chunk.  Training uses all
    non-test indices minus those removed by purge and embargo windows.

    Parameters
    ----------
    n_splits:
        Number of folds (default 5).
    purge_pct:
        Fraction of total samples to remove before and after each test
        fold boundary (default 0.01).
    embargo_pct:
        Fraction of total samples to exclude as a gap after each test
        fold before training resumes (default 0.01).
    """

    def __init__(
        self,
        n_splits: int = 5,
        purge_pct: float = 0.01,
        embargo_pct: float = 0.01,
    ) -> None:
        if n_splits < 2:
            msg = "n_splits must be >= 2"
            raise ValueError(msg)
        if not 0.0 <= purge_pct < 0.5:
            msg = "purge_pct must be in [0, 0.5)"
            raise ValueError(msg)
        if not 0.0 <= embargo_pct < 0.5:
            msg = "embargo_pct must be in [0, 0.5)"
            raise ValueError(msg)

        self.n_splits = n_splits
        self.purge_pct = purge_pct
        self.embargo_pct = embargo_pct

    def split(
        self,
        X: np.ndarray,
        y: np.ndarray | None = None,
        groups: np.ndarray | None = None,
    ) -> Generator[tuple[np.ndarray, np.ndarray], None, None]:
        """Generate train/test index pairs with purge and embargo.

        Parameters
        ----------
        X:
            Feature matrix of shape (n_samples, n_features).  Only
            ``n_samples`` (first dimension) is used.
        y:
            Ignored.  Present for API compatibility.
        groups:
            Ignored.  Present for API compatibility.

        Yields
        ------
        train_indices, test_indices:
            Numpy arrays of integer indices into *X*.
        """
        n_samples = X.shape[0]
        indices = np.arange(n_samples)

        purge_size = int(self.purge_pct * n_samples)
        embargo_size = int(self.embargo_pct * n_samples)

        # Split indices into n_splits contiguous folds
        fold_sizes = np.full(self.n_splits, n_samples // self.n_splits, dtype=int)
        fold_sizes[: n_samples % self.n_splits] += 1
        fold_boundaries: list[tuple[int, int]] = []
        current = 0
        for size in fold_sizes:
            fold_boundaries.append((current, current + size))
            current += size

        for test_start, test_end in fold_boundaries:
            test_idx = indices[test_start:test_end]

            # Build exclusion zone: test + purge before + purge after + embargo after
            exclude_start = max(0, test_start - purge_size)
            exclude_end = min(n_samples, test_end + max(purge_size, embargo_size))

            # Training = all indices NOT in exclusion zone
            train_mask = np.ones(n_samples, dtype=bool)
            train_mask[exclude_start:exclude_end] = False
            train_idx = indices[train_mask]

            yield train_idx, test_idx
