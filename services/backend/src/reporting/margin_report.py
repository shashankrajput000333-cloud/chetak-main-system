"""Margin utilization report for SEBI compliance.

Tracks:
  - Total margin available per broker
  - Margin used by each strategy / instrument
  - Peak margin utilization
  - Margin breach history
"""
from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


@dataclass
class MarginSnapshot:
    """Point-in-time margin snapshot."""

    timestamp: str = ""
    broker: str = ""
    total_available: float = 0.0
    total_used: float = 0.0
    utilization_pct: float = 0.0
    by_strategy: dict[str, float] = field(default_factory=dict)
    by_segment: dict[str, float] = field(default_factory=dict)  # EQ, FO, CD


@dataclass
class MarginBreach:
    """Margin breach event."""

    timestamp: str = ""
    broker: str = ""
    strategy_id: str = ""
    required_margin: float = 0.0
    available_margin: float = 0.0
    shortfall: float = 0.0
    action_taken: str = ""  # "order_rejected", "position_squared_off"


@dataclass
class MarginReport:
    """Full margin utilization report."""

    period_start: str = ""
    period_end: str = ""
    snapshots: list[MarginSnapshot] = field(default_factory=list)
    breaches: list[MarginBreach] = field(default_factory=list)
    peak_utilization_pct: float = 0.0
    avg_utilization_pct: float = 0.0
    total_margin_deployed: float = 0.0
    by_broker: dict[str, dict] = field(default_factory=dict)


class MarginUtilizationReport:
    """Generate margin utilization reports.

    Usage::

        report_gen = MarginUtilizationReport()
        report_gen.add_snapshot(MarginSnapshot(
            timestamp="2025-06-15T10:00:00Z",
            broker="zerodha",
            total_available=500000,
            total_used=350000,
        ))
        report_gen.add_breach(MarginBreach(
            timestamp="2025-06-15T14:30:00Z",
            broker="zerodha",
            strategy_id="s1",
            required_margin=200000,
            available_margin=150000,
            shortfall=50000,
            action_taken="order_rejected",
        ))
        report = report_gen.generate()
    """

    def __init__(self) -> None:
        self._snapshots: list[MarginSnapshot] = []
        self._breaches: list[MarginBreach] = []

    def add_snapshot(self, snapshot: MarginSnapshot) -> None:
        if snapshot.total_available > 0:
            snapshot.utilization_pct = round(
                (snapshot.total_used / snapshot.total_available) * 100, 2
            )
        self._snapshots.append(snapshot)

    def add_breach(self, breach: MarginBreach) -> None:
        breach.shortfall = round(breach.required_margin - breach.available_margin, 2)
        self._breaches.append(breach)

    def generate(self) -> MarginReport:
        """Generate comprehensive margin utilization report."""
        report = MarginReport()

        if not self._snapshots:
            return report

        report.snapshots = list(self._snapshots)
        report.breaches = list(self._breaches)

        # Period
        timestamps = [s.timestamp for s in self._snapshots if s.timestamp]
        if timestamps:
            report.period_start = min(timestamps)
            report.period_end = max(timestamps)

        # Utilization stats
        utilizations = [s.utilization_pct for s in self._snapshots]
        report.peak_utilization_pct = round(max(utilizations), 2) if utilizations else 0.0
        report.avg_utilization_pct = round(sum(utilizations) / len(utilizations), 2) if utilizations else 0.0
        report.total_margin_deployed = round(max(s.total_used for s in self._snapshots), 2)

        # By broker
        broker_snapshots: dict[str, list[MarginSnapshot]] = defaultdict(list)
        for s in self._snapshots:
            broker_snapshots[s.broker].append(s)

        for broker, snaps in broker_snapshots.items():
            utils = [s.utilization_pct for s in snaps]
            report.by_broker[broker] = {
                "snapshot_count": len(snaps),
                "peak_utilization_pct": round(max(utils), 2),
                "avg_utilization_pct": round(sum(utils) / len(utils), 2),
                "peak_margin_used": round(max(s.total_used for s in snaps), 2),
                "breach_count": sum(1 for b in self._breaches if b.broker == broker),
            }

        return report

    def to_csv(self) -> str:
        """Export snapshots to CSV."""
        import csv
        import io

        buf = io.StringIO()
        cols = ["timestamp", "broker", "total_available", "total_used", "utilization_pct"]
        writer = csv.DictWriter(buf, fieldnames=cols)
        writer.writeheader()
        for s in self._snapshots:
            writer.writerow({c: getattr(s, c, "") for c in cols})
        return buf.getvalue()
