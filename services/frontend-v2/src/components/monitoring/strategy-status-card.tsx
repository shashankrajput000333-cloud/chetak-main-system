import { cn } from "@/lib/utils";
import { formatPnL } from "@/lib/formatters";

interface StrategyStatusCardProps {
  name: string;
  status: "running" | "paused" | "error" | "stopped";
  todayPnl: number;
  todayTrades: number;
  onClick?: () => void;
}

export function StrategyStatusCard({ name, status, todayPnl, todayTrades, onClick }: StrategyStatusCardProps) {
  const statusColors = {
    running: "bg-[var(--color-success)]",
    paused: "bg-[var(--color-warn)]",
    error: "bg-[var(--color-error)]",
    stopped: "bg-[var(--color-text-muted)]",
  };

  return (
    <button
      onClick={onClick}
      className="bg-[var(--color-surface-1)] border border-[var(--color-border)] rounded-lg p-3 text-left hover:bg-[var(--color-surface-2)] transition-colors w-full"
    >
      <div className="flex items-center justify-between mb-2">
        <span className="text-sm font-medium text-[var(--color-text-primary)] truncate">{name}</span>
        <span className={cn("w-2 h-2 rounded-full", statusColors[status])} />
      </div>
      <div className="flex items-center justify-between text-xs">
        <span className={cn(
          "font-mono",
          todayPnl > 0 ? "text-[var(--color-profit)]" : todayPnl < 0 ? "text-[var(--color-loss)]" : "text-[var(--color-text-secondary)]",
        )}>
          {formatPnL(todayPnl)}
        </span>
        <span className="text-[var(--color-text-muted)]">{todayTrades} trades</span>
      </div>
    </button>
  );
}
