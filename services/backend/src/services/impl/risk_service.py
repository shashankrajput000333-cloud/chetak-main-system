"""Concrete RiskService — VaR, stress testing, concentration, regime, OTR."""
from __future__ import annotations

import logging
from typing import Any

from ...core.error_handling import ExternalServiceError
from ..base import OTRStatus, RedisReader, RegimeInfo, RiskService

logger = logging.getLogger(__name__)


class RiskServiceImpl(RiskService):
    """Pure Q-Logic risk service.

    OMS gateway is accessed via a duck-typed protocol (not imported directly).
    Redis reads for regime/OTR flow through ``RedisReader``.
    """

    def __init__(
        self,
        oms_gateway: Any = None,  # LocalOMSGateway duck-typed
        redis_reader: RedisReader | None = None,
    ) -> None:
        self._gateway = oms_gateway
        self._redis = redis_reader

    async def compute_var(self, **params: Any) -> dict[str, Any]:
        positions = self._get_positions()
        if not positions:
            return {"var_95": 0.0, "var_99": 0.0, "positions": 0}

        try:
            from ...risk.portfolio_risk import PortfolioRiskEngine
            engine = PortfolioRiskEngine()
            engine.load_positions(positions)
            result = engine.compute_var(**params)
            return {
                "var_95": round(result.get("var_95", 0.0), 2),
                "var_99": round(result.get("var_99", 0.0), 2),
                "positions": len(positions),
                "method": result.get("method", "historical"),
            }
        except ImportError:
            logger.warning("PortfolioRiskEngine not available")
            return {"var_95": 0.0, "var_99": 0.0, "positions": len(positions)}
        except Exception:
            logger.warning("VaR computation failed", exc_info=True)
            raise ExternalServiceError("Risk engine")

    async def run_stress_test(self, scenarios: list[dict[str, Any]]) -> dict[str, Any]:
        positions = self._get_positions()
        if not positions:
            return {"scenarios": [], "max_loss": 0.0}

        try:
            from ...risk.portfolio_risk import PortfolioRiskEngine
            engine = PortfolioRiskEngine()
            engine.load_positions(positions)
            results = engine.run_stress_tests(scenarios)
            return {
                "scenarios": [
                    {
                        "name": s.get("name", ""),
                        "impact": round(s.get("impact", 0.0), 2),
                        "pnl_change": round(s.get("pnl_change", 0.0), 2),
                    }
                    for s in results
                ],
                "max_loss": round(min(s.get("pnl_change", 0.0) for s in results), 2) if results else 0.0,
            }
        except ImportError:
            return {"scenarios": [], "max_loss": 0.0}
        except Exception:
            logger.warning("Stress test failed", exc_info=True)
            raise ExternalServiceError("Risk engine")

    async def get_concentration(self) -> dict[str, Any]:
        positions = self._get_positions()
        if not positions:
            return {"hhi": 0.0, "top_positions": [], "total_positions": 0}

        try:
            from ...risk.portfolio_risk import PortfolioRiskEngine
            engine = PortfolioRiskEngine()
            engine.load_positions(positions)
            result = engine.check_concentration()
            return {
                "hhi": round(result.get("hhi", 0.0), 4),
                "top_positions": result.get("top_positions", []),
                "total_positions": len(positions),
            }
        except ImportError:
            return {"hhi": 0.0, "top_positions": [], "total_positions": len(positions)}

    async def get_correlations(self) -> dict[str, Any]:
        positions = self._get_positions()
        if not positions:
            return {"pairs": [], "avg_correlation": 0.0}

        try:
            from ...risk.portfolio_risk import PortfolioRiskEngine
            engine = PortfolioRiskEngine()
            engine.load_positions(positions)
            result = engine.compute_correlations()
            return {
                "pairs": result.get("pairs", []),
                "avg_correlation": round(result.get("avg_correlation", 0.0), 3),
            }
        except ImportError:
            return {"pairs": [], "avg_correlation": 0.0}

    async def get_regime(self) -> RegimeInfo:
        if self._redis is None:
            return RegimeInfo(regime="unknown", confidence=0.0, hurst=0.5)

        try:
            import orjson

            # Brain writes per-symbol regime: regime:state:{symbol} (DB 2, 300s TTL)
            # Use NIFTY50 as market-wide regime proxy
            raw = await self._redis.get(2, "regime:state:NSE:NIFTY50")
            if not raw:
                # Fallback: any available regime key
                keys = await self._redis.scan_keys(2, "regime:state:*")
                if keys:
                    raw = await self._redis.get(2, keys[0])

            if raw:
                data = orjson.loads(raw)
                return RegimeInfo(
                    regime=data.get("regime", "unknown"),
                    confidence=round(float(data.get("confidence", 0.0)), 3),
                    hurst=round(float(data.get("hurst", 0.5)), 3),
                    updated_at=data.get("updated_at", ""),
                )
        except Exception:
            logger.warning("get_regime Redis read failed", exc_info=True)

        return RegimeInfo(regime="unknown", confidence=0.0, hurst=0.5)

    async def get_otr(self) -> OTRStatus:
        """Compute Order-to-Trade Ratio from OMS gateway's live order cache.

        OTR = total_orders / max(filled_orders, 1).  SEBI limit is 50.
        Previously read from ``sentinel:otr`` Redis key which was never written.
        """
        if self._gateway is None:
            return OTRStatus(ratio=0.0, status="ok")

        try:
            orders = getattr(self._gateway, "_orders", {})
            total = len(orders)
            filled = sum(
                1 for o in orders.values()
                if getattr(o, "filled_qty", 0) > 0
            )
            ratio = round(total / max(filled, 1), 2) if total > 0 else 0.0

            if ratio >= 50:
                status = "critical"
            elif ratio >= 40:
                status = "warning"
            else:
                status = "ok"

            return OTRStatus(ratio=ratio, status=status, orders=total, trades=filled)
        except Exception:
            logger.warning("get_otr computation failed", exc_info=True)

        return OTRStatus(ratio=0.0, status="ok")

    async def get_risk_metrics(self) -> dict[str, Any]:
        """Aggregate risk snapshot -- regime, OTR, kill switch, daily P&L."""
        regime = await self.get_regime()
        otr = await self.get_otr()

        daily_pnl = 0.0
        if self._redis:
            raw = await self._redis.get(2, "engine:daily_pnl")
            if raw:
                try:
                    daily_pnl = float(raw)
                except (ValueError, TypeError):
                    pass

        ks_active = False
        if self._gateway:
            ks = getattr(self._gateway, "kill_switch", None)
            ks_active = getattr(ks, "is_active", False) if ks else False

        return {
            "daily_pnl": daily_pnl,
            "regime": regime.regime,
            "regime_confidence": regime.confidence,
            "hurst": regime.hurst,
            "otr": {
                "ratio": otr.ratio,
                "status": otr.status,
                "orders": otr.orders,
                "trades": otr.trades,
            },
            "kill_switch_active": ks_active,
        }

    # ── Private ────────────────────────────────────────────────────

    def _get_positions(self) -> list[dict[str, Any]]:
        """Extract positions from OMS gateway (duck-typed)."""
        if self._gateway is None:
            return []
        try:
            orders = getattr(self._gateway, "_orders", {})
            positions: list[dict[str, Any]] = []
            for order in orders.values():
                if getattr(order, "filled_qty", 0) > 0:
                    positions.append({
                        "symbol": order.symbol,
                        "quantity": order.filled_qty,
                        "side": order.side,
                        "avg_price": float(getattr(order, "avg_fill_price", 0)),
                    })
            return positions
        except Exception:
            return []
