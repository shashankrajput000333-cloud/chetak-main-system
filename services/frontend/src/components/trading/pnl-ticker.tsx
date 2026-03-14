import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";

interface TickerItem {
  symbol: string;
  pnl: number;
}

interface PnlTickerProps {
  items: TickerItem[];
  className?: string;
}

export function PnlTicker({ items, className }: PnlTickerProps) {
  if (items.length === 0) return null;

  // Duplicate items to create seamless scroll
  const display = [...items, ...items];

  return (
    <div
      className={cn(
        "overflow-hidden rounded-lg border border-border bg-card/50",
        className,
      )}
      data-testid="pnl-ticker"
    >
      <div className="pnl-ticker-track flex items-center gap-6 whitespace-nowrap px-4 py-1.5">
        {display.map((item, i) => (
          <span key={`${item.symbol}-${i}`} className="inline-flex items-center gap-1.5 text-xs">
            <span className="font-medium text-foreground">{item.symbol}</span>
            <span
              className={cn(
                "font-mono-price font-semibold",
                item.pnl >= 0 ? "text-profit" : "text-loss",
              )}
            >
              {item.pnl >= 0 ? "+" : ""}
              {formatINR(item.pnl)}
            </span>
          </span>
        ))}
      </div>
    </div>
  );
}
