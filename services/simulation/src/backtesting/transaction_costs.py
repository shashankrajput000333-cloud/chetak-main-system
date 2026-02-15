"""Indian equity transaction cost model.

Models all statutory charges for NSE equity delivery and intraday:
- Brokerage (configurable, default 0.03% or ₹20 flat)
- STT (Securities Transaction Tax)
- Exchange transaction charges (NSE)
- GST (on brokerage + exchange charges)
- SEBI turnover fee
- Stamp duty

Reference rates as of 2025 (SEBI/NSE published schedules).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class CostBreakdown:
    """Detailed cost breakdown for a single trade leg."""

    brokerage: float
    stt: float
    exchange_charges: float
    gst: float
    sebi_fee: float
    stamp_duty: float
    total: float


class IndianTransactionCostModel:
    """Compute realistic Indian equity transaction costs.

    Args:
        brokerage_flat: Flat brokerage per order (₹20 for discount brokers).
        brokerage_pct: Percentage brokerage (0.03% typical). Used if < flat.
        product_type: 'MIS' (intraday) or 'CNC' (delivery).
    """

    def __init__(
        self,
        brokerage_flat: float = 20.0,
        brokerage_pct: float = 0.0003,
        product_type: str = "MIS",
    ) -> None:
        self._brokerage_flat = brokerage_flat
        self._brokerage_pct = brokerage_pct
        self._product_type = product_type.upper()

    def calculate(self, price: float, quantity: int, side: str) -> float:
        """Calculate total transaction cost for a single trade leg.

        Args:
            price: Fill price per share.
            quantity: Number of shares.
            side: 'BUY' or 'SELL'.

        Returns:
            Total cost in ₹.
        """
        return self.calculate_detailed(price, quantity, side).total

    def calculate_detailed(self, price: float, quantity: int, side: str) -> CostBreakdown:
        """Calculate detailed cost breakdown."""
        turnover = price * quantity
        side = side.upper()

        # ── Brokerage ─────────────────────────────────────────────────
        pct_brokerage = turnover * self._brokerage_pct
        brokerage = min(pct_brokerage, self._brokerage_flat)

        # ── STT (Securities Transaction Tax) ──────────────────────────
        if self._product_type == "MIS":
            # Intraday: 0.025% on sell side only
            stt = turnover * 0.00025 if side == "SELL" else 0.0
        else:
            # Delivery: 0.1% on both buy and sell
            stt = turnover * 0.001

        # ── Exchange transaction charges (NSE) ────────────────────────
        # NSE: 0.00345% of turnover (equity)
        exchange_charges = turnover * 0.0000345

        # ── GST (18% on brokerage + exchange charges) ─────────────────
        gst = (brokerage + exchange_charges) * 0.18

        # ── SEBI turnover fee ─────────────────────────────────────────
        # ₹10 per crore of turnover = 0.0001%
        sebi_fee = turnover * 0.000001

        # ── Stamp duty ────────────────────────────────────────────────
        # Buy side only: 0.015% for equity delivery, 0.003% for intraday
        if side == "BUY":
            if self._product_type == "MIS":
                stamp_duty = turnover * 0.00003
            else:
                stamp_duty = turnover * 0.00015
        else:
            stamp_duty = 0.0

        total = brokerage + stt + exchange_charges + gst + sebi_fee + stamp_duty

        return CostBreakdown(
            brokerage=round(brokerage, 4),
            stt=round(stt, 4),
            exchange_charges=round(exchange_charges, 4),
            gst=round(gst, 4),
            sebi_fee=round(sebi_fee, 4),
            stamp_duty=round(stamp_duty, 4),
            total=round(total, 4),
        )

    def round_trip_cost(self, price: float, quantity: int) -> float:
        """Calculate total cost for a complete round trip (buy + sell)."""
        buy_cost = self.calculate(price, quantity, "BUY")
        sell_cost = self.calculate(price, quantity, "SELL")
        return round(buy_cost + sell_cost, 2)
