"""Tests for SectorRotationDetector -- RRG-style sector phase classification.

Pure math module. ZERO infrastructure imports.

Key insight for test data:
- Linear growth produces *decreasing* RS over time (return % shrinks as base grows).
- Exponential growth produces *increasing* RS (constant return %).
- LEADING requires RS > 1 AND momentum > 1, so the sector must have
  accelerating outperformance (exponential growth vs linear benchmark).
"""
from __future__ import annotations

from chetak_strategies.regime.sector_rotation import (
    SectorPhase,
    SectorRotationDetector,
)


class TestSectorPhaseClassification:
    """Test that a single sector gets classified into the correct quadrant."""

    def test_leading_phase_sector_outperforms_and_accelerates(self) -> None:
        """RS > 1 AND momentum > 1 => LEADING.

        Sector grows exponentially (2% per tick) while benchmark grows linearly.
        Exponential growth keeps the rolling return constant (or increasing
        relative to the shrinking return of the linear benchmark), so RS
        rises over time => momentum > 1.
        """
        detector = SectorRotationDetector(rs_period=20, momentum_period=10)

        for i in range(35):
            nifty_price = 100.0 + i * 1.0           # linear benchmark
            sector_price = 100.0 * (1.02 ** i)       # exponential sector
            detector.on_tick("NIFTY 50", nifty_price)
            detector.on_tick("NIFTY BANK", sector_price)

        phase = detector.get_phase("NIFTY BANK")
        assert phase == SectorPhase.LEADING

    def test_weakening_phase_outperforms_but_decelerating(self) -> None:
        """RS > 1 AND momentum <= 1 => WEAKENING.

        Phase 1: sector exponentially outperforms (builds high RS).
        Phase 2: sector growth stalls — RS still > 1 from accumulated
        outperformance, but is now declining => momentum < 1.
        """
        detector = SectorRotationDetector(rs_period=20, momentum_period=10)

        # Phase 1: sector exponential outperformance
        for i in range(25):
            nifty_price = 100.0 + i * 1.0
            sector_price = 100.0 * (1.02 ** i)
            detector.on_tick("NIFTY 50", nifty_price)
            detector.on_tick("NIFTY IT", sector_price)

        # Phase 2: sector growth stalls, RS decays but still > 1
        for i in range(10):
            nifty_price = 125.0 + i * 1.0
            sector_price = 100.0 * (1.02 ** 24) + i * 0.5
            detector.on_tick("NIFTY 50", nifty_price)
            detector.on_tick("NIFTY IT", sector_price)

        phase = detector.get_phase("NIFTY IT")
        assert phase == SectorPhase.WEAKENING

    def test_lagging_phase_underperforms_and_decelerating(self) -> None:
        """RS <= 1 AND momentum <= 1 => LAGGING.

        Benchmark grows exponentially while sector grows only linearly.
        Mirror of LEADING: sector's rolling return shrinks relative to
        the constant return of the exponential benchmark.
        """
        detector = SectorRotationDetector(rs_period=20, momentum_period=10)

        for i in range(35):
            nifty_price = 100.0 * (1.02 ** i)       # exponential benchmark
            sector_price = 100.0 + i * 0.5           # linear sector (weak)
            detector.on_tick("NIFTY 50", nifty_price)
            detector.on_tick("NIFTY PHARMA", sector_price)

        phase = detector.get_phase("NIFTY PHARMA")
        assert phase == SectorPhase.LAGGING

    def test_improving_phase_underperforms_but_accelerating(self) -> None:
        """RS <= 1 AND momentum > 1 => IMPROVING.

        Phase 1: sector underperforms (builds low RS).
        Phase 2: sector accelerates sharply — RS still < 1 (cumulative
        underperformance) but is now rising => momentum > 1.
        """
        detector = SectorRotationDetector(rs_period=20, momentum_period=10)

        # Phase 1: sector underperforms
        for i in range(25):
            nifty_price = 100.0 * (1.01 ** i)
            sector_price = 100.0 + i * 0.3
            detector.on_tick("NIFTY 50", nifty_price)
            detector.on_tick("NIFTY AUTO", sector_price)

        # Phase 2: sector surges, benchmark slows
        for i in range(7):
            nifty_price = 100.0 * (1.01 ** (25 + i))
            sector_price = 107.5 + i * 3.0
            detector.on_tick("NIFTY 50", nifty_price)
            detector.on_tick("NIFTY AUTO", sector_price)

        phase = detector.get_phase("NIFTY AUTO")
        assert phase == SectorPhase.IMPROVING


class TestMultipleSectors:
    """Test that multiple sectors are tracked independently."""

    def test_multiple_sectors_independent_phases(self) -> None:
        """Different sectors should have independent phase classifications."""
        detector = SectorRotationDetector(rs_period=20, momentum_period=10)

        for i in range(35):
            nifty = 100.0 * (1.01 ** i)           # exponential benchmark
            bank = 100.0 * (1.03 ** i)             # faster exponential -> LEADING
            metal = 100.0 + i * 0.3                # linear weak -> LAGGING
            detector.on_tick("NIFTY 50", nifty)
            detector.on_tick("NIFTY BANK", bank)
            detector.on_tick("NIFTY METAL", metal)

        assert detector.get_phase("NIFTY BANK") == SectorPhase.LEADING
        assert detector.get_phase("NIFTY METAL") == SectorPhase.LAGGING

    def test_get_leading_sectors_returns_only_leading(self) -> None:
        """get_leading_sectors() returns only sectors in LEADING phase."""
        detector = SectorRotationDetector(rs_period=20, momentum_period=10)

        for i in range(35):
            nifty = 100.0 + i * 1.0
            bank = 100.0 * (1.02 ** i)        # LEADING (exponential)
            it = 100.0 * (1.018 ** i)          # LEADING (exponential)
            metal = 100.0 + i * 0.3            # LAGGING (linear weak)
            detector.on_tick("NIFTY 50", nifty)
            detector.on_tick("NIFTY BANK", bank)
            detector.on_tick("NIFTY IT", it)
            detector.on_tick("NIFTY METAL", metal)

        leading = detector.get_leading_sectors()
        assert "NIFTY BANK" in leading
        assert "NIFTY IT" in leading
        assert "NIFTY METAL" not in leading
        # Benchmark should never appear in leading sectors
        assert "NIFTY 50" not in leading


class TestRotationCycleDetection:
    """Test that a sector transitions through the RRG rotation cycle."""

    def test_sector_transitions_from_leading_to_weakening(self) -> None:
        """A sector that was leading then decelerates should shift to WEAKENING."""
        detector = SectorRotationDetector(rs_period=20, momentum_period=10)

        # Build LEADING phase: sector exponential, benchmark linear
        for i in range(35):
            detector.on_tick("NIFTY 50", 100.0 + i * 1.0)
            detector.on_tick("NIFTY ENERGY", 100.0 * (1.02 ** i))

        assert detector.get_phase("NIFTY ENERGY") == SectorPhase.LEADING

        # Now the sector stalls while benchmark continues.
        # Keep to ~10 iterations so RS stays above 1.0 (with fewer
        # iterations, the accumulated outperformance hasn't fully eroded).
        base_sector = 100.0 * (1.02 ** 34)
        for i in range(10):
            detector.on_tick("NIFTY 50", 135.0 + i * 1.0)
            detector.on_tick("NIFTY ENERGY", base_sector + i * 0.3)

        phase = detector.get_phase("NIFTY ENERGY")
        assert phase == SectorPhase.WEAKENING


class TestMissingDataHandling:
    """Test behavior when insufficient data is available."""

    def test_no_data_returns_none(self) -> None:
        """get_phase for unknown sector returns None."""
        detector = SectorRotationDetector()
        assert detector.get_phase("NIFTY BANK") is None

    def test_insufficient_data_on_tick_returns_none(self) -> None:
        """on_tick returns None until enough data for both RS and momentum."""
        detector = SectorRotationDetector(rs_period=20, momentum_period=10)

        # Feed fewer ticks than rs_period + momentum_period
        results: list[SectorPhase | None] = []
        for i in range(10):
            detector.on_tick("NIFTY 50", 100.0 + i)
            result = detector.on_tick("NIFTY BANK", 100.0 + i * 2)
            results.append(result)

        # All results should be None (not enough data for RS + momentum)
        assert all(r is None for r in results)

    def test_sector_without_benchmark_returns_none(self) -> None:
        """If benchmark has no data, sector classification returns None."""
        detector = SectorRotationDetector()
        result = None
        # Only feed sector, no benchmark
        for i in range(35):
            result = detector.on_tick("NIFTY BANK", 100.0 + i)
        assert result is None

    def test_get_leading_sectors_empty_initially(self) -> None:
        """No leading sectors when no data has been fed."""
        detector = SectorRotationDetector()
        assert detector.get_leading_sectors() == []


class TestResetBehavior:
    """Test reset clears all state."""

    def test_reset_clears_all_sectors(self) -> None:
        """reset() clears all per-sector state and phase history."""
        detector = SectorRotationDetector(rs_period=20, momentum_period=10)

        for i in range(35):
            detector.on_tick("NIFTY 50", 100.0 + i)
            detector.on_tick("NIFTY BANK", 100.0 * (1.02 ** i))

        assert detector.get_phase("NIFTY BANK") is not None

        detector.reset()
        assert detector.get_phase("NIFTY BANK") is None
        assert detector.get_leading_sectors() == []

    def test_custom_benchmark_symbol(self) -> None:
        """Detector should use configurable benchmark symbol."""
        detector = SectorRotationDetector(
            rs_period=20, momentum_period=10, benchmark="NIFTY NEXT 50",
        )

        for i in range(35):
            detector.on_tick("NIFTY NEXT 50", 100.0 + i * 1.0)
            detector.on_tick("NIFTY BANK", 100.0 * (1.02 ** i))

        # Should work with custom benchmark
        phase = detector.get_phase("NIFTY BANK")
        assert phase == SectorPhase.LEADING
