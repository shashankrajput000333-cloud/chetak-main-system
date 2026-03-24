import { Button } from "@/components/ui/button";

const TIMEFRAMES = ["1m", "5m", "15m", "1h", "1D"] as const;

interface ChartToolbarProps {
  symbol: string;
  timeframe: string;
  onTimeframeChange: (tf: string) => void;
}

export function ChartToolbar({ symbol, timeframe, onTimeframeChange }: ChartToolbarProps) {
  return (
    <div className="flex items-center justify-between px-3 py-1.5 border-b border-[var(--color-border)]">
      <span className="text-xs font-mono font-medium text-[var(--color-text-secondary)]">
        {symbol}
      </span>
      <div className="flex items-center gap-1">
        {TIMEFRAMES.map((tf) => (
          <Button
            key={tf}
            variant={timeframe === tf ? "default" : "ghost"}
            size="xs"
            className={
              timeframe === tf
                ? "bg-[var(--color-primary)] text-white"
                : "text-[var(--color-text-muted)]"
            }
            onClick={() => onTimeframeChange(tf)}
          >
            {tf}
          </Button>
        ))}
      </div>
    </div>
  );
}
