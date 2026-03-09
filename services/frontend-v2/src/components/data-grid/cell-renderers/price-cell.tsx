import { usePriceFlash } from "@/hooks/use-price-flash";
import { formatINRDecimal } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { ICellRendererParams } from "ag-grid-community";

export function PriceCell(props: ICellRendererParams) {
  const value = props.value as number;
  const flash = usePriceFlash(value);

  return (
    <span className={cn(
      "font-mono",
      flash === "up" && "animate-price-flash-up",
      flash === "down" && "animate-price-flash-down",
    )}>
      {formatINRDecimal(value)}
    </span>
  );
}
