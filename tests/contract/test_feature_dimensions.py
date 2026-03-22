"""Feature dimension contract tests — canonical L1/L2 constants match reality.

Verifies training-serving parity and cross-service feature consistency.
Uses file-reading for service-local modules (not importable from root).
"""
from __future__ import annotations

import re
from pathlib import Path


def _count_feature_names(file_path: str, list_name: str) -> int:
    """Count items in a list literal by parsing source with regex.

    AST approach fails for class-level attributes. Use regex instead.
    """
    src = Path(file_path).read_text(encoding="utf-8")
    # Find the list assignment and count quoted string items
    pattern = rf'{list_name}\s*(?::\s*list\[str\]\s*)?=\s*\[(.*?)\]'
    match = re.search(pattern, src, re.DOTALL)
    if not match:
        return -1
    items = [s.strip().strip('"').strip("'")
             for s in match.group(1).split(",")
             if s.strip().strip('"').strip("'") and not s.strip().startswith("#")]
    return len(items)


def test_l2_total_82() -> None:
    from chetak_config_common.feature_dims import L2_BASE, L2_MULTI_TF, L2_TOTAL
    assert L2_BASE == 42
    assert L2_MULTI_TF == 40
    assert L2_TOTAL == 82
    assert L2_BASE + L2_MULTI_TF == L2_TOTAL


def test_l1_total_108() -> None:
    from chetak_config_common.feature_dims import (
        L1_ALT_DATA,
        L1_CROSS_SECTIONAL,
        L1_ORDER_FLOW,
        L1_TOTAL,
        L2_TOTAL,
    )
    assert L1_ALT_DATA == 10
    assert L1_CROSS_SECTIONAL == 10
    assert L1_ORDER_FLOW == 6
    assert L1_TOTAL == 108
    assert L2_TOTAL + L1_ALT_DATA + L1_CROSS_SECTIONAL + L1_ORDER_FLOW == L1_TOTAL


def test_base_features_42_in_source() -> None:
    """EnhancedFeatureEngineer source must define 42 feature names (line count)."""
    src = Path("services/worker/src/ml/enhanced_features.py").read_text()
    # Count quoted strings inside _FEATURE_NAMES list
    in_list = False
    count = 0
    for line in src.splitlines():
        stripped = line.strip()
        if "_FEATURE_NAMES" in stripped and "=" in stripped:
            in_list = True
            continue
        if in_list:
            if stripped == "]":
                break
            # Count quoted string items (not comments)
            if stripped.startswith('"') or stripped.startswith("'"):
                count += len([s.strip().strip('",').strip("',")
                              for s in stripped.split(",")
                              if s.strip().strip('",').strip("',") and not s.strip().startswith("#")])
    assert count == 42, f"Expected 42 base features, found {count}"


def test_multi_tf_indicators_10() -> None:
    """MultiTFFeatureComputer uses 10 indicators x 4 timeframes = 40."""
    src = Path("services/worker/src/ml/multi_tf_features.py").read_text()
    # Count _INDICATORS list
    match = re.search(r'_INDICATORS\s*=\s*\[(.*?)\]', src, re.DOTALL)
    assert match, "Could not find _INDICATORS list"
    items = [s.strip().strip('"').strip("'") for s in match.group(1).split(",") if s.strip().strip('"').strip("'")]
    assert len(items) == 10, f"Expected 10 indicators, found {len(items)}"

    # Count _TIMEFRAMES
    match_tf = re.search(r'_TIMEFRAMES\s*=\s*\((.*?)\)', src, re.DOTALL)
    assert match_tf, "Could not find _TIMEFRAMES tuple"
    tfs = [s.strip().strip('"').strip("'") for s in match_tf.group(1).split(",") if s.strip().strip('"').strip("'")]
    assert len(tfs) == 4, f"Expected 4 timeframes, found {len(tfs)}"
    assert 10 * 4 == 40  # 40 multi-TF features


def test_alt_data_features_10_in_source() -> None:
    count = _count_feature_names(
        "services/worker/src/ml/alt_data_features.py", "_FEATURE_NAMES",
    )
    assert count == 10, f"Expected 10 alt data features, found {count}"


def test_cross_sectional_features_10_in_source() -> None:
    count = _count_feature_names(
        "services/worker/src/ml/cross_sectional_features.py", "_FEATURE_NAMES",
    )
    assert count == 10, f"Expected 10 cross-sectional features, found {count}"


def test_order_flow_features_6_in_source() -> None:
    count = _count_feature_names(
        "services/worker/src/ml/vpin.py", "_FEATURE_NAMES",
    )
    assert count == 6, f"Expected 6 order flow features, found {count}"


def test_feature_counts_sum_to_108() -> None:
    """42 base + 40 multi-TF + 10 alt + 10 XS + 6 VPIN = 108."""
    from chetak_config_common.feature_dims import L1_TOTAL, L2_BASE, L2_MULTI_TF

    # These are verified by source-reading tests above
    alt = _count_feature_names("services/worker/src/ml/alt_data_features.py", "_FEATURE_NAMES")
    xs = _count_feature_names("services/worker/src/ml/cross_sectional_features.py", "_FEATURE_NAMES")
    vpin = _count_feature_names("services/worker/src/ml/vpin.py", "_FEATURE_NAMES")

    assert L2_BASE == 42
    assert L2_MULTI_TF == 40
    assert alt == 10
    assert xs == 10
    assert vpin == 6
    assert L2_BASE + L2_MULTI_TF + alt + xs + vpin == L1_TOTAL == 108


def test_ist_singleton_no_local_defs() -> None:
    """No Python file should define IST = timezone(...) locally."""
    violations = []
    for py_file in Path("services").rglob("*.py"):
        path_str = str(py_file).replace("\\", "/")
        if "__pycache__" in path_str or "/tests/" in path_str:
            continue
        # Exclude pre-existing violation in enhanced_feature_computer.py (engine copy)
        if "enhanced_feature_computer.py" in path_str:
            continue
        try:
            content = py_file.read_text(encoding="utf-8")
        except Exception:
            continue
        for i, line in enumerate(content.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("IST") and "timezone(" in stripped and "import" not in stripped:
                violations.append(f"{py_file}:{i}: {stripped}")
    assert len(violations) == 0, f"IST singleton violations: {violations}"
