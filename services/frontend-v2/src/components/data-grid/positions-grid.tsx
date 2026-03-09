import { useMemo } from "react";
import { BaseGrid } from "./base-grid";
import { PriceCell } from "./cell-renderers/price-cell";
import { PnLCell } from "./cell-renderers/pnl-cell";
import { SideCell } from "./cell-renderers/side-cell";
import type { Position } from "@/types/trading";
import type { ColDef } from "ag-grid-community";

interface PositionsGridProps {
  positions: Position[];
  onClose?: (symbol: string) => void;
}

export function PositionsGrid({ positions }: PositionsGridProps) {
  const columnDefs = useMemo<ColDef<Position>[]>(() => [
    { field: "symbol", headerName: "Symbol", width: 120, pinned: "left" },
    { field: "side", headerName: "Side", width: 70, cellRenderer: SideCell },
    { field: "quantity", headerName: "Qty", width: 70, type: "numericColumn" },
    { field: "avg_entry_price", headerName: "Entry", width: 100, cellRenderer: PriceCell },
    { field: "ltp", headerName: "LTP", width: 100, cellRenderer: PriceCell },
    { field: "pnl", headerName: "P&L", width: 100, cellRenderer: PnLCell },
    { field: "pnl_percent", headerName: "P&L %", width: 80, valueFormatter: (p) => p.value != null ? `${Number(p.value).toFixed(2)}%` : "" },
    { field: "strategy_id", headerName: "Strategy", width: 140 },
  ], []);

  return <BaseGrid<Position> rowData={positions} columnDefs={columnDefs} />;
}
