"""Tests for BinaryTickCodec -- 40-byte binary encoding."""

from __future__ import annotations

import pytest

from src.processing.codec import TICK_BYTES, BinaryTickCodec
from src.models import TickData


class TestBinaryTickCodec:
    """Unit tests for the BinaryTickCodec."""

    def setup_method(self) -> None:
        """Reset symbol registry before each test."""
        BinaryTickCodec.clear()

    # ── Symbol registration ────────────────────────────────────────────

    def test_register_symbol_returns_id(self) -> None:
        sid = BinaryTickCodec.register_symbol("NSE:RELIANCE-EQ")
        assert isinstance(sid, int)
        assert sid > 0

    def test_register_symbol_with_explicit_id(self) -> None:
        sid = BinaryTickCodec.register_symbol("NSE:NIFTY50-INDEX", symbol_id=999)
        assert sid == 999

    def test_register_duplicate_is_idempotent(self) -> None:
        id1 = BinaryTickCodec.register_symbol("NSE:RELIANCE-EQ")
        id2 = BinaryTickCodec.register_symbol("NSE:RELIANCE-EQ")
        assert id1 == id2

    def test_register_collision_raises(self) -> None:
        BinaryTickCodec.register_symbol("SYMBOL_A", symbol_id=123)
        with pytest.raises(ValueError, match="collision"):
            BinaryTickCodec.register_symbol("SYMBOL_B", symbol_id=123)

    def test_register_symbols_batch(self) -> None:
        symbols = ["NSE:A", "NSE:B", "NSE:C"]
        BinaryTickCodec.register_symbols(symbols)
        assert BinaryTickCodec.symbol_count() == 3

    def test_is_registered(self) -> None:
        assert not BinaryTickCodec.is_registered("NSE:X")
        BinaryTickCodec.register_symbol("NSE:X")
        assert BinaryTickCodec.is_registered("NSE:X")

    def test_clear(self) -> None:
        BinaryTickCodec.register_symbol("NSE:A")
        BinaryTickCodec.clear()
        assert BinaryTickCodec.symbol_count() == 0

    # ── Encode / Decode ────────────────────────────────────────────────

    def test_encode_produces_40_bytes(self) -> None:
        BinaryTickCodec.register_symbol("NSE:RELIANCE-EQ")
        raw = BinaryTickCodec.encode("NSE:RELIANCE-EQ", 1707580800000, 2456.75, 1234567.0, 42)
        assert len(raw) == TICK_BYTES
        assert len(raw) == 40

    def test_encode_unregistered_raises(self) -> None:
        with pytest.raises(ValueError, match="not registered"):
            BinaryTickCodec.encode("UNKNOWN", 0, 0, 0, 0)

    def test_roundtrip(self) -> None:
        BinaryTickCodec.register_symbol("NSE:RELIANCE-EQ")
        raw = BinaryTickCodec.encode("NSE:RELIANCE-EQ", 1707580800000, 2456.75, 1234567.0, 42)
        tick = BinaryTickCodec.decode(raw)

        assert isinstance(tick, TickData)
        assert tick.timestamp == 1707580800000
        assert tick.price == 2456.75
        assert tick.volume == 1234567.0
        assert tick.sequence == 42

    def test_roundtrip_with_symbol(self) -> None:
        BinaryTickCodec.register_symbol("NSE:NIFTY50-INDEX")
        raw = BinaryTickCodec.encode("NSE:NIFTY50-INDEX", 100, 22000.50, 999.0, 1)
        tick, symbol = BinaryTickCodec.decode_with_symbol(raw)

        assert symbol == "NSE:NIFTY50-INDEX"
        assert tick.price == 22000.50

    def test_decode_wrong_length_raises(self) -> None:
        with pytest.raises(ValueError, match="Expected 40 bytes"):
            BinaryTickCodec.decode(b"\x00" * 20)

    def test_decode_unknown_symbol_raises(self) -> None:
        BinaryTickCodec.register_symbol("NSE:A")
        raw = BinaryTickCodec.encode("NSE:A", 1, 2.0, 3.0, 4)
        BinaryTickCodec.clear()  # remove registrations
        with pytest.raises(ValueError, match="Unknown symbol ID"):
            BinaryTickCodec.decode_with_symbol(raw)

    # ── Stability ──────────────────────────────────────────────────────

    def test_hash_is_deterministic(self) -> None:
        """xxhash must produce the same ID across calls."""
        id1 = BinaryTickCodec._stable_hash("NSE:RELIANCE-EQ")
        id2 = BinaryTickCodec._stable_hash("NSE:RELIANCE-EQ")
        assert id1 == id2

    def test_different_symbols_different_hashes(self) -> None:
        id1 = BinaryTickCodec._stable_hash("NSE:RELIANCE-EQ")
        id2 = BinaryTickCodec._stable_hash("NSE:TCS-EQ")
        assert id1 != id2
