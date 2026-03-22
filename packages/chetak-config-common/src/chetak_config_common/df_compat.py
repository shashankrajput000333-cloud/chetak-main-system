"""DataFrame compatibility utilities for timestamp handling.

Provides helpers for pandas merge_asof / join operations that fail when
mixing tz-aware and tz-naive datetime columns.

pandas is imported lazily inside function bodies -- this module has zero
import-time dependencies beyond stdlib.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pandas as pd


def ensure_tz_naive(df: pd.DataFrame, *cols: str) -> pd.DataFrame:
    """Strip timezone from timestamp columns for merge_asof/joins.

    Handles three input types per column:
    - **epoch-ms ints**: converted to tz-naive datetime via ``pd.to_datetime(unit="ms")``
    - **tz-aware datetimes**: converted to UTC then stripped (``tz_convert("UTC").tz_localize(None)``)
    - **ISO strings**: parsed then stripped

    Returns a **copy** -- never mutates the input DataFrame.

    Parameters
    ----------
    df : pd.DataFrame
        Input DataFrame (not modified).
    *cols : str
        Column names to normalize. Columns not present in *df* are silently skipped.

    Returns
    -------
    pd.DataFrame
        Copy with specified columns as tz-naive datetime64[ns].
    """
    import pandas as pd  # noqa: PLC0415 — lazy import, pandas is optional

    out = df.copy()
    for col in cols:
        if col not in out.columns:
            continue

        series = out[col]

        # Already datetime dtype -- handle tz-aware vs tz-naive
        if pd.api.types.is_datetime64_any_dtype(series):
            if hasattr(series.dt, "tz") and series.dt.tz is not None:
                out[col] = series.dt.tz_convert("UTC").dt.tz_localize(None)
            # else: already tz-naive, nothing to do
            continue

        # Integer dtype -- assume epoch-ms
        if pd.api.types.is_integer_dtype(series):
            out[col] = pd.to_datetime(series, unit="ms", utc=True).dt.tz_localize(None)
            continue

        # String/object dtype -- try ISO parse
        if pd.api.types.is_string_dtype(series) or pd.api.types.is_object_dtype(series):
            parsed = pd.to_datetime(series, utc=True, errors="coerce")
            out[col] = parsed.dt.tz_localize(None)
            continue

    return out
