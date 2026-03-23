import { useMemo } from "react";
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  flexRender,
  type ColumnDef,
  type SortingState,
} from "@tanstack/react-table";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { PriceFlash } from "@/components/trading/PriceFlash";
import { usePositions } from "@/hooks/queries/useTrading";
import { formatINR, formatPercent } from "@/lib/formatters";
import { cn } from "@/lib/utils";

interface Position {
  symbol: string;
  side: string;
  quantity: number;
  avg_entry_price: number;
  current_price: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number;
  strategy_id: string;
}

const columns: ColumnDef<Position>[] = [
  {
    accessorKey: "symbol",
    header: "Symbol",
    cell: (info) => (
      <span className="font-mono text-[var(--color-text-primary)]">
        {String(info.getValue()).replace("NSE:", "")}
      </span>
    ),
  },
  {
    accessorKey: "side",
    header: "Side",
    cell: (info) => {
      const side = String(info.getValue()).toUpperCase();
      return (
        <Badge
          className={cn(
            "text-[10px] px-1.5 py-0",
            side === "LONG" || side === "BUY"
              ? "bg-[var(--color-profit)] text-white"
              : "bg-[var(--color-loss)] text-white",
          )}
        >
          {side === "BUY" ? "LONG" : side === "SELL" ? "SHORT" : side}
        </Badge>
      );
    },
  },
  {
    accessorKey: "quantity",
    header: "Qty",
    cell: (info) => (
      <span className="font-mono">{Number(info.getValue())}</span>
    ),
  },
  {
    accessorKey: "avg_entry_price",
    header: "Entry",
    cell: (info) => (
      <span className="font-mono">{formatINR(Number(info.getValue()))}</span>
    ),
  },
  {
    accessorKey: "current_price",
    header: "Current",
    cell: (info) => (
      <PriceFlash
        value={Number(info.getValue())}
        format={formatINR}
        className="font-mono"
      />
    ),
  },
  {
    accessorKey: "unrealized_pnl",
    header: "Unreal. P&L",
    cell: (info) => {
      const pnl = Number(info.getValue());
      const pct = (info.row.original as Position).unrealized_pnl_pct;
      return (
        <div className="text-right">
          <span
            className={cn(
              "font-mono text-sm",
              pnl >= 0
                ? "text-[var(--color-profit)]"
                : "text-[var(--color-loss)]",
            )}
          >
            {pnl >= 0 ? "+" : ""}
            {formatINR(pnl)}
          </span>
          <span className="text-[var(--color-text-muted)] text-xs ml-1">
            ({formatPercent(pct)})
          </span>
        </div>
      );
    },
  },
  {
    accessorKey: "strategy_id",
    header: "Strategy",
    cell: (info) => (
      <span className="text-xs text-[var(--color-text-secondary)] truncate max-w-[100px] block">
        {String(info.getValue())}
      </span>
    ),
  },
];

/**
 * PositionsTable — Live positions with unrealized P&L.
 * Data from usePositions() with 5s polling.
 */
export function PositionsTable() {
  const { data, isLoading, error } = usePositions();
  const [sorting, setSorting] = useState<SortingState>([]);

  const positions: Position[] = useMemo(() => {
    if (!data) return [];
    const raw = Array.isArray(data) ? data : (data as { positions?: Position[] }).positions ?? [];
    return raw as Position[];
  }, [data]);

  const table = useReactTable({
    data: positions,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  if (isLoading) {
    return (
      <div className="p-3 space-y-2" data-testid="positions-table-loading">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-8 w-full bg-[var(--color-surface-2)]" />
        ))}
      </div>
    );
  }

  if (error && !data) {
    return (
      <div
        className="flex items-center justify-center h-full text-[var(--color-text-muted)] text-sm p-4"
        data-testid="positions-table-error"
      >
        Failed to load positions
      </div>
    );
  }

  if (positions.length === 0) {
    return (
      <div
        className="flex items-center justify-center h-full text-[var(--color-text-muted)] text-sm p-4"
        data-testid="positions-table-empty"
      >
        No open positions
      </div>
    );
  }

  return (
    <div className="overflow-auto h-full" data-testid="positions-table">
      <table className="w-full text-xs">
        <thead>
          {table.getHeaderGroups().map((headerGroup) => (
            <tr
              key={headerGroup.id}
              className="border-b border-[var(--color-surface-3)]"
            >
              {headerGroup.headers.map((header) => (
                <th
                  key={header.id}
                  className={cn(
                    "px-3 py-2 text-left text-[var(--color-text-secondary)] uppercase tracking-wider font-medium",
                    header.column.getCanSort() && "cursor-pointer select-none",
                  )}
                  onClick={header.column.getToggleSortingHandler()}
                >
                  {header.isPlaceholder
                    ? null
                    : flexRender(
                        header.column.columnDef.header,
                        header.getContext(),
                      )}
                  {header.column.getIsSorted() === "asc" && " \u2191"}
                  {header.column.getIsSorted() === "desc" && " \u2193"}
                </th>
              ))}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map((row) => (
            <tr
              key={row.id}
              className="border-b border-[var(--color-surface-3)] hover:bg-[rgba(255,255,255,0.03)]"
            >
              {row.getVisibleCells().map((cell) => (
                <td key={cell.id} className="px-3 py-2">
                  {flexRender(cell.column.columnDef.cell, cell.getContext())}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
