import { useMemo } from "react";
import { BaseGrid } from "./base-grid";
import { SideCell } from "./cell-renderers/side-cell";
import { formatISTTime } from "@/lib/formatters";
import type { Signal } from "@/types/trading";
import type { ColDef } from "ag-grid-community";

interface SignalsGridProps {
  signals: Signal[];
}

export function SignalsGrid({ signals }: SignalsGridProps) {
  const columnDefs = useMemo<ColDef<Signal>[]>(() => [
    { field: "symbol", headerName: "Symbol", width: 120 },
    { field: "side", headerName: "Side", width: 70, cellRenderer: SideCell },
    { field: "confidence", headerName: "Confidence", width: 100, valueFormatter: (p) => `${(Number(p.value) * 100).toFixed(0)}%` },
    { field: "strategy_name", headerName: "Strategy", width: 140 },
    { field: "timestamp", headerName: "Time", width: 100, valueFormatter: (p) => p.value ? formatISTTime(p.value) : "" },
  ], []);

  return <BaseGrid<Signal> rowData={signals} columnDefs={columnDefs} />;
}
