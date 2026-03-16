"""Test MetaLabeler receives actual regime, not hardcoded fallback.

C4 regression: MetaLabeler used getattr(self, '_current_regime', 'low_vol')
where self was TickEvaluationService (no such attribute). Always 'low_vol'.
Fix: use local current_regime variable.
"""
from __future__ import annotations

from pathlib import Path

TICK_EVAL_PATH = Path(__file__).resolve().parents[1] / "src" / "services" / "tick_evaluation.py"


def test_metalabeler_does_not_use_self_current_regime():
    """MetaLabeler must NOT read self._current_regime (always falls back to low_vol)."""
    source = TICK_EVAL_PATH.read_text()

    # Find the evaluate() call block
    start = source.find("meta_labeler.evaluate(")
    assert start != -1, "meta_labeler.evaluate() not found"
    end = source.find(")", start + 200)  # closing paren within ~200 chars
    block = source[start:end + 1]

    assert "self._current_regime" not in block, (
        "MetaLabeler still reads self._current_regime (always 'low_vol'). "
        "Must use local current_regime variable."
    )
    assert "getattr(self" not in block, (
        "MetaLabeler still uses getattr(self, ...) fallback."
    )


def test_metalabeler_uses_current_regime_value():
    """MetaLabeler regime arg must use current_regime.value (local variable)."""
    source = TICK_EVAL_PATH.read_text()

    start = source.find("meta_labeler.evaluate(")
    assert start != -1
    # Look ahead ~300 chars for the full call
    block = source[start:start + 400]

    assert "current_regime.value" in block, (
        "MetaLabeler should use current_regime.value (local variable, not self)"
    )
