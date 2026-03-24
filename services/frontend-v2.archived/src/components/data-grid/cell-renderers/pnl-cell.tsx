import { formatPnL } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { ICellRendererParams } from "ag-grid-community";

export function PnLCell(props: ICellRendererParams) {
  const value = props.value as number;
  return (
    <span className={cn(
      "font-mono",
      value > 0 && "text-[var(--color-profit)]",
      value < 0 && "text-[var(--color-loss)]",
    )}>
      {formatPnL(value)}
    </span>
  );
}
