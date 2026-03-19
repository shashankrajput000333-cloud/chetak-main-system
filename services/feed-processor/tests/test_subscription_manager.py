"""Tests for subscription manager (L1 → scout tick subscriptions).

QCLAW: Q-Adapter layer test.
"""
from __future__ import annotations

from src.subscription_manager import SubscriptionManager


def test_compute_diff_new_symbols() -> None:
    """Should subscribe new symbols not in current set."""
    mgr = SubscriptionManager(current={"A", "B"})
    to_sub, to_unsub = mgr.compute_diff({"B", "C", "D"})
    assert to_sub == {"C", "D"}
    assert to_unsub == {"A"}


def test_never_drops_open_positions() -> None:
    """Symbols with open positions stay subscribed even if removed from top 20."""
    mgr = SubscriptionManager(current={"SYM_A", "SYM_B", "SYM_C"})
    new_top20 = {"SYM_B", "SYM_D"}
    open_positions = {"SYM_A"}

    to_sub, to_unsub = mgr.compute_diff(new_top20, open_positions)
    assert "SYM_D" in to_sub
    assert "SYM_A" not in to_unsub  # Protected
    assert "SYM_C" in to_unsub  # No position, not in top 20


def test_apply_diff() -> None:
    mgr = SubscriptionManager(current={"A", "B"})
    mgr.apply_diff(to_subscribe={"C"}, to_unsubscribe={"A"})
    assert mgr.current_subscriptions == {"B", "C"}


def test_no_changes_when_same() -> None:
    mgr = SubscriptionManager(current={"A", "B"})
    to_sub, to_unsub = mgr.compute_diff({"A", "B"})
    assert to_sub == set()
    assert to_unsub == set()


def test_empty_initial() -> None:
    mgr = SubscriptionManager()
    to_sub, to_unsub = mgr.compute_diff({"A", "B"})
    assert to_sub == {"A", "B"}
    assert to_unsub == set()
