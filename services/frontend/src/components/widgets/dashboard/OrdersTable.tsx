import { useMemo, useState } from "react";
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  flexRender,
  type ColumnDef,
  type SortingState,
} from "@tanstack/react-table";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useOrders } from "@/hooks/queries/useTrading";
import { formatISTTime, formatINR } from "@/lib/formatters";
import { cn } from "@/lib/utils";

interface Order {
  order_id: string;
  timestamp: string | number;
  symbol: string;
  side: string;
  order_type: string;
  quantity: number;
  price: number;
  status: string;
}

const STATUS_STYLES: Record<string, { className: string; label: string }> = {
  FILLED: { className: "bg-[var(--color-profit)] text-white", label: "FILLED" },
  COMPLETE: { className: "bg-[var(--color-profit)] text-white", label: "FILLED" },
  PENDING: { className: "bg-[var(--color-warn)] text-black", label: "PENDING" },
  OPEN: { className: "bg-[var(--color-warn)] text-black", label: "OPEN" },
  REJECTED: { className: "bg-[var(--color-loss)] text-white", label: "REJECTED" },
  CANCELLED: { className: "bg-[var(--color-text-muted)] text-white", label: "CANCELLED" },
  CANCELED: { className: "bg-[var(--color-text-muted)] text-white", label: "CANCELLED" },
};

const columns: ColumnDef<Order>[] = [
  {
    accessorKey: "timestamp",
    header: "Time",
    cell: (info) => (
      <span className="font-mono text-[var(--color-text-secondary)]">
        {formatISTTime(info.getValue() as string | number)}
      </span>
    ),
  },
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
        <span
          className={cn(
            "font-mono text-xs font-medium",
            side === "BUY"
              ? "text-[var(--color-profit)]"
              : "text-[var(--color-loss)]",
          )}
        >
          {side}
        </span>
      );
    },
  },
  {
    accessorKey: "order_type",
    header: "Type",
    cell: (info) => (
      <span className="text-[var(--color-text-secondary)] text-xs uppercase">
        {String(info.getValue()).replace("MARKET", "MKT").replace("LIMIT", "LMT")}
      </span>
    ),
  },
  {
    accessorKey: "quantity",
    header: "Qty",
    cell: (info) => (
      <span className="font-mono">{Number(info.getValue())}</span>
    ),
  },
  {
    accessorKey: "price",
    header: "Price",
    cell: (info) => {
      const price = Number(info.getValue());
      return (
        <span className="font-mono">
          {price > 0 ? formatINR(price) : "--"}
        </span>
      );
    },
  },
  {
    accessorKey: "status",
    header: "Status",
    cell: (info) => {
      const status = String(info.getValue()).toUpperCase();
      const style = STATUS_STYLES[status] ?? {
        className: "bg-[var(--color-surface-3)] text-[var(--color-text-secondary)]",
        label: status,
      };
      return (
        <Badge className={cn("text-[10px] px-1.5 py-0", style.className)}>
          {style.label}
        </Badge>
      );
    },
  },
];

/**
 * OrdersTable — Latest 20 orders with status badges.
 * Data from useOrders() with 5s polling.
 */
export function OrdersTable() {
  const { data, isLoading, error } = useOrders({ limit: 20 });
  const [sorting, setSorting] = useState<SortingState>([]);

  const orders: Order[] = useMemo(() => {
    if (!data) return [];
    const raw = Array.isArray(data) ? data : (data as { orders?: Order[] }).orders ?? [];
    return (raw as Order[]).slice(0, 20);
  }, [data]);

  const table = useReactTable({
    data: orders,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  if (isLoading) {
    return (
      <div className="p-3 space-y-2" data-testid="orders-table-loading">
        {Array.from({ length: 5 }).map((_, i) => (
          <Skeleton key={i} className="h-8 w-full bg-[var(--color-surface-2)]" />
        ))}
      </div>
    );
  }

  if (error && !data) {
    return (
      <div
        className="flex items-center justify-center h-full text-[var(--color-text-muted)] text-sm p-4"
        data-testid="orders-table-error"
      >
        Failed to load orders
      </div>
    );
  }

  if (orders.length === 0) {
    return (
      <div
        className="flex items-center justify-center h-full text-[var(--color-text-muted)] text-sm p-4"
        data-testid="orders-table-empty"
      >
        No orders today
      </div>
    );
  }

  return (
    <div className="overflow-auto h-full" data-testid="orders-table">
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
