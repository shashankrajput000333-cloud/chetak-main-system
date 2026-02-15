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
from decimal import Decimal


@dataclass(slots=True)
class CostBreakdown:
    """Detailed cost breakdown for a single trade leg."""

    brokerage: Decimal
    stt: Decimal
    exchange_charges: Decimal
    gst: Decimal
    sebi_fee: Decimal
    stamp_duty: Decimal
    total: Decimal


class IndianTransactionCostModel:
    """Compute realistic Indian equity transaction costs.

    Args:
        brokerage_flat: Flat brokerage per order (₹20 for discount brokers).
        brokerage_pct: Percentage brokerage (0.03% typical). Used if < flat.
        product_type: 'MIS' (intraday) or 'CNC' (delivery).
    """

    # Statutory rate constants as Decimal for precision
    _STT_INTRADAY_SELL: Decimal = Decimal("0.00025")    # 0.025%
    _STT_DELIVERY: Decimal = Decimal("0.001")            # 0.1%
    _NSE_EXCHANGE_CHARGE: Decimal = Decimal("0.0000345")  # 0.00345%
    _GST_RATE: Decimal = Decimal("0.18")                  # 18%
    _SEBI_FEE_RATE: Decimal = Decimal("0.000001")         # ₹10 per crore
    _STAMP_DUTY_INTRADAY: Decimal = Decimal("0.00003")    # 0.003%
    _STAMP_DUTY_DELIVERY: Decimal = Decimal("0.00015")    # 0.015%

    def __init__(
        self,
        brokerage_flat: float = 20.0,
        brokerage_pct: float = 0.0003,
        product_type: str = "MIS",
    ) -> None:
        self._brokerage_flat = Decimal(str(brokerage_flat))
        self._brokerage_pct = Decimal(str(brokerage_pct))
        self._product_type = product_type.upper()

    def calculate(self, price: float, quantity: int, side: str) -> float:
        """Calculate total transaction cost for a single trade leg.

        Args:
            price: Fill price per share.
            quantity: Number of shares.
            side: 'BUY' or 'SELL'.

        Returns:
            Total cost in ₹ (as float for backward compatibility).
        """
        return float(self.calculate_detailed(price, quantity, side).total)

    def calculate_detailed(self, price: float, quantity: int, side: str) -> CostBreakdown:
        """Calculate detailed cost breakdown using Decimal arithmetic."""
        d_price = Decimal(str(price))
        d_quantity = Decimal(str(quantity))
        turnover = d_price * d_quantity
        side = side.upper()

        # ── Brokerage ─────────────────────────────────────────────────
        pct_brokerage = turnover * self._brokerage_pct
        brokerage = min(pct_brokerage, self._brokerage_flat)

        # ── STT (Securities Transaction Tax) ──────────────────────────
        if self._product_type == "MIS":
            # Intraday: 0.025% on sell side only
            stt = turnover * self._STT_INTRADAY_SELL if side == "SELL" else Decimal("0")
        else:
            # Delivery: 0.1% on both buy and sell
            stt = turnover * self._STT_DELIVERY

        # ── Exchange transaction charges (NSE) ────────────────────────
        # NSE: 0.00345% of turnover (equity)
        exchange_charges = turnover * self._NSE_EXCHANGE_CHARGE

        # ── GST (18% on brokerage + exchange charges) ─────────────────
        gst = (brokerage + exchange_charges) * self._GST_RATE

        # ── SEBI turnover fee ─────────────────────────────────────────
        # ₹10 per crore of turnover = 0.0001%
        sebi_fee = turnover * self._SEBI_FEE_RATE

        # ── Stamp duty ────────────────────────────────────────────────
        # Buy side only: 0.015% for equity delivery, 0.003% for intraday
        if side == "BUY":
            if self._product_type == "MIS":
                stamp_duty = turnover * self._STAMP_DUTY_INTRADAY
            else:
                stamp_duty = turnover * self._STAMP_DUTY_DELIVERY
        else:
            stamp_duty = Decimal("0")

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
