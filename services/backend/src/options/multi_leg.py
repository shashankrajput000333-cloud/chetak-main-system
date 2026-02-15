"""Multi-leg option strategy builder.

Provides pre-built templates for common strategies and
a builder API for custom combinations.

Supported templates:
  - Long/Short Straddle
  - Long/Short Strangle
  - Bull/Bear Call Spread
  - Bull/Bear Put Spread
  - Iron Condor
  - Iron Butterfly
  - Long/Short Butterfly (Call/Put)
  - Calendar Spread
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class OptionLeg:
    """Single leg of an option strategy."""

    option_type: str  # CE or PE
    strike: float
    premium: float = 0.0
    qty: int = 1
    is_buy: bool = True
    lot_size: int = 1
    expiry: str = ""


@dataclass
class OptionStrategy:
    """Multi-leg option strategy definition."""

    name: str
    legs: list[OptionLeg] = field(default_factory=list)
    description: str = ""
    max_profit: float | None = None
    max_loss: float | None = None
    breakevens: list[float] = field(default_factory=list)

    @property
    def net_premium(self) -> float:
        """Net premium paid (positive) or received (negative)."""
        total = 0.0
        for leg in self.legs:
            if leg.is_buy:
                total += leg.premium * leg.qty * leg.lot_size
            else:
                total -= leg.premium * leg.qty * leg.lot_size
        return round(total, 2)

    @property
    def num_legs(self) -> int:
        return len(self.legs)


class MultiLegBuilder:
    """Builder for multi-leg option strategies.

    Usage::

        builder = MultiLegBuilder(lot_size=50)  # NIFTY lot size

        # Pre-built strategy
        straddle = builder.long_straddle(atm_strike=21000, ce_premium=250, pe_premium=200)

        # Custom strategy
        builder.reset()
        builder.add_leg("CE", 21000, premium=250, is_buy=True)
        builder.add_leg("PE", 20500, premium=100, is_buy=False)
        custom = builder.build("my_custom_strategy")
    """

    def __init__(self, lot_size: int = 1) -> None:
        self._lot_size = lot_size
        self._legs: list[OptionLeg] = []

    def reset(self) -> MultiLegBuilder:
        self._legs.clear()
        return self

    def add_leg(
        self,
        option_type: str,
        strike: float,
        premium: float = 0.0,
        qty: int = 1,
        is_buy: bool = True,
        expiry: str = "",
    ) -> MultiLegBuilder:
        self._legs.append(OptionLeg(
            option_type=option_type.upper(),
            strike=strike,
            premium=premium,
            qty=qty,
            is_buy=is_buy,
            lot_size=self._lot_size,
            expiry=expiry,
        ))
        return self

    def build(self, name: str, description: str = "") -> OptionStrategy:
        strategy = OptionStrategy(name=name, legs=list(self._legs), description=description)
        self._legs.clear()
        return strategy

    # ── Pre-built strategy templates ──────────────────────────────────

    def long_straddle(self, atm_strike: float, ce_premium: float, pe_premium: float) -> OptionStrategy:
        """Buy ATM Call + Buy ATM Put. Profit from large moves."""
        return OptionStrategy(
            name="Long Straddle",
            description=f"Buy CE+PE at {atm_strike}",
            legs=[
                OptionLeg("CE", atm_strike, ce_premium, 1, True, self._lot_size),
                OptionLeg("PE", atm_strike, pe_premium, 1, True, self._lot_size),
            ],
        )

    def short_straddle(self, atm_strike: float, ce_premium: float, pe_premium: float) -> OptionStrategy:
        """Sell ATM Call + Sell ATM Put. Profit from low volatility."""
        return OptionStrategy(
            name="Short Straddle",
            description=f"Sell CE+PE at {atm_strike}",
            legs=[
                OptionLeg("CE", atm_strike, ce_premium, 1, False, self._lot_size),
                OptionLeg("PE", atm_strike, pe_premium, 1, False, self._lot_size),
            ],
        )

    def long_strangle(
        self, call_strike: float, put_strike: float,
        ce_premium: float, pe_premium: float,
    ) -> OptionStrategy:
        """Buy OTM Call + Buy OTM Put."""
        return OptionStrategy(
            name="Long Strangle",
            description=f"Buy CE@{call_strike} + PE@{put_strike}",
            legs=[
                OptionLeg("CE", call_strike, ce_premium, 1, True, self._lot_size),
                OptionLeg("PE", put_strike, pe_premium, 1, True, self._lot_size),
            ],
        )

    def bull_call_spread(
        self, lower_strike: float, upper_strike: float,
        buy_premium: float, sell_premium: float,
    ) -> OptionStrategy:
        """Buy lower strike Call + Sell higher strike Call."""
        return OptionStrategy(
            name="Bull Call Spread",
            description=f"Buy CE@{lower_strike}, Sell CE@{upper_strike}",
            legs=[
                OptionLeg("CE", lower_strike, buy_premium, 1, True, self._lot_size),
                OptionLeg("CE", upper_strike, sell_premium, 1, False, self._lot_size),
            ],
        )

    def bear_put_spread(
        self, upper_strike: float, lower_strike: float,
        buy_premium: float, sell_premium: float,
    ) -> OptionStrategy:
        """Buy higher strike Put + Sell lower strike Put."""
        return OptionStrategy(
            name="Bear Put Spread",
            description=f"Buy PE@{upper_strike}, Sell PE@{lower_strike}",
            legs=[
                OptionLeg("PE", upper_strike, buy_premium, 1, True, self._lot_size),
                OptionLeg("PE", lower_strike, sell_premium, 1, False, self._lot_size),
            ],
        )

    def iron_condor(
        self,
        put_buy_strike: float, put_sell_strike: float,
        call_sell_strike: float, call_buy_strike: float,
        put_buy_prem: float, put_sell_prem: float,
        call_sell_prem: float, call_buy_prem: float,
    ) -> OptionStrategy:
        """Bull put spread + Bear call spread (4 legs)."""
        return OptionStrategy(
            name="Iron Condor",
            description=f"PE {put_buy_strike}/{put_sell_strike} + CE {call_sell_strike}/{call_buy_strike}",
            legs=[
                OptionLeg("PE", put_buy_strike, put_buy_prem, 1, True, self._lot_size),
                OptionLeg("PE", put_sell_strike, put_sell_prem, 1, False, self._lot_size),
                OptionLeg("CE", call_sell_strike, call_sell_prem, 1, False, self._lot_size),
                OptionLeg("CE", call_buy_strike, call_buy_prem, 1, True, self._lot_size),
            ],
        )

    def iron_butterfly(
        self,
        atm_strike: float,
        lower_strike: float,
        upper_strike: float,
        atm_ce_prem: float, atm_pe_prem: float,
        otm_pe_prem: float, otm_ce_prem: float,
    ) -> OptionStrategy:
        """Sell ATM straddle + Buy OTM strangle (4 legs)."""
        return OptionStrategy(
            name="Iron Butterfly",
            description=f"Sell ATM@{atm_strike}, Buy Wings@{lower_strike}/{upper_strike}",
            legs=[
                OptionLeg("CE", atm_strike, atm_ce_prem, 1, False, self._lot_size),
                OptionLeg("PE", atm_strike, atm_pe_prem, 1, False, self._lot_size),
                OptionLeg("PE", lower_strike, otm_pe_prem, 1, True, self._lot_size),
                OptionLeg("CE", upper_strike, otm_ce_prem, 1, True, self._lot_size),
            ],
        )
