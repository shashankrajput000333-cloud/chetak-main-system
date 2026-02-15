"""Trade log export for SEBI compliance.

Exports all order/trade records as CSV or Excel with:
  - Order ID, timestamp, symbol, exchange, side, qty, price
  - Broker, strategy, status, fill timestamp, fill price
  - Charges breakdown (brokerage, STT, exchange, GST, stamp, SEBI)
"""
from __future__ import annotations

import csv
import io
import logging
from dataclasses import dataclass, field
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class TradeRecord:
    """Single trade record for export."""

    order_id: str = ""
    trade_id: str = ""
    timestamp: str = ""         # ISO 8601
    fill_timestamp: str = ""
    symbol: str = ""
    exchange: str = "NSE"
    segment: str = "EQ"         # EQ, FO, CD
    side: str = ""              # BUY / SELL
    quantity: int = 0
    order_price: float = 0.0
    fill_price: float = 0.0
    order_type: str = "MARKET"  # MARKET, LIMIT, SL, SLM
    product_type: str = "MIS"   # MIS, CNC, NRML
    status: str = ""            # FILLED, CANCELLED, REJECTED
    broker: str = ""
    strategy_id: str = ""
    strategy_name: str = ""
    # Charges
    brokerage: float = 0.0
    stt: float = 0.0
    exchange_charges: float = 0.0
    gst: float = 0.0
    sebi_fee: float = 0.0
    stamp_duty: float = 0.0
    total_charges: float = 0.0
    # Net
    net_value: float = 0.0


class TradeExporter:
    """Export trade logs to CSV / Excel format."""

    _COLUMNS = [
        "order_id", "trade_id", "timestamp", "fill_timestamp",
        "symbol", "exchange", "segment", "side",
        "quantity", "order_price", "fill_price",
        "order_type", "product_type", "status",
        "broker", "strategy_id", "strategy_name",
        "brokerage", "stt", "exchange_charges",
        "gst", "sebi_fee", "stamp_duty", "total_charges",
        "net_value",
    ]

    def __init__(self, trades: list[TradeRecord] | None = None):
        self._trades: list[TradeRecord] = list(trades or [])

    def add_trade(self, trade: TradeRecord) -> None:
        self._trades.append(trade)

    def add_trades(self, trades: list[TradeRecord]) -> None:
        self._trades.extend(trades)

    @property
    def count(self) -> int:
        return len(self._trades)

    def to_csv(self) -> str:
        """Export all trades to CSV string."""
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=self._COLUMNS)
        writer.writeheader()
        for t in self._trades:
            row = {col: getattr(t, col, "") for col in self._COLUMNS}
            writer.writerow(row)
        return buf.getvalue()

    def to_csv_bytes(self) -> bytes:
        """Export as UTF-8 encoded CSV bytes (for HTTP response)."""
        return self.to_csv().encode("utf-8")

    def filter_by_date_range(self, start: str, end: str) -> "TradeExporter":
        """Return new exporter filtered to date range (ISO 8601 strings)."""
        filtered = [
            t for t in self._trades
            if start <= (t.timestamp or "") <= end
        ]
        return TradeExporter(filtered)

    def filter_by_strategy(self, strategy_id: str) -> "TradeExporter":
        filtered = [t for t in self._trades if t.strategy_id == strategy_id]
        return TradeExporter(filtered)

    def filter_by_symbol(self, symbol: str) -> "TradeExporter":
        filtered = [t for t in self._trades if t.symbol == symbol]
        return TradeExporter(filtered)

    def summary(self) -> dict:
        """SEBI-compliant summary statistics."""
        total_buy_value = sum(t.fill_price * t.quantity for t in self._trades if t.side == "BUY")
        total_sell_value = sum(t.fill_price * t.quantity for t in self._trades if t.side == "SELL")
        total_charges = sum(t.total_charges for t in self._trades)
        total_trades = len(self._trades)
        buy_trades = sum(1 for t in self._trades if t.side == "BUY")
        sell_trades = sum(1 for t in self._trades if t.side == "SELL")
        unique_symbols = len(set(t.symbol for t in self._trades))

        return {
            "total_trades": total_trades,
            "buy_trades": buy_trades,
            "sell_trades": sell_trades,
            "total_buy_value": round(total_buy_value, 2),
            "total_sell_value": round(total_sell_value, 2),
            "total_charges": round(total_charges, 2),
            "charge_breakdown": {
                "brokerage": round(sum(t.brokerage for t in self._trades), 2),
                "stt": round(sum(t.stt for t in self._trades), 2),
                "exchange_charges": round(sum(t.exchange_charges for t in self._trades), 2),
                "gst": round(sum(t.gst for t in self._trades), 2),
                "sebi_fee": round(sum(t.sebi_fee for t in self._trades), 2),
                "stamp_duty": round(sum(t.stamp_duty for t in self._trades), 2),
            },
            "unique_symbols": unique_symbols,
            "period_start": min((t.timestamp for t in self._trades), default=""),
            "period_end": max((t.timestamp for t in self._trades), default=""),
        }
