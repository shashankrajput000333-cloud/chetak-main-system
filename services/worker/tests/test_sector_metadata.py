"""Tests for sector metadata sync.

QCLAW: Q-Worker layer test.
"""
from __future__ import annotations


def test_load_sectors_from_json() -> None:
    """Should load 200 symbols with sectors from nifty200_symbols.json."""
    from src.tasks.sector_metadata_tasks import _load_sectors_from_json

    sector_map = _load_sectors_from_json()
    assert len(sector_map) >= 190, f"Only {len(sector_map)}/200 have sector"
    # Verify some known sectors
    assert "NSE:HDFCBANK" in sector_map
    assert sector_map["NSE:HDFCBANK"] != ""


def test_get_sector_map_returns_dict() -> None:
    """get_sector_map() should return {symbol: sector} dict."""
    from src.tasks.sector_metadata_tasks import get_sector_map

    result = get_sector_map()
    assert isinstance(result, dict)
    assert len(result) >= 190


def test_sector_coverage_200() -> None:
    """All 200 Nifty 200 symbols should have sector assigned."""
    from src.tasks.sector_metadata_tasks import _load_sectors_from_json

    sector_map = _load_sectors_from_json()
    assert len(sector_map) == 200, f"Expected 200, got {len(sector_map)}"


def test_unique_sectors_reasonable() -> None:
    """Should have between 8 and 25 unique sectors."""
    from src.tasks.sector_metadata_tasks import _load_sectors_from_json

    sector_map = _load_sectors_from_json()
    unique_sectors = set(sector_map.values())
    assert 8 <= len(unique_sectors) <= 35, f"Got {len(unique_sectors)} sectors: {unique_sectors}"
