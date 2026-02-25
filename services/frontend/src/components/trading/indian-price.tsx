import { cn } from "@/lib/utils";
import { formatINR, formatINRDecimal, formatCompact } from "@/lib/formatters";

interface IndianPriceProps {
  value: number;
  decimals?: number;
  compact?: boolean;
  className?: string;
}

export function IndianPrice({
  value,
  decimals = 0,
  compact = false,
  className,
}: IndianPriceProps) {
  let display: string;
  if (compact) {
    display = `₹${formatCompact(value)}`;
  } else if (decimals > 0) {
    display = formatINRDecimal(value);
  } else {
    display = formatINR(value);
  }

  return (
    <span className={cn("font-mono-price", className)}>{display}</span>
  );
}
