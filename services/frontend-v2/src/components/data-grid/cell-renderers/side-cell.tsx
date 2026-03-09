import { cn } from "@/lib/utils";
import type { ICellRendererParams } from "ag-grid-community";

export function SideCell(props: ICellRendererParams) {
  const side = String(props.value ?? "").toUpperCase();
  return (
    <span className={cn(
      "font-semibold text-xs",
      side === "BUY" && "text-[var(--color-buy)]",
      side === "SELL" && "text-[var(--color-sell)]",
    )}>
      {side}
    </span>
  );
}
