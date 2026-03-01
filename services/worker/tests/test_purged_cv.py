"""Tests for PurgedTimeSeriesCV -- De Prado's purged K-fold."""
from __future__ import annotations

import numpy as np

from src.ml.purged_cv import PurgedTimeSeriesCV


class TestPurgedCV:
    def test_correct_number_of_folds(self) -> None:
        cv = PurgedTimeSeriesCV(n_splits=5, purge_pct=0.01, embargo_pct=0.01)
        X = np.random.rand(1000, 10)
        splits = list(cv.split(X))
        assert len(splits) == 5

    def test_no_overlap_between_train_and_test(self) -> None:
        cv = PurgedTimeSeriesCV(n_splits=3, purge_pct=0.02, embargo_pct=0.02)
        X = np.random.rand(500, 10)
        for train_idx, test_idx in cv.split(X):
            overlap = set(train_idx) & set(test_idx)
            assert len(overlap) == 0, f"Train/test overlap: {overlap}"

    def test_purge_removes_boundary_samples(self) -> None:
        """Purge should remove samples adjacent to test fold from training."""
        cv = PurgedTimeSeriesCV(n_splits=3, purge_pct=0.05, embargo_pct=0.0)
        X = np.random.rand(200, 10)
        for train_idx, test_idx in cv.split(X):
            test_min = test_idx.min()
            purge_size = int(0.05 * len(X))
            # No training sample should be within purge_size of test boundaries
            for t in train_idx:
                if t < test_min:
                    assert t < test_min - purge_size or t < purge_size

    def test_embargo_gap_after_test(self) -> None:
        """Embargo should create a gap between test end and training start."""
        cv = PurgedTimeSeriesCV(n_splits=3, purge_pct=0.0, embargo_pct=0.05)
        X = np.random.rand(200, 10)
        for train_idx, test_idx in cv.split(X):
            test_max = test_idx.max()
            embargo_size = int(0.05 * len(X))
            post_test_train = [t for t in train_idx if t > test_max]
            if post_test_train:
                assert min(post_test_train) > test_max + embargo_size

    def test_all_samples_used_in_test(self) -> None:
        cv = PurgedTimeSeriesCV(n_splits=5, purge_pct=0.01, embargo_pct=0.01)
        X = np.random.rand(500, 10)
        all_test = set()
        for _, test_idx in cv.split(X):
            all_test.update(test_idx)
        # Most samples should appear in test at least once
        assert len(all_test) > 400
