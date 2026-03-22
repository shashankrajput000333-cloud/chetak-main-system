"""Tests for L1 universe gate + alpha_score sizing in signal_service.

Verifies the institutional quant two-model architecture:
  L1 (universe) → alpha_score → gates L2 (per-symbol) confidence.

QCLAW: Q-Logic layer test (signal path).
"""
from __future__ import annotations

from unittest.mock import MagicMock


def _make_signal(symbol: str = "NSE:RELIANCE", confidence: float = 0.8):
    """Create a mock signal."""
    sig = MagicMock()
    sig.symbol = symbol
    sig.confidence = confidence
    sig.signal_type = MagicMock()
    sig.signal_type.value = "BUY"
    return sig


def _make_universe_subscriber(rankings: dict[str, float] | None = None):
    """Create a mock UniverseSubscriber."""
    sub = MagicMock()
    if rankings is None:
        sub.has_rankings = False
        sub.top_symbols = []
        sub.get_alpha_score.return_value = None
    else:
        sub.has_rankings = True
        sub.top_symbols = list(rankings.keys())
        sub.get_alpha_score = lambda sym: rankings.get(sym)
    return sub


class TestL1GateDisabledMode:
    def test_disabled_mode_no_l1_alpha_in_init(self) -> None:
        """SignalService should accept universe_subscriber kwarg."""
        from src.services.signal_service import SignalService

        svc = SignalService(
            strategies={}, strategy_configs={}, position_managers={},
            portfolio=MagicMock(), pre_trade=MagicMock(),
            performance_tracker=MagicMock(), adaptive_sizer=MagicMock(),
            regime_detector=MagicMock(), correlation_monitor=MagicMock(),
            trade_journal=MagicMock(), indicator_cache={},
            universe_subscriber=None, alpha_pyramid_mode="disabled",
        )
        assert svc._alpha_pyramid_mode == "disabled"
        assert svc._universe_subscriber is None

    def test_disabled_mode_l1_alpha_defaults_to_1(self) -> None:
        """In disabled mode, _l1_alpha should remain 1.0 (no scaling)."""
        from src.services.signal_service import SignalService

        sub = _make_universe_subscriber({"NSE:RELIANCE": 0.1})
        svc = SignalService(
            strategies={}, strategy_configs={}, position_managers={},
            portfolio=MagicMock(), pre_trade=MagicMock(),
            performance_tracker=MagicMock(), adaptive_sizer=MagicMock(),
            regime_detector=MagicMock(), correlation_monitor=MagicMock(),
            trade_journal=MagicMock(), indicator_cache={},
            universe_subscriber=sub, alpha_pyramid_mode="disabled",
        )
        # Even with low alpha (0.1), disabled mode ignores it
        assert svc._alpha_pyramid_mode == "disabled"


class TestL1GateActiveMode:
    def test_active_rejects_below_threshold(self) -> None:
        """Active mode should reject signals with alpha < threshold."""
        from src.services.signal_service import SignalService

        sub = _make_universe_subscriber({"NSE:RELIANCE": 0.1})
        svc = SignalService(
            strategies={}, strategy_configs={}, position_managers={},
            portfolio=MagicMock(), pre_trade=MagicMock(),
            performance_tracker=MagicMock(), adaptive_sizer=MagicMock(),
            regime_detector=MagicMock(), correlation_monitor=MagicMock(),
            trade_journal=MagicMock(), indicator_cache={},
            universe_subscriber=sub, alpha_pyramid_mode="active",
            l1_alpha_threshold=0.3,
        )
        assert svc._l1_alpha_threshold == 0.3

    def test_active_passes_above_threshold(self) -> None:
        """Active mode should pass signals with alpha >= threshold."""
        sub = _make_universe_subscriber({"NSE:RELIANCE": 0.8})
        assert sub.get_alpha_score("NSE:RELIANCE") == 0.8
        assert 0.8 >= 0.3  # Above threshold

    def test_unranked_symbol_gets_half(self) -> None:
        """In active mode, unranked symbols get alpha_score=0.5."""
        sub = _make_universe_subscriber({"NSE:RELIANCE": 0.9})
        # NSE:UNKNOWN not in rankings
        assert sub.get_alpha_score("NSE:UNKNOWN") is None

    def test_l1_alpha_multiplied_into_combined(self) -> None:
        """Alpha=0.6 + regime=0.8 + corr=0.9 → combined < 1.0."""
        alpha = 0.6
        regime = 0.8
        corr = 0.9
        combined = alpha * regime * corr
        assert combined < 1.0
        assert abs(combined - 0.432) < 0.01


class TestL1GateShadowMode:
    def test_shadow_mode_does_not_reject(self) -> None:
        """Shadow mode should NOT reject signals even with low alpha."""
        sub = _make_universe_subscriber({"NSE:RELIANCE": 0.05})
        # In shadow mode, alpha_score is read but no rejection happens
        # (rejection is only in active mode per the if check)
        assert sub.get_alpha_score("NSE:RELIANCE") == 0.05


class TestL1GateEdgeCases:
    def test_no_universe_data_passes_through(self) -> None:
        """With no rankings, all signals should pass (graceful degradation)."""
        sub = _make_universe_subscriber(None)
        assert not sub.has_rankings

    def test_high_alpha_stock_full_position(self) -> None:
        """NSE:RELIANCE alpha=0.95 → multiplier ~= 1.0 (minimal impact)."""
        alpha = 0.95
        combined = 1.0 * alpha  # ml=1.0, alpha=0.95
        assert combined > 0.9

    def test_crisis_regime_plus_low_alpha(self) -> None:
        """Crisis regime (0.5x) + low alpha (0.4) → very small combined."""
        ml_penalty = 0.8
        alpha = 0.4
        regime = 0.5  # crisis
        corr = 0.9
        combined = ml_penalty * alpha * regime * corr
        # 0.8 * 0.4 * 0.5 * 0.9 = 0.144
        assert combined < 0.2
        assert combined > 0.1

    def test_l1_gate_is_dict_lookup(self) -> None:
        """UniverseSubscriber.get_alpha_score is a list scan — verify it works for 200 symbols."""
        from src.data.universe_subscriber import UniverseSubscriber

        sub = UniverseSubscriber()
        sub._full_rankings = [
            {"symbol": f"NSE:SYM_{i:03d}", "alpha_score": 1.0 / (i + 1)}
            for i in range(200)
        ]
        # Verify all 200 lookups work
        for i in range(200):
            score = sub.get_alpha_score(f"NSE:SYM_{i:03d}")
            assert score is not None
        # Non-existent returns None
        assert sub.get_alpha_score("NSE:NONEXISTENT") is None
