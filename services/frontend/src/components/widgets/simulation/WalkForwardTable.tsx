import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { useSimulationStore } from "./useSimulationStore";
import type { WalkForwardWindow } from "./types";

const CONCLUSION_CONFIG: Record<
  string,
  { label: string; variant: "default" | "outline"; className: string }
> = {
  robust: {
    label: "Robust",
    variant: "default",
    className: "bg-[var(--color-profit)]/20 text-[var(--color-profit)] border-[var(--color-profit)]/30",
  },
  weak: {
    label: "Weak",
    variant: "outline",
    className: "bg-[var(--color-warn)]/20 text-[var(--color-warn)] border-[var(--color-warn)]/30",
  },
  overfit: {
    label: "Overfit",
    variant: "outline",
    className: "bg-[var(--color-loss)]/20 text-[var(--color-loss)] border-[var(--color-loss)]/30",
  },
};

/**
 * WalkForwardTable -- Walk-forward validation results.
 * Columns: Window #, IS Sharpe, OOS Sharpe, Degradation %, Conclusion.
 * Footer: average degradation across all windows.
 */
export function WalkForwardTable() {
  const result = useSimulationStore((s) => s.backtestResult);
  const isRunning = useSimulationStore((s) => s.isRunning);

  const windows: WalkForwardWindow[] = result?.walk_forward ?? [];

  const avgDegradation =
    windows.length > 0
      ? windows.reduce((acc, w) => acc + w.degradation_pct, 0) / windows.length
      : 0;

  return (
    <div className="p-3 h-full" data-testid="walk-forward-widget">
      <ChartWrapper
        isLoading={isRunning}
        isEmpty={windows.length === 0}
        heightClass="h-full"
        testId="walk-forward-table"
      >
        <div className="overflow-auto h-full">
          <table className="w-full text-xs" data-testid="wf-table">
            <thead className="sticky top-0 bg-[var(--color-surface-1)]">
              <tr className="border-b border-[var(--color-surface-3)]">
                <th className="text-left py-2 px-3 text-[var(--color-text-muted)] font-medium">
                  Window
                </th>
                <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium font-mono">
                  IS Sharpe
                </th>
                <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium font-mono">
                  OOS Sharpe
                </th>
                <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium font-mono">
                  Degradation
                </th>
                <th className="text-center py-2 px-3 text-[var(--color-text-muted)] font-medium">
                  Result
                </th>
              </tr>
            </thead>
            <tbody>
              {windows.map((w) => {
                const cfg = CONCLUSION_CONFIG[w.conclusion] ?? CONCLUSION_CONFIG.weak;
                return (
                  <tr
                    key={w.window}
                    className="border-b border-[var(--color-surface-3)] hover:bg-white/[0.03] transition-colors"
                  >
                    <td className="py-2 px-3 font-mono text-[var(--color-text-primary)]">
                      #{w.window}
                    </td>
                    <td className="text-right py-2 px-3 font-mono text-[var(--color-text-primary)]">
                      {w.is_sharpe.toFixed(3)}
                    </td>
                    <td
                      className={cn(
                        "text-right py-2 px-3 font-mono",
                        w.oos_sharpe >= 0
                          ? "text-[var(--color-profit)]"
                          : "text-[var(--color-loss)]",
                      )}
                    >
                      {w.oos_sharpe.toFixed(3)}
                    </td>
                    <td
                      className={cn(
                        "text-right py-2 px-3 font-mono",
                        w.degradation_pct > 50
                          ? "text-[var(--color-loss)]"
                          : w.degradation_pct > 25
                            ? "text-[var(--color-warn)]"
                            : "text-[var(--color-profit)]",
                      )}
                    >
                      {w.degradation_pct.toFixed(1)}%
                    </td>
                    <td className="text-center py-2 px-3">
                      <Badge
                        variant={cfg.variant}
                        className={cn("text-[10px] font-mono", cfg.className)}
                      >
                        {cfg.label}
                      </Badge>
                    </td>
                  </tr>
                );
              })}
            </tbody>
            {windows.length > 0 && (
              <tfoot>
                <tr className="border-t-2 border-[var(--color-surface-3)]">
                  <td
                    colSpan={3}
                    className="py-2 px-3 text-[var(--color-text-secondary)] font-medium"
                  >
                    Average Degradation
                  </td>
                  <td
                    className={cn(
                      "text-right py-2 px-3 font-mono font-medium",
                      avgDegradation > 50
                        ? "text-[var(--color-loss)]"
                        : avgDegradation > 25
                          ? "text-[var(--color-warn)]"
                          : "text-[var(--color-profit)]",
                    )}
                    data-testid="wf-avg-degradation"
                  >
                    {avgDegradation.toFixed(1)}%
                  </td>
                  <td />
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      </ChartWrapper>
    </div>
  );
}
