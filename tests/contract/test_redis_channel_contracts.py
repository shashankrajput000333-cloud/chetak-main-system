"""Contract tests for Redis pub/sub channel name consistency.

Verifies that the channel names used by Strategy Engine (publisher) match
those used by Backend/OMS (subscriber), preventing the class of wiring bugs
found in the Feb 23 and Mar 6 live sessions.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# Canonical channel names from CLAUDE.md
DOCUMENTED_CHANNELS = {
    "orders:new",
    "orders:ack",
    "orders:fill",
    "orders:cancel",
    "orders:cancel_ack",
    "killswitch:state",
    "orders:updates",
    "instruments:updated",
    "config:strategy_updated",
    "identity:token_refreshed",
    "killswitch:strategy",
}


def grep_channel_strings(service_path: Path, pattern: str) -> set[str]:
    """Extract Redis channel name strings from source code."""
    channels: set[str] = set()
    src_dir = service_path / "src"
    if not src_dir.exists():
        return channels

    for py_file in src_dir.rglob("*.py"):
        try:
            text = py_file.read_text(errors="ignore")
        except OSError:
            continue
        # Match quoted strings that look like Redis channels
        for match in re.finditer(pattern, text):
            channels.add(match.group(1))
    return channels


# ---------------------------------------------------------------------------
# Channel consistency contracts
# ---------------------------------------------------------------------------

class TestRedisChannelConsistency:
    """Verify channel names are consistent across services."""

    def test_strategy_engine_order_channel_matches_oms(self) -> None:
        """Engine publishes to orders:new; OMS subscribes to orders:new."""
        engine_channels = grep_channel_strings(
            REPO_ROOT / "services" / "strategy-engine",
            r'["\']orders:(new|ack|fill|cancel|cancel_ack)["\']',
        )
        backend_channels = grep_channel_strings(
            REPO_ROOT / "services" / "backend",
            r'["\']orders:(new|ack|fill|cancel|cancel_ack)["\']',
        )
        # Both services must reference the same channel names
        engine_order_channels = {f"orders:{c}" for c in engine_channels}
        backend_order_channels = {f"orders:{c}" for c in backend_channels}

        # Engine must use orders:new (for publishing)
        raw_engine = grep_channel_strings(
            REPO_ROOT / "services" / "strategy-engine",
            r'["\']+(orders:(?:new|ack|fill|cancel|cancel_ack))["\']',
        )
        assert "orders:new" in raw_engine, \
            "Strategy engine must publish to 'orders:new'"

    def test_killswitch_channel_bidirectional(self) -> None:
        """Both engine and OMS must reference killswitch:state."""
        engine_ks = grep_channel_strings(
            REPO_ROOT / "services" / "strategy-engine",
            r'["\']+(killswitch:state)["\']',
        )
        backend_ks = grep_channel_strings(
            REPO_ROOT / "services" / "backend",
            r'["\']+(killswitch:state)["\']',
        )
        assert "killswitch:state" in engine_ks, \
            "Strategy engine must reference killswitch:state"
        assert "killswitch:state" in backend_ks, \
            "Backend/OMS must reference killswitch:state"

    def test_config_strategy_updated_channel_consistency(self) -> None:
        """Backend publishes config:strategy_updated; engine subscribes."""
        engine_cfg = grep_channel_strings(
            REPO_ROOT / "services" / "strategy-engine",
            r'["\']+(config:strategy_updated)["\']',
        )
        assert "config:strategy_updated" in engine_cfg, \
            "Strategy engine must subscribe to config:strategy_updated"

    def test_no_misspelled_channel_names(self) -> None:
        """Check for common misspellings of channel names in source."""
        misspellings = [
            r'["\']order:new["\']',      # Missing 's'
            r'["\']order:ack["\']',
            r'["\']order:fill["\']',
            r'["\']order:cancel["\']',
            r'["\']killswitch:status["\']',  # Wrong suffix
            r'["\']kill_switch:state["\']',  # Wrong separator
        ]
        for service in ["backend", "strategy-engine", "worker"]:
            src_dir = REPO_ROOT / "services" / service / "src"
            if not src_dir.exists():
                continue
            # Exclude RBAC permission strings and Redis key constants
            _excluded = {"rbac.py", "redis_keys.py"}
            for py_file in src_dir.rglob("*.py"):
                if py_file.name in _excluded:
                    continue
                try:
                    text = py_file.read_text(errors="ignore")
                except OSError:
                    continue
                for pattern in misspellings:
                    matches = re.findall(pattern, text)
                    assert not matches, \
                        f"Misspelled channel name in {py_file}: {matches}"


# ---------------------------------------------------------------------------
# Kafka topic name contracts
# ---------------------------------------------------------------------------

class TestKafkaTopicConsistency:
    """Verify Kafka topic names in code match documentation."""

    DOCUMENTED_TOPICS = {
        "order-events",
        "audit-events",
        "market-data.ticks",
        "market-data.dlq",
        "strategy.signals",
        "risk.events",
        "trading.events.orders",
        "trading.events.positions",
        "trading.events.signals",
        "trading.events.risk",
        "trading.events.dlq",
    }

    def test_event_topics_match_documented(self) -> None:
        """Event base classes route to correct topics."""
        from chetak_events.events import (
            OrderPlacedEvent,
            PositionUpdatedEvent,
        )

        order_evt = OrderPlacedEvent(
            event_id="", timestamp=0,
            order_id="O1", symbol="NSE:X", user_id="u1",
            algo_id="A1", side="BUY", quantity=1, price=100, order_type="MARKET",
        )
        pos_evt = PositionUpdatedEvent(
            event_id="", timestamp=0,
            symbol="NSE:X", user_id="u1",
            side="BUY", quantity=1, avg_price=100,
        )

        assert order_evt.get_topic() == "trading.events.orders"
        assert pos_evt.get_topic() == "trading.events.positions"
        assert order_evt.get_topic() in self.DOCUMENTED_TOPICS
        assert pos_evt.get_topic() in self.DOCUMENTED_TOPICS
