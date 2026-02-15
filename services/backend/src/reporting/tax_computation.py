"""Tax computation helpers for Indian equities.

SEBI / Income Tax rules for equity trading:
  - STCG: Holding <= 12 months -> 20% (as per latest budget, previously 15%)
  - LTCG: Holding > 12 months -> 12.5% above Rs 1.25 lakh exemption
  - Intraday: Treated as speculative business income (normal slab rates)
  - F&O: Treated as non-speculative business income (normal slab rates)

Note: Tax rates are configurable and should be updated per latest budget.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class TaxCategory(str, Enum):
    STCG = "STCG"          # Short-term capital gains (equity, <=12 months)
    LTCG = "LTCG"          # Long-term capital gains (equity, >12 months)
    SPECULATIVE = "SPEC"   # Intraday equity (speculative business income)
    NON_SPECULATIVE = "NON_SPEC"  # F&O (non-speculative business income)


@dataclass
class TaxEntry:
    """Single taxable event."""

    symbol: str = ""
    buy_date: str = ""
    sell_date: str = ""
    holding_days: int = 0
    buy_value: float = 0.0
    sell_value: float = 0.0
    profit: float = 0.0
    charges: float = 0.0
    net_profit: float = 0.0
    category: str = ""  # TaxCategory value
    segment: str = "EQ"  # EQ, FO
    is_intraday: bool = False
    estimated_tax: float = 0.0


@dataclass
class TaxSummary:
    """Aggregated tax computation summary."""

    financial_year: str = ""
    entries: list[TaxEntry] = field(default_factory=list)

    # STCG
    stcg_total_profit: float = 0.0
    stcg_total_loss: float = 0.0
    stcg_net: float = 0.0
    stcg_tax: float = 0.0

    # LTCG
    ltcg_total_profit: float = 0.0
    ltcg_total_loss: float = 0.0
    ltcg_net: float = 0.0
    ltcg_exemption: float = 0.0   # Rs 1.25 lakh
    ltcg_taxable: float = 0.0
    ltcg_tax: float = 0.0

    # Speculative (intraday)
    spec_profit: float = 0.0
    spec_loss: float = 0.0
    spec_net: float = 0.0

    # Non-speculative (F&O)
    non_spec_profit: float = 0.0
    non_spec_loss: float = 0.0
    non_spec_net: float = 0.0

    total_estimated_tax: float = 0.0


class TaxComputationHelper:
    """Compute tax liability for Indian equity/F&O trades.

    Usage::

        helper = TaxComputationHelper(financial_year="FY2025-26")
        helper.add_equity_trade(symbol="RELIANCE", buy_date="2025-03-01",
                                 sell_date="2025-06-15", buy_value=250000,
                                 sell_value=260000, charges=500, is_intraday=False)
        summary = helper.compute()
    """

    # Configurable tax rates
    STCG_RATE = 0.20       # 20% STCG on equity
    LTCG_RATE = 0.125      # 12.5% LTCG on equity above exemption
    LTCG_EXEMPTION = 125_000.0  # Rs 1.25 lakh exemption

    def __init__(self, financial_year: str = "") -> None:
        self._fy = financial_year
        self._entries: list[TaxEntry] = []

    def add_equity_trade(
        self,
        symbol: str,
        buy_date: str,
        sell_date: str,
        buy_value: float,
        sell_value: float,
        charges: float = 0.0,
        holding_days: int = 0,
        is_intraday: bool = False,
    ) -> TaxEntry:
        """Add an equity trade for tax computation."""
        profit = sell_value - buy_value
        net_profit = profit - charges

        if is_intraday:
            category = TaxCategory.SPECULATIVE
        elif holding_days > 365:
            category = TaxCategory.LTCG
        else:
            category = TaxCategory.STCG

        entry = TaxEntry(
            symbol=symbol,
            buy_date=buy_date,
            sell_date=sell_date,
            holding_days=holding_days,
            buy_value=buy_value,
            sell_value=sell_value,
            profit=round(profit, 2),
            charges=round(charges, 2),
            net_profit=round(net_profit, 2),
            category=category.value,
            segment="EQ",
            is_intraday=is_intraday,
        )
        self._entries.append(entry)
        return entry

    def add_fno_trade(
        self,
        symbol: str,
        buy_date: str,
        sell_date: str,
        buy_value: float,
        sell_value: float,
        charges: float = 0.0,
    ) -> TaxEntry:
        """Add an F&O trade (non-speculative business income)."""
        profit = sell_value - buy_value
        net_profit = profit - charges

        entry = TaxEntry(
            symbol=symbol,
            buy_date=buy_date,
            sell_date=sell_date,
            buy_value=buy_value,
            sell_value=sell_value,
            profit=round(profit, 2),
            charges=round(charges, 2),
            net_profit=round(net_profit, 2),
            category=TaxCategory.NON_SPECULATIVE.value,
            segment="FO",
        )
        self._entries.append(entry)
        return entry

    def compute(self) -> TaxSummary:
        """Compute aggregated tax summary."""
        s = TaxSummary(financial_year=self._fy, entries=list(self._entries))

        for e in self._entries:
            cat = e.category
            if cat == TaxCategory.STCG.value:
                if e.net_profit >= 0:
                    s.stcg_total_profit += e.net_profit
                else:
                    s.stcg_total_loss += abs(e.net_profit)
            elif cat == TaxCategory.LTCG.value:
                if e.net_profit >= 0:
                    s.ltcg_total_profit += e.net_profit
                else:
                    s.ltcg_total_loss += abs(e.net_profit)
            elif cat == TaxCategory.SPECULATIVE.value:
                if e.net_profit >= 0:
                    s.spec_profit += e.net_profit
                else:
                    s.spec_loss += abs(e.net_profit)
            elif cat == TaxCategory.NON_SPECULATIVE.value:
                if e.net_profit >= 0:
                    s.non_spec_profit += e.net_profit
                else:
                    s.non_spec_loss += abs(e.net_profit)

        # Net STCG (losses can be set off against STCG + LTCG)
        s.stcg_net = round(s.stcg_total_profit - s.stcg_total_loss, 2)
        s.stcg_tax = round(max(0, s.stcg_net) * self.STCG_RATE, 2)

        # Net LTCG with exemption
        s.ltcg_net = round(s.ltcg_total_profit - s.ltcg_total_loss, 2)
        s.ltcg_exemption = self.LTCG_EXEMPTION
        s.ltcg_taxable = round(max(0, s.ltcg_net - s.ltcg_exemption), 2)
        s.ltcg_tax = round(s.ltcg_taxable * self.LTCG_RATE, 2)

        # Speculative and non-speculative (taxed at slab rates, we just compute net)
        s.spec_net = round(s.spec_profit - s.spec_loss, 2)
        s.non_spec_net = round(s.non_spec_profit - s.non_spec_loss, 2)

        # Total estimated tax (STCG + LTCG only; spec/non-spec depend on slab)
        s.total_estimated_tax = round(s.stcg_tax + s.ltcg_tax, 2)

        # Round all
        for attr in ("stcg_total_profit", "stcg_total_loss", "ltcg_total_profit", "ltcg_total_loss",
                      "spec_profit", "spec_loss", "non_spec_profit", "non_spec_loss"):
            setattr(s, attr, round(getattr(s, attr), 2))

        return s
