"""Verify orders:state relay is defined in main.py."""
from __future__ import annotations

import pathlib


def test_orders_state_relay_function_exists():
    """main.py must define _relay_orders_state_to_ws."""
    main_path = pathlib.Path(__file__).parent.parent / "src" / "main.py"
    source = main_path.read_text()
    assert "_relay_orders_state_to_ws" in source


def test_orders_state_channel_subscribed():
    """main.py must subscribe to orders:state for WS relay."""
    main_path = pathlib.Path(__file__).parent.parent / "src" / "main.py"
    source = main_path.read_text()
    # Accepts either literal string or the K.OMS constant reference
    assert (
        '"orders:state"' in source
        or "'orders:state'" in source
        or "ORDERS_STATE_CHANNEL" in source
    )


def test_orders_state_relay_broadcasts_to_orders_channel():
    """main.py must broadcast to the 'orders' WS channel."""
    main_path = pathlib.Path(__file__).parent.parent / "src" / "main.py"
    source = main_path.read_text()
    assert 'broadcast_channel("orders"' in source


def test_orders_state_relay_task_created():
    """main.py must create the relay as an asyncio task."""
    main_path = pathlib.Path(__file__).parent.parent / "src" / "main.py"
    source = main_path.read_text()
    assert "orders_state_relay_task" in source
    assert "orders-state-relay" in source


def test_orders_state_relay_shutdown_cleanup():
    """main.py must cancel the relay task during shutdown."""
    main_path = pathlib.Path(__file__).parent.parent / "src" / "main.py"
    source = main_path.read_text()
    assert "orders_state_relay_task.cancel()" in source
