"""Market regime detection subpackage."""
from __future__ import annotations

from .detector import MarketRegime, RegimeDetector
from .hurst import compute_hurst
from .sector_rotation import SectorPhase, SectorRotationDetector

__all__ = [
    "MarketRegime",
    "RegimeDetector",
    "SectorPhase",
    "SectorRotationDetector",
    "compute_hurst",
]
