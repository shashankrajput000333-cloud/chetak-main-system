"""Yahoo Finance historical data fetcher.

Downloads daily OHLCV candles via ``yfinance`` for Nifty 200 symbols.
Converts between Chetak canonical format (``NSE:RELIANCE``) and Yahoo
Finance ticker format (``RELIANCE.NS``).

All I/O runs through ``yf.download()`` which is inherently synchronous;
callers in async contexts should run via a thread executor.
"""
from __future__ import annotations

import logging
import math
import random
import time
from datetime import date

from chetak_config_common.clock import IST

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Symbol overrides for edge cases
# ---------------------------------------------------------------------------

# Canonical tradingsymbol -> Yahoo ticker (pre-suffix).
# These tickers differ from the simple "<SYMBOL>.NS" pattern.
_YAHOO_OVERRIDES: dict[str, str] = {
    "M&M": "M%26M",
    "M&MFIN": "M%26MFIN",
    "NIFTY50": "^NSEI",
    "NIFTYBANK": "^NSEBANK",
    "NIFTY": "^NSEI",
    "BANKNIFTY": "^NSEBANK",
}

# Reverse mapping: Yahoo ticker (without .NS suffix) -> canonical tradingsymbol.
# Explicit to avoid ambiguity (both NIFTY50 and NIFTY map to ^NSEI).
_YAHOO_REVERSE: dict[str, str] = {
    "^NSEI": "NIFTY50",
    "^NSEBANK": "NIFTYBANK",
    "M%26M": "M&M",
    "M%26MFIN": "M&MFIN",
}


# ---------------------------------------------------------------------------
# Symbol conversion
# ---------------------------------------------------------------------------

def canonical_to_yahoo(symbol: str) -> str:
    """Convert Chetak canonical symbol to Yahoo Finance ticker.

    Examples::

        NSE:RELIANCE   -> RELIANCE.NS
        NSE:NIFTY50    -> ^NSEI
        NSE:NIFTYBANK  -> ^NSEBANK
        NSE:M&M        -> M%26M.NS
        RELIANCE.NS    -> RELIANCE.NS  (passthrough)
    """
    # Already in Yahoo format — passthrough
    if symbol.endswith(".NS") or symbol.startswith("^"):
        return symbol

    # Strip exchange prefix
    parts = symbol.split(":", 1)
    tradingsymbol = parts[1] if len(parts) == 2 else symbol

    # Check overrides first
    if tradingsymbol in _YAHOO_OVERRIDES:
        override = _YAHOO_OVERRIDES[tradingsymbol]
        # Index tickers (^NSEI, ^NSEBANK) don't get .NS suffix
        if override.startswith("^"):
            return override
        return f"{override}.NS"

    return f"{tradingsymbol}.NS"


def yahoo_to_canonical(ticker: str) -> str:
    """Convert Yahoo Finance ticker back to Chetak canonical format.

    Examples::

        RELIANCE.NS  -> NSE:RELIANCE
        ^NSEI        -> NSE:NIFTY50
        ^NSEBANK     -> NSE:NIFTYBANK
        M%26M.NS     -> NSE:M&M
    """
    # Index tickers
    if ticker.startswith("^"):
        if ticker in _YAHOO_REVERSE:
            return f"NSE:{_YAHOO_REVERSE[ticker]}"
        # Unknown index — strip ^ and wrap
        return f"NSE:{ticker[1:]}"

    # Strip .NS suffix
    base = ticker.removesuffix(".NS") if ticker.endswith(".NS") else ticker

    # Check reverse overrides
    if base in _YAHOO_REVERSE:
        return f"NSE:{_YAHOO_REVERSE[base]}"

    return f"NSE:{base}"


# ---------------------------------------------------------------------------
# Data fetching
# ---------------------------------------------------------------------------

def _yf_download_with_retry(
    batch: list[str],
    start_str: str,
    end_str: str,
    max_retries: int = 3,
):
    """Retry yf.download with exponential backoff + jitter."""
    import yfinance as yf

    for attempt in range(max_retries):
        try:
            df = yf.download(
                tickers=batch,
                start=start_str,
                end=end_str,
                group_by="ticker",
                auto_adjust=True,
                rounding=True,
                repair=True,
                keepna=False,
                progress=False,
            )
            if df is not None and not df.empty:
                return df
        except Exception:
            if attempt == max_retries - 1:
                raise
        wait = (2 ** attempt) + random.uniform(0, 1)
        time.sleep(wait)
    return None


def fetch_daily_ohlcv(
    symbols: list[str],
    start_date: date,
    end_date: date,
    batch_size: int = 5,
) -> dict[str, list[dict]]:
    """Download daily OHLCV data from Yahoo Finance.

    Parameters
    ----------
    symbols : list[str]
        Canonical symbols (e.g. ``["NSE:RELIANCE", "NSE:TCS"]``).
    start_date, end_date : date
        Date range (inclusive) for download.
    batch_size : int
        Number of tickers per ``yf.download()`` call. Rate-limited
        with 1.5 s sleep between batches.

    Returns
    -------
    dict[str, list[dict]]
        Mapping of canonical symbol to list of candle dicts with keys:
        ``ts`` (datetime), ``open``, ``high``, ``low``, ``close``, ``volume``.
    """
    result: dict[str, list[dict]] = {}

    # Build canonical -> yahoo mapping
    ticker_map: dict[str, str] = {}  # yahoo_ticker -> canonical
    for sym in symbols:
        yahoo_ticker = canonical_to_yahoo(sym)
        ticker_map[yahoo_ticker] = sym

    tickers = list(ticker_map.keys())
    start_str = start_date.isoformat()
    end_str = end_date.isoformat()

    for batch_idx in range(0, len(tickers), batch_size):
        batch = tickers[batch_idx:batch_idx + batch_size]

        try:
            df = _yf_download_with_retry(batch, start_str, end_str)

            if df is None or df.empty:
                logger.warning("Empty result from yf.download for batch %d", batch_idx)
                continue

            # Multi-ticker download has MultiIndex columns: (ticker, OHLCV)
            # Single-ticker download has flat columns: Open, High, Low, Close, Volume
            is_multi = len(batch) > 1 and isinstance(df.columns, __import__("pandas").MultiIndex)

            for yahoo_ticker in batch:
                canonical = ticker_map[yahoo_ticker]
                try:
                    if is_multi:
                        ticker_df = df[yahoo_ticker].dropna(how="all")
                    else:
                        ticker_df = df.dropna(how="all")

                    if ticker_df.empty:
                        logger.warning("No data for %s (%s)", canonical, yahoo_ticker)
                        continue

                    candles: list[dict] = []
                    for ts, row in ticker_df.iterrows():
                        ts_dt = ts.to_pydatetime()
                        if ts_dt.tzinfo is None:
                            ts_dt = ts_dt.replace(tzinfo=IST)

                        # yfinance 0.2.x uses uppercase, 1.x uses lowercase
                        _o = row.get("Open", row.get("open"))
                        _h = row.get("High", row.get("high"))
                        _l = row.get("Low", row.get("low"))
                        _c = row.get("Close", row.get("close"))
                        _v = row.get("Volume", row.get("volume"))

                        o = round(float(_o), 2) if _o is not None else 0.0
                        h = round(float(_h), 2) if _h is not None else 0.0
                        low = round(float(_l), 2) if _l is not None else 0.0
                        c = round(float(_c), 2) if _c is not None else 0.0
                        v = int(_v) if _v is not None and not math.isnan(_v) else 0

                        # Skip rows with zero/NaN prices
                        if o <= 0 or h <= 0 or low <= 0 or c <= 0:
                            continue

                        # OHLCV consistency: High >= Low, High >= max(O,C), Low <= min(O,C)
                        if h < low:
                            logger.warning("Skipping %s at %s: High %.2f < Low %.2f", canonical, ts_dt, h, low)
                            continue
                        if h < max(o, c) or low > min(o, c):
                            logger.warning(
                                "Skipping %s at %s: OHLCV consistency fail (H=%.2f L=%.2f O=%.2f C=%.2f)",
                                canonical, ts_dt, h, low, o, c,
                            )
                            continue

                        candles.append({
                            "ts": ts_dt,
                            "open": o,
                            "high": h,
                            "low": low,
                            "close": c,
                            "volume": v,
                        })

                    if candles:
                        result[canonical] = candles
                        logger.info(
                            "Fetched %d candles for %s (%s)",
                            len(candles), canonical, yahoo_ticker,
                        )

                        # Check for overnight gaps > 20% (possible split/bonus)
                        for i in range(1, len(candles)):
                            prev_c = candles[i - 1]["close"]
                            curr_o = candles[i]["open"]
                            if prev_c > 0:
                                gap_pct = abs(curr_o - prev_c) / prev_c
                                if gap_pct > 0.20:
                                    logger.warning(
                                        "%s at %s: %.1f%% overnight gap — possible split/bonus",
                                        canonical, candles[i]["ts"], gap_pct * 100,
                                    )

                except Exception:
                    logger.exception("Error processing %s (%s)", canonical, yahoo_ticker)

        except Exception:
            logger.exception("yf.download failed for batch starting at %d", batch_idx)

        # Rate limit between batches (3s + jitter for 10-symbol batches)
        if batch_idx + batch_size < len(tickers):
            time.sleep(3.0 + random.uniform(0, 1))

    return result
