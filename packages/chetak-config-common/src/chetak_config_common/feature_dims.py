"""Canonical feature dimension constants for Alpha Pyramid.

Two-model architecture:
  L1 (Universe Model): 108 features — ranks 200 stocks cross-sectionally
  L2 (Symbol Model):    82 features — per-tick signal timing

These constants MUST be imported wherever feature dimensions are referenced.
Never hardcode 42, 40, 82, or 108 — import from here.
"""
from __future__ import annotations

# L2 Symbol Model (per-tick timing, trained per-symbol)
L2_BASE = 42        # EnhancedFeatureEngineer / LiveFeatureComputer
L2_MULTI_TF = 40    # MultiTFFeatureComputer / LiveMultiTFComputer
L2_TOTAL = L2_BASE + L2_MULTI_TF  # 82

# L1 Universe Model (cross-sectional ranking, trained on all symbols)
L1_ALT_DATA = 10         # AltDataFeatureComputer
L1_CROSS_SECTIONAL = 10  # CrossSectionalFeatureComputer
L1_ORDER_FLOW = 6        # OrderFlowFeatureComputer (VPIN)
L1_TOTAL = L2_TOTAL + L1_ALT_DATA + L1_CROSS_SECTIONAL + L1_ORDER_FLOW  # 108
