import { useRiskMetrics } from "@/hooks/queries/useRisk";
import { Skeleton } from "@/components/ui/skeleton";
import { formatINR } from "@/lib/formatters";
import { cn } from "@/lib/utils";

interface DailyLossData {
  daily_pnl?: number;
  daily_loss_limit?: number;
}

/**
 * Get color class based on usage percentage.
 * Green < 50%, Amber 50-80%, Red > 80%.
 */
function getBarColor(pct: number): string {
  if (pct >= 80) return "var(--color-loss)";
  if (pct >= 50) return "#f59e0b";
  return "var(--color-profit)";
}

function getBarBg(pct: number): string {
  if (pct >= 80) return "rgba(255, 23, 68, 0.15)";
  if (pct >= 50) return "rgba(245, 158, 11, 0.15)";
  return "rgba(0, 200, 83, 0.15)";
}

function getStatusLabel(pct: number): string {
  if (pct >= 80) return "CRITICAL";
  if (pct >= 50) return "WARNING";
  return "SAFE";
}

/**
 * DailyLossProgress -- Progress bar showing daily loss vs configured limit.
 *
 * Green < 50%, Amber 50-80%, Red > 80%.
 * Shows current daily loss and limit in INR.
 * Data from useRiskMetrics() (refreshed every 5s).
 */
export function DailyLossProgress() {
  const { data, isLoading, error } = useRiskMetrics();

  if (isLoading) {
    return (
      <div className="p-4 space-y-3" data-testid="daily-loss-loading">
        <Skeleton className="h-4 w-32 bg-[var(--color-surface-2)]" />
        <Skeleton className="h-6 w-full bg-[var(--color-surface-2)]" />
        <Skeleton className="h-4 w-48 bg-[var(--color-surface-2)]" />
      </div>
    );
  }

  if (error && !data) {
    return (
      <div
        className="flex items-center justify-center h-full text-[var(--color-text-muted)] text-sm p-4"
        data-testid="daily-loss-error"
      >
        Failed to load loss data
      </div>
    );
  }

  const metrics = data as DailyLossData | undefined;
  const dailyPnl = metrics?.daily_pnl ?? 0;
  const lossLimit = metrics?.daily_loss_limit ?? 5000;

  // Loss is shown as positive consumption of the limit
  const currentLoss = Math.max(0, -dailyPnl);
  const pct = lossLimit > 0 ? Math.min(100, (currentLoss / lossLimit) * 100) : 0;
  const barColor = getBarColor(pct);
  const barBg = getBarBg(pct);
  const status = getStatusLabel(pct);

  return (
    <div className="p-4 h-full flex flex-col justify-center" data-testid="daily-loss-progress">
      {/* Header with status */}
      <div className="flex items-center justify-between mb-3">
        <span className="text-xs text-[var(--color-text-secondary)] uppercase tracking-wider">
          Daily Loss
        </span>
        <span
          className="text-[10px] font-mono font-semibold px-2 py-0.5 rounded-full"
          style={{ color: barColor, backgroundColor: barBg }}
          data-testid="daily-loss-status"
        >
          {status}
        </span>
      </div>

      {/* Progress bar */}
      <div
        className="w-full h-3 rounded-full overflow-hidden"
        style={{ backgroundColor: "var(--color-surface-3)" }}
        data-testid="daily-loss-bar"
        role="progressbar"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className="h-full rounded-full transition-all duration-300"
          style={{
            width: `${pct}%`,
            backgroundColor: barColor,
          }}
        />
      </div>

      {/* Labels */}
      <div className="flex items-center justify-between mt-2">
        <span
          className={cn(
            "font-mono text-sm",
            dailyPnl < 0
              ? "text-[var(--color-loss)]"
              : "text-[var(--color-profit)]",
          )}
          data-testid="daily-loss-current"
        >
          {formatINR(currentLoss)} loss
        </span>
        <span
          className="font-mono text-xs text-[var(--color-text-muted)]"
          data-testid="daily-loss-limit"
        >
          / {formatINR(lossLimit)} limit
        </span>
      </div>

      {/* Percentage */}
      <div className="text-center mt-1">
        <span
          className="font-mono text-lg font-semibold"
          style={{ color: barColor }}
          data-testid="daily-loss-pct"
        >
          {pct.toFixed(1)}%
        </span>
      </div>
    </div>
  );
}
