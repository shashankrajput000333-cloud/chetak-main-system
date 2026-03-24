import { useMemo } from "react";
import type { ColDef } from "ag-grid-community";
import { BaseGrid } from "@/components/data-grid/base-grid";
import { PnLCell } from "@/components/data-grid/cell-renderers/pnl-cell";
import { formatPercent } from "@/lib/formatters";
import { useTab } from "@/hooks/use-tab";
import type { ByStrategyResponse, ByStrategyEntry } from "@/types/analytics";

interface StrategyPerformanceTableProps {
  data: ByStrategyResponse;
}

export function StrategyPerformanceTable({ data }: StrategyPerformanceTableProps) {
  const { openStrategy } = useTab();

  const columnDefs = useMemo<ColDef<ByStrategyEntry>[]>(
    () => [
      {
        headerName: "Strategy ID",
        field: "strategy_id",
        flex: 2,
        minWidth: 150,
      },
      {
        headerName: "Total P&L",
        field: "total_pnl",
        flex: 1,
        minWidth: 110,
        cellRenderer: (p: { value: number }) => PnLCell(p as never),
      },
      {
        headerName: "Trades",
        field: "trade_count",
        flex: 1,
        minWidth: 80,
      },
      {
        headerName: "Win Rate",
        field: "win_rate",
        flex: 1,
        minWidth: 90,
        valueFormatter: (p) => formatPercent(p.value ?? 0),
      },
      {
        headerName: "Sharpe",
        field: "sharpe",
        flex: 1,
        minWidth: 80,
        valueFormatter: (p) => (p.value ?? 0).toFixed(2),
      },
      {
        headerName: "Max Drawdown",
        field: "max_drawdown_pct",
        flex: 1,
        minWidth: 110,
        cellRenderer: (p: { value: number }) => {
          const val = p.value ?? 0;
          return (
            <span className="font-mono text-[var(--color-loss)]">
              {formatPercent(-Math.abs(val))}
            </span>
          );
        },
      },
    ],
    [],
  );

  return (
    <BaseGrid<ByStrategyEntry>
      rowData={data.strategies}
      columnDefs={columnDefs}
      onRowClicked={(e) => {
        if (e.data?.strategy_id) {
          openStrategy(e.data.strategy_id);
        }
      }}
      className="cursor-pointer"
    />
  );
}
