"""Contract tests for Sprint 6: Quant Correctness.

Verifies: transaction costs estimated for paper fills, risk-free rate
centralized at 7%, no 0.06 defaults remain in simulation, and
estimate_transaction_cost exists in shared analytics package.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
FILL_MATH = REPO_ROOT / "packages" / "chetak-analytics-common" / "src" / "chetak_analytics_common" / "fill_math.py"
CLOCK = REPO_ROOT / "packages" / "chetak-config-common" / "src" / "chetak_config_common" / "clock.py"
ORDER_PUB = REPO_ROOT / "services" / "strategy-engine" / "src" / "communication" / "order_publisher.py"
SIM_PERF = REPO_ROOT / "services" / "simulation" / "src" / "backtesting" / "performance.py"
SIM_PORT = REPO_ROOT / "services" / "simulation" / "src" / "backtesting" / "portfolio_engine.py"
SIM_ENG = REPO_ROOT / "services" / "simulation" / "src" / "backtesting" / "engine.py"


class TestTransactionCostEstimator:
    """Verify estimate_transaction_cost exists in fill_math."""

    def setup_method(self):
        self.content = FILL_MATH.read_text()

    def test_function_exists(self):
        assert "def estimate_transaction_cost" in self.content

    def test_includes_stt(self):
        assert "STT" in self.content or "0.00025" in self.content

    def test_includes_gst(self):
        assert "0.18" in self.content  # 18% GST

    def test_includes_stamp_duty(self):
        assert "stamp" in self.content.lower()

    def test_returns_decimal(self):
        idx = self.content.find("def estimate_transaction_cost")
        block = self.content[idx:idx + 1000]
        assert "Decimal" in block

    def test_accepts_product_type(self):
        idx = self.content.find("def estimate_transaction_cost")
        block = self.content[idx:idx + 200]
        assert "product_type" in block


class TestPaperFillsUseCostEstimator:
    """Verify paper fills in order_publisher use estimated fees."""

    def setup_method(self):
        self.content = ORDER_PUB.read_text()

    def test_no_zero_fees_for_paper(self):
        """Paper fills must NOT use fees=Decimal('0')."""
        # The old pattern was: fees=Decimal("0")
        # Count occurrences in the simulate fill method
        idx = self.content.find("_simulate_fill") or self.content.find("paper_fill")
        if idx == -1:
            idx = 0
        block = self.content[idx:idx + 2000]
        assert 'fees=Decimal("0")' not in block, (
            "Paper fills still use fees=Decimal('0'). "
            "Must use estimate_transaction_cost() for realistic P&L."
        )

    def test_imports_cost_estimator(self):
        assert "estimate_transaction_cost" in self.content


class TestRiskFreeRateCentralized:
    """Verify RISK_FREE_RATE constant in chetak-config-common."""

    def setup_method(self):
        self.content = CLOCK.read_text()

    def test_constant_exists(self):
        assert "RISK_FREE_RATE" in self.content

    def test_value_is_007(self):
        match = re.search(r"RISK_FREE_RATE.*?=.*?(0\.\d+)", self.content)
        assert match is not None
        assert float(match.group(1)) == 0.07

    def test_trading_days_constant_exists(self):
        assert "TRADING_DAYS_PER_YEAR" in self.content

    def test_trading_days_is_252(self):
        match = re.search(r"TRADING_DAYS_PER_YEAR.*?=.*?(\d+)", self.content)
        assert match is not None
        assert int(match.group(1)) == 252


class TestNoOldRiskFreeRate:
    """Verify simulation no longer uses 0.06 as risk-free rate default."""

    def test_performance_uses_007(self):
        content = SIM_PERF.read_text()
        assert "0.06" not in content, "simulation/performance.py still uses 0.06"

    def test_portfolio_engine_uses_007(self):
        content = SIM_PORT.read_text()
        assert "= 0.06" not in content, "simulation/portfolio_engine.py still uses 0.06"

    def test_engine_uses_007(self):
        content = SIM_ENG.read_text()
        assert "= 0.06" not in content, "simulation/engine.py still uses 0.06"
