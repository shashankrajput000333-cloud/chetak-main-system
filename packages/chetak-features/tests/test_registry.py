"""Feature index immutability tests.

Index positions MUST NOT change once assigned. Changing an index
silently corrupts all existing ML models.
"""

from chetak_features.registry import (
    CORE_FEATURES,
    FeatureCategory,
    FeatureRegistry,
    get_feature_count,
)


def test_core_features_count() -> None:
    """CORE_FEATURES has exactly 18 entries."""
    assert len(CORE_FEATURES) == 18


def test_indices_are_sequential() -> None:
    """Feature indices are 0..17 with no gaps."""
    indices = sorted(f.index for f in CORE_FEATURES)
    assert indices == list(range(18))


def test_no_duplicate_names() -> None:
    """No two features share a name."""
    names = [f.name for f in CORE_FEATURES]
    assert len(names) == len(set(names))


def test_no_duplicate_indices() -> None:
    """No two features share an index."""
    indices = [f.index for f in CORE_FEATURES]
    assert len(indices) == len(set(indices))


def test_technical_features_first_11() -> None:
    """Indices 0-10 are all TECHNICAL category."""
    for f in CORE_FEATURES:
        if f.index < 11:
            assert f.category == FeatureCategory.TECHNICAL, f.name


def test_get_feature_count_defaults() -> None:
    """Default = 11 technical only."""
    assert get_feature_count() == 11
    assert get_feature_count(include_pattern=True) == 15
    assert get_feature_count(include_orderflow=True) == 14
    assert get_feature_count(include_pattern=True, include_orderflow=True) == 18


def test_registry_lookup() -> None:
    """Registry supports name and index lookup."""
    registry = FeatureRegistry()
    assert registry.get("rsi_14") is not None
    assert registry.get("rsi_14").index == 0
    assert registry.get_by_index(0).name == "rsi_14"
    assert registry.get("nonexistent") is None
    assert len(registry) == 18
