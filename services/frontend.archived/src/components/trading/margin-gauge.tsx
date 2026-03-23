/**
 * SEBI Margin Gauge — circular progress showing margin utilization.
 * Color thresholds: green (<60%), yellow (60-80%), red (>80%).
 */
import { cn } from "@/lib/utils";
import { formatCompact } from "@/lib/formatters";

interface MarginGaugeProps {
  used: number;
  total: number;
  className?: string;
}

export function MarginGauge({ used, total, className }: MarginGaugeProps) {
  const pct = total > 0 ? (used / total) * 100 : 0;
  const available = total - used;
  const radius = 40;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference - (Math.min(pct, 100) / 100) * circumference;

  const color =
    pct >= 80 ? "text-loss" : pct >= 60 ? "text-warn" : "text-profit";
  const strokeColor =
    pct >= 80 ? "#ef4444" : pct >= 60 ? "#f59e0b" : "#10b981";

  return (
    <div className={cn("flex items-center gap-4", className)}>
      {/* SVG circular gauge */}
      <div className="relative h-24 w-24 shrink-0">
        <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90">
          <circle
            cx="50"
            cy="50"
            r={radius}
            fill="none"
            stroke="currentColor"
            strokeWidth="8"
            className="text-[var(--color-surface-700)]"
          />
          <circle
            cx="50"
            cy="50"
            r={radius}
            fill="none"
            stroke={strokeColor}
            strokeWidth="8"
            strokeDasharray={circumference}
            strokeDashoffset={dashOffset}
            strokeLinecap="round"
            style={{ transition: "stroke-dashoffset 0.5s ease" }}
          />
        </svg>
        <div className="absolute inset-0 flex items-center justify-center">
          <span className={cn("font-mono text-lg font-bold tabular-nums", color)}>
            {pct.toFixed(0)}%
          </span>
        </div>
      </div>

      {/* Labels */}
      <div className="space-y-1 text-xs">
        <div>
          <span className="text-muted-foreground">Total: </span>
          <span className="font-mono font-medium">{formatCompact(total)}</span>
        </div>
        <div>
          <span className="text-muted-foreground">Used: </span>
          <span className={cn("font-mono font-medium", color)}>
            {formatCompact(used)}
          </span>
        </div>
        <div>
          <span className="text-muted-foreground">Available: </span>
          <span className="font-mono font-medium text-foreground">
            {formatCompact(available)}
          </span>
        </div>
      </div>
    </div>
  );
}
