"""Tests for per-asset-class deviation threshold classification and lookup."""

from __future__ import annotations

from src.processing.deviation_thresholds import (
    AssetClass,
    OptionPriceTier,
    classify_asset,
    classify_option_tier,
    get_deviation_threshold,
)

# ── classify_asset ───────────────────────────────────────────────────


class TestClassifyAsset:
    """Verify instrument-to-AssetClass mapping for all market segments."""

    def test_equity_default(self) -> None:
        """Plain equity with no cap tier defaults to EQ_LARGE."""
        result = classify_asset("NSE:RELIANCE-EQ", instrument_type="EQ", exchange="NSE")
        assert result is AssetClass.EQ_LARGE

    def test_equity_with_market_cap_mid(self) -> None:
        result = classify_asset(
            "NSE:VOLTAS-EQ", instrument_type="EQ", exchange="NSE", market_cap_tier="MID",
        )
        assert result is AssetClass.EQ_MID

    def test_equity_small_cap(self) -> None:
        result = classify_asset(
            "NSE:SOMESTOCK-EQ", instrument_type="EQ", exchange="NSE", market_cap_tier="SMALL",
        )
        assert result is AssetClass.EQ_SMALL

    def test_equity_micro_cap(self) -> None:
        result = classify_asset(
            "BSE:MICROCORP", instrument_type="EQ", exchange="BSE", market_cap_tier="MICRO",
        )
        assert result is AssetClass.EQ_MICRO

    def test_index_symbol(self) -> None:
        """Well-known index name resolves to INDEX."""
        result = classify_asset("NSE:NIFTY 50", instrument_type="EQ", exchange="NSE")
        assert result is AssetClass.INDEX

    def test_index_futures(self) -> None:
        result = classify_asset(
            "NFO:NIFTY25MARFUT", instrument_type="FUT", exchange="NFO",
        )
        assert result is AssetClass.INDEX_FUT

    def test_stock_futures(self) -> None:
        result = classify_asset(
            "NFO:RELIANCE25MARFUT", instrument_type="FUT", exchange="NFO",
        )
        assert result is AssetClass.STOCK_FUT

    def test_call_option_index(self) -> None:
        """NIFTY call option classified by premium tier."""
        result = classify_asset(
            "NFO:NIFTY25MAR25000CE",
            instrument_type="CE",
            exchange="NFO",
            price=120.0,
        )
        assert result is AssetClass.INDEX_OPT_MID

    def test_put_option_index_penny(self) -> None:
        """Deep OTM NIFTY put with penny premium."""
        result = classify_asset(
            "NFO:NIFTY25MAR20000PE",
            instrument_type="PE",
            exchange="NFO",
            price=0.50,
        )
        assert result is AssetClass.INDEX_OPT_PENNY

    def test_stock_option(self) -> None:
        """Non-index stock option goes to STOCK_OPT_* tier."""
        result = classify_asset(
            "NFO:RELIANCE25MAR2500CE",
            instrument_type="CE",
            exchange="NFO",
            is_index_underlying=False,
            price=25.0,
        )
        assert result is AssetClass.STOCK_OPT_LOW

    def test_currency(self) -> None:
        result = classify_asset("CDS:USDINR25MARFUT", instrument_type="FUT", exchange="CDS")
        assert result is AssetClass.CURRENCY

    def test_commodity(self) -> None:
        result = classify_asset("MCX:GOLDM25MAR", instrument_type="FUT", exchange="MCX")
        assert result is AssetClass.COMMODITY

    def test_unknown_fallback(self) -> None:
        """Unclassifiable instrument defaults to EQ_LARGE (not UNKNOWN)."""
        result = classify_asset("XYZEXCH:MYSTERY", instrument_type="EQ", exchange="XYZ")
        assert result is AssetClass.EQ_LARGE

    def test_asm_stock(self) -> None:
        """ASM-flagged stock gets tight 5% threshold."""
        result = classify_asset(
            "NSE:SOMEPENNY-EQ", instrument_type="EQ", exchange="NSE", is_asm=True,
        )
        assert result is AssetClass.EQ_ASM

    def test_icemen_not_option(self) -> None:
        """Symbol containing 'CE' in name but instrument_type=EQ is NOT an option."""
        result = classify_asset("NSE:ICEMEN", instrument_type="EQ", exchange="NSE")
        assert result is AssetClass.EQ_LARGE


# ── classify_option_tier ─────────────────────────────────────────────


class TestClassifyOptionTier:
    """Verify option premium tier classification boundaries."""

    def test_penny_option(self) -> None:
        assert classify_option_tier(2.50) is OptionPriceTier.PENNY

    def test_low_premium(self) -> None:
        assert classify_option_tier(25.0) is OptionPriceTier.LOW

    def test_mid_premium(self) -> None:
        assert classify_option_tier(120.0) is OptionPriceTier.MID

    def test_high_premium(self) -> None:
        assert classify_option_tier(500.0) is OptionPriceTier.HIGH

    def test_zero_price_penny(self) -> None:
        """Near-zero premium (0.05) classifies as PENNY."""
        assert classify_option_tier(0.05) is OptionPriceTier.PENNY

    def test_boundary_5_is_penny(self) -> None:
        """Exactly 5.0 is PENNY (<=5 boundary)."""
        assert classify_option_tier(5.0) is OptionPriceTier.PENNY

    def test_boundary_50_is_low(self) -> None:
        """Exactly 50.0 is LOW (<=50 boundary)."""
        assert classify_option_tier(50.0) is OptionPriceTier.LOW

    def test_boundary_200_is_mid(self) -> None:
        """Exactly 200.0 is MID (<=200 boundary)."""
        assert classify_option_tier(200.0) is OptionPriceTier.MID


# ── get_deviation_threshold ──────────────────────────────────────────


class TestGetDeviationThreshold:
    """Verify deviation lookup, overrides, and regime multiplier."""

    def test_equity_large_cap(self) -> None:
        assert get_deviation_threshold(AssetClass.EQ_LARGE) == 10.0

    def test_equity_small_cap(self) -> None:
        assert get_deviation_threshold(AssetClass.EQ_SMALL) == 20.0

    def test_index(self) -> None:
        assert get_deviation_threshold(AssetClass.INDEX) == 5.0

    def test_penny_option_very_wide(self) -> None:
        assert get_deviation_threshold(AssetClass.INDEX_OPT_PENNY) == 500.0

    def test_stock_fut(self) -> None:
        assert get_deviation_threshold(AssetClass.STOCK_FUT) == 15.0

    def test_asm_tight(self) -> None:
        assert get_deviation_threshold(AssetClass.EQ_ASM) == 5.0

    def test_currency_tight(self) -> None:
        assert get_deviation_threshold(AssetClass.CURRENCY) == 3.0

    def test_unknown_fallback(self) -> None:
        assert get_deviation_threshold(AssetClass.UNKNOWN) == 20.0

    def test_override_takes_precedence(self) -> None:
        custom = {AssetClass.EQ_LARGE: 7.5}
        result = get_deviation_threshold(AssetClass.EQ_LARGE, overrides=custom)
        assert result == 7.5

    def test_regime_multiplier(self) -> None:
        result = get_deviation_threshold(AssetClass.INDEX, regime_multiplier=2.0)
        assert result == 10.0  # 5.0 * 2.0

    def test_override_and_regime_multiplier_combined(self) -> None:
        custom = {AssetClass.EQ_MID: 12.0}
        result = get_deviation_threshold(
            AssetClass.EQ_MID, overrides=custom, regime_multiplier=1.5,
        )
        assert result == 18.0  # 12.0 * 1.5

    def test_all_asset_classes_have_threshold(self) -> None:
        """Every AssetClass member must have a non-zero threshold."""
        for ac in AssetClass:
            threshold = get_deviation_threshold(ac)
            assert threshold > 0, f"{ac} has zero/negative threshold"
