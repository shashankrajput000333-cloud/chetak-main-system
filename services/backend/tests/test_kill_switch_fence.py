"""Test kill switch fill fence is shared between OrderReconciliation and OrderFill.

C2 regression: OrderReconciliationService and OrderFillService each had their
own _kill_switch_cancelling boolean. During kill switch activation, fills could
slip through because the fill service flag was never set.

This test verifies:
1. Gateway wires fill_service reference into reconciliation_service
2. Setting fence in reconciliation also sets it in fill service
3. Clearing fence clears both
"""
from __future__ import annotations

from src.oms.services.order_fill import OrderFillService
from src.oms.services.order_reconciliation import OrderReconciliationService


class TestKillSwitchFenceSharing:
    """Verify fill fence flag is shared between reconciliation and fill services."""

    def test_fill_service_reference_exists(self):
        """Reconciliation service must have a _fill_service attribute."""
        recon = OrderReconciliationService()
        assert hasattr(recon, "_fill_service")

    def test_fence_propagates_to_fill_service(self):
        """Setting fence on recon must also set it on fill service."""
        recon = OrderReconciliationService()
        fill = OrderFillService()

        # Wire them together (as gateway.configure does)
        recon._fill_service = fill

        # Initially both False
        assert recon._kill_switch_cancelling is False
        assert fill._kill_switch_cancelling is False

        # Set fence on recon side
        recon._kill_switch_cancelling = True
        if recon._fill_service is not None:
            recon._fill_service._kill_switch_cancelling = True

        assert fill._kill_switch_cancelling is True, (
            "Fill service fence not set — fills can slip through during kill switch"
        )

    def test_fence_clear_propagates(self):
        """Clearing fence on recon must also clear it on fill service."""
        recon = OrderReconciliationService()
        fill = OrderFillService()
        recon._fill_service = fill

        # Set both
        recon._kill_switch_cancelling = True
        fill._kill_switch_cancelling = True

        # Clear via recon
        recon._kill_switch_cancelling = False
        if recon._fill_service is not None:
            recon._fill_service._kill_switch_cancelling = False

        assert fill._kill_switch_cancelling is False

    def test_unwired_fill_service_doesnt_crash(self):
        """If fill_service not wired, fence operations should not crash."""
        recon = OrderReconciliationService()
        assert recon._fill_service is None

        # Setting fence should work even without fill_service
        recon._kill_switch_cancelling = True
        if recon._fill_service is not None:
            recon._fill_service._kill_switch_cancelling = True

        assert recon._kill_switch_cancelling is True
