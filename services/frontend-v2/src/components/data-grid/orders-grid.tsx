import { useMemo } from "react";
import { BaseGrid } from "./base-grid";
import { PriceCell } from "./cell-renderers/price-cell";
import { PnLCell } from "./cell-renderers/pnl-cell";
import { StatusBadge } from "./cell-renderers/status-badge";
import { SideCell } from "./cell-renderers/side-cell";
import { formatISTTime } from "@/lib/formatters";
import type { Order } from "@/types/trading";
import type { ColDef } from "ag-grid-community";

interface OrdersGridProps {
  orders: Order[];
}

export function OrdersGrid({ orders }: OrdersGridProps) {
  const columnDefs = useMemo<ColDef<Order>[]>(() => [
    { field: "symbol", headerName: "Symbol", width: 120, pinned: "left" },
    { field: "side", headerName: "Side", width: 70, cellRenderer: SideCell },
    { field: "quantity", headerName: "Qty", width: 70, type: "numericColumn" },
    { field: "price", headerName: "Price", width: 100, cellRenderer: PriceCell },
    { field: "order_type", headerName: "Type", width: 80 },
    { field: "status", headerName: "Status", width: 100, cellRenderer: StatusBadge },
    { field: "strategy_id", headerName: "Strategy", width: 140 },
    { field: "filled_quantity", headerName: "Filled", width: 70, type: "numericColumn" },
    { field: "avg_fill_price", headerName: "Avg Fill", width: 100, cellRenderer: PriceCell },
    { field: "fees", headerName: "Fees", width: 80, cellRenderer: PnLCell },
    {
      field: "created_at",
      headerName: "Time",
      width: 100,
      valueFormatter: (p) => p.value ? formatISTTime(p.value) : "",
    },
  ], []);

  return <BaseGrid<Order> rowData={orders} columnDefs={columnDefs} />;
}
