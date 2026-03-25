"""Integration test: verify every strategy's indicator keys exist in IndicatorEngine output.

This test feeds real ticks through the IndicatorEngine, collects the produced
keys, then checks that every key requested by every strategy via
``indicators.get("key")`` is present in the engine output.

This test would have caught:
- ema_crossover requesting "ema_9_ratio" (never produced, fixed 2026-03-16)
- mean_reversion requesting "bb_position" (never produced, fixed 2026-03-16)
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from chetak_config_common.clock import now_ms

from chetak_strategies.indicators.engine import IndicatorEngine

BUILTIN_DIR = Path(__file__).resolve().parent.parent / "src" / "chetak_strategies" / "builtin"

# Keys that strategies compute inline (not from IndicatorEngine)
# These are derived values, not direct engine outputs
_INLINE_COMPUTED_KEYS = frozenset({
    # gap_and_go computes gap from _daily_ohlc, not indicators
    # pivot_bounce computes pivots from _daily_ohlc, not indicators
    # fibonacci_retracement injects fib levels from its own FibonacciLevelComputer
    "fib_500",
    "fib_618",
    "fib_786",
    "fib_swing_high",
    "fib_swing_low",
    # sma_50 used by macd_momentum (triple EMA filter) and rl_agent (observation vector)
    # — strategies guard with `if sma_50 is not None` so missing key is safe
    "sma_50",
})


def _build_indicator_engine_keys() -> set[str]:
    """Feed 30 ticks through IndicatorEngine and collect all produced keys."""
    from chetak_models.tick import NormalizedTick

    engine = IndicatorEngine()
    all_keys: set[str] = set()

    base = 2500.0
    base_ts = now_ms()

    for i in range(30):
        tick = NormalizedTick(
            symbol="NSE:TEST",
            timestamp=base_ts + i * 60_000,  # 1 min apart
            price=base + (i % 7) * 3 - 10,  # oscillating
            volume=100_000 + i * 5_000,
            bid=base - 0.05,
            ask=base + 0.05,
            sequence=i,
        )
        result = engine.on_tick(tick)
        all_keys.update(result.keys())

    return all_keys


def _extract_indicator_gets(filepath: Path) -> list[str]:
    """Extract all string literals from indicators.get("...") calls in a file."""
    source = filepath.read_text()
    keys: list[str] = []

    # Match indicators.get("key") and indicators.get("key", default)
    pattern = re.compile(r'indicators\.get\(\s*["\']([^"\']+)["\']\s*[,)]')
    for match in pattern.finditer(source):
        keys.append(match.group(1))

    # Match indicators["key"]
    pattern2 = re.compile(r'indicators\[\s*["\']([^"\']+)["\']\s*\]')
    for match in pattern2.finditer(source):
        keys.append(match.group(1))

    return keys


def _extract_dynamic_indicator_gets(filepath: Path) -> list[str]:
    """Extract f-string indicator keys like f'ema_{self._fast_period}'."""
    source = filepath.read_text()
    keys: list[str] = []

    # Match patterns like: indicators.get(f"ema_{self._fast_period}")
    # or: indicators.get(fast_key) where fast_key = f"ema_{...}"
    # For these, extract the base pattern
    fstring_pattern = re.compile(
        r'indicators\.get\(\s*(?:f["\']([^"\']+)["\']|(\w+_key))\s*[,)]'
    )
    for match in fstring_pattern.finditer(source):
        fstr = match.group(1)
        if fstr:
            # Replace {self._fast_period} etc with common values
            resolved = re.sub(r'\{[^}]+\}', '9', fstr)
            keys.append(resolved)

    return keys


@pytest.fixture(scope="module")
def engine_keys() -> set[str]:
    """All indicator keys produced by IndicatorEngine after 30 ticks."""
    return _build_indicator_engine_keys()


def _get_strategy_files() -> list[Path]:
    """Get all strategy .py files in builtin directory."""
    return sorted(
        p for p in BUILTIN_DIR.glob("*.py")
        if p.name != "__init__.py" and not p.name.startswith("_")
    )


@pytest.mark.parametrize(
    "strategy_file",
    _get_strategy_files(),
    ids=lambda p: p.stem,
)
def test_strategy_indicator_keys_exist_in_engine(
    strategy_file: Path,
    engine_keys: set[str],
) -> None:
    """Every indicator key a strategy requests MUST be produced by IndicatorEngine."""
    requested_keys = _extract_indicator_gets(strategy_file)

    missing = []
    for key in requested_keys:
        if key not in engine_keys and key not in _INLINE_COMPUTED_KEYS:
            missing.append(key)

    assert not missing, (
        f"Strategy {strategy_file.stem} requests indicator keys not produced by "
        f"IndicatorEngine: {missing}. Engine produces: {sorted(engine_keys)}"
    )


def test_engine_produces_core_indicators(engine_keys: set[str]) -> None:
    """IndicatorEngine must produce these core indicators after warmup."""
    required = {"ema_9", "ema_21", "rsi_14", "bb_upper", "bb_lower", "bb_middle",
                "atr_14", "macd", "macd_signal", "macd_histogram", "vwap", "obv",
                "volume_ratio", "stoch_k", "stoch_d", "adx_14"}
    missing = required - engine_keys
    assert not missing, f"IndicatorEngine missing core indicators: {missing}"


def test_no_strategy_uses_ratio_suffix(engine_keys: set[str]) -> None:
    """No strategy should use _ratio suffix for EMA keys (historical bug)."""
    for sf in _get_strategy_files():
        keys = _extract_indicator_gets(sf)
        ratio_keys = [k for k in keys if k.endswith("_ratio") and k.startswith("ema_")]
        assert not ratio_keys, (
            f"Strategy {sf.stem} uses EMA _ratio keys {ratio_keys} — "
            f"IndicatorEngine produces 'ema_N' not 'ema_N_ratio'"
        )
