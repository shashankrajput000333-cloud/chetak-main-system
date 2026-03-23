import { cn } from "@/lib/utils";
import { formatINR, formatCompact } from "@/lib/formatters";

interface PnlDisplayProps {
  value: number;
  label?: string;
  showSign?: boolean;
  compact?: boolean;
  className?: string;
}

export function PnlDisplay({
  value,
  label,
  showSign = true,
  compact = false,
  className,
}: PnlDisplayProps) {
  const isProfit = value > 0;
  const isLoss = value < 0;
  const formatted = compact ? formatCompact(value) : formatINR(value);
  const display = showSign && isProfit ? `+${formatted}` : formatted;

  return (
    <div className={cn("flex flex-col", className)}>
      {label && (
        <span className="text-xs text-muted-foreground">{label}</span>
      )}
      <span
        className={cn(
          "font-mono-price font-semibold",
          isProfit && "text-profit",
          isLoss && "text-loss",
          !isProfit && !isLoss && "text-muted-foreground",
        )}
      >
        {display}
      </span>
    </div>
  );
}
