import { useMemo } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { SparklineChart } from "@/components/charts/SparklineChart";
import { useStrategies } from "@/hooks/queries/useStrategies";
import { formatPnL } from "@/lib/formatters";
import { cn } from "@/lib/utils";

interface Strategy {
  id: string;
  name: string;
  type: string;
  is_active: boolean;
  status?: string;
  today_pnl?: number;
  pnl_history?: number[];
}

const STATUS_DOT: Record<string, string> = {
  active: "bg-[var(--color-profit)]",
  degraded: "bg-[var(--color-warn)]",
  disabled: "bg-[var(--color-loss)]",
  paused: "bg-[var(--color-warn)]",
  halted: "bg-[var(--color-loss)]",
};

/**
 * StrategyHealth — Grid of mini cards, one per active strategy.
 * Shows name, today's P&L, 7-day sparkline, status dot.
 */
export function StrategyHealth() {
  const { data, isLoading, error } = useStrategies();

  const strategies: Strategy[] = useMemo(() => {
    if (!data) return [];
    const raw = Array.isArray(data) ? data : (data as { strategies?: Strategy[] }).strategies ?? [];
    return (raw as Strategy[])
      .filter((s) => s.is_active)
      .sort((a, b) => (b.today_pnl ?? 0) - (a.today_pnl ?? 0));
  }, [data]);

  if (isLoading) {
    return (
      <div className="p-3 grid grid-cols-2 gap-2" data-testid="strategy-health-loading">
        {Array.from({ length: 6 }).map((_, i) => (
          <Skeleton key={i} className="h-16 w-full bg-[var(--color-surface-2)] rounded" />
        ))}
      </div>
    );
  }

  if (error && !data) {
    return (
      <div
        className="flex items-center justify-center h-full text-[var(--color-text-muted)] text-sm p-4"
        data-testid="strategy-health-error"
      >
        Failed to load strategies
      </div>
    );
  }

  if (strategies.length === 0) {
    return (
      <div
        className="flex items-center justify-center h-full text-[var(--color-text-muted)] text-sm p-4"
        data-testid="strategy-health-empty"
      >
        No active strategies
      </div>
    );
  }

  return (
    <div
      className="p-3 grid grid-cols-2 gap-2 overflow-auto h-full content-start"
      data-testid="strategy-health"
    >
      {strategies.map((strategy) => {
        const pnl = strategy.today_pnl ?? 0;
        const status = strategy.status ?? (strategy.is_active ? "active" : "disabled");
        const dotColor = STATUS_DOT[status] ?? STATUS_DOT.active;

        return (
          <Card
            key={strategy.id}
            className={cn(
              "bg-[var(--color-surface-1)] border-[var(--color-surface-3)]",
              "hover:bg-[rgba(255,255,255,0.03)] transition-colors duration-150",
            )}
            data-testid={`strategy-card-${strategy.id}`}
          >
            <CardContent className="p-2">
              <div className="flex items-center gap-1.5 mb-1">
                <div className={cn("w-1.5 h-1.5 rounded-full shrink-0", dotColor)} />
                <span className="text-xs text-[var(--color-text-primary)] truncate font-medium">
                  {strategy.name ?? strategy.type ?? strategy.id}
                </span>
              </div>
              <div className="flex items-end justify-between gap-1">
                <span
                  className={cn(
                    "font-mono text-xs font-semibold",
                    pnl >= 0
                      ? "text-[var(--color-profit)]"
                      : "text-[var(--color-loss)]",
                  )}
                >
                  {formatPnL(pnl)}
                </span>
                {(strategy.pnl_history?.length ?? 0) > 0 && (
                  <SparklineChart
                    data={strategy.pnl_history!}
                    color={pnl >= 0 ? "var(--color-profit)" : "var(--color-loss)"}
                    width={48}
                    height={18}
                  />
                )}
              </div>
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}
