import { useQuery } from "@tanstack/react-query";
import { strategiesApi } from "@/api/endpoints/strategies";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { formatPnL, formatPercent } from "@/lib/formatters";
import { cn } from "@/lib/utils";

interface StrategyMetricsPanelProps {
  strategyId: string;
}

function MetricTile({ label, value, className }: { label: string; value: React.ReactNode; className?: string }) {
  return (
    <Card className="border-[var(--color-border)] bg-[var(--color-surface-2)] py-0">
      <CardContent className="p-3">
        <p className="text-[10px] text-[var(--color-text-muted)] uppercase tracking-wider mb-1">
          {label}
        </p>
        <p className={cn("text-sm font-mono font-semibold text-[var(--color-text-primary)]", className)}>
          {value}
        </p>
      </CardContent>
    </Card>
  );
}

export function StrategyMetricsPanel({ strategyId }: StrategyMetricsPanelProps) {
  const { data: metrics, isLoading } = useQuery({
    queryKey: ["strategy-metrics", strategyId],
    queryFn: () => strategiesApi.metrics(strategyId).then((r) => r.data),
    enabled: !!strategyId,
    refetchInterval: 30_000,
  });

  if (isLoading) {
    return <LoadingSkeleton rows={3} />;
  }

  if (!metrics) {
    return (
      <Card className="border-[var(--color-border)] bg-[var(--color-surface-1)] py-0">
        <CardContent className="p-4">
          <p className="text-xs text-[var(--color-text-muted)] text-center">
            No metrics available
          </p>
        </CardContent>
      </Card>
    );
  }

  const pnlColor =
    metrics.total_pnl > 0
      ? "text-[var(--color-profit)]"
      : metrics.total_pnl < 0
        ? "text-[var(--color-loss)]"
        : undefined;

  return (
    <Card className="border-[var(--color-border)] bg-[var(--color-surface-1)] py-0">
      <CardHeader className="pb-0 pt-4">
        <CardTitle className="text-sm text-[var(--color-text-primary)]">Performance</CardTitle>
      </CardHeader>
      <CardContent className="pt-3 pb-4">
        <div className="grid grid-cols-2 gap-2">
          <MetricTile
            label="Total P&L"
            value={formatPnL(metrics.total_pnl)}
            className={pnlColor}
          />
          <MetricTile
            label="Win Rate"
            value={formatPercent(metrics.win_rate)}
          />
          <MetricTile
            label="Total Trades"
            value={metrics.total_trades}
          />
          <MetricTile
            label="W / L"
            value={`${metrics.winning_trades} / ${metrics.losing_trades}`}
          />
          <MetricTile
            label="Active Positions"
            value={metrics.active_positions}
          />
          <MetricTile
            label="Sharpe Ratio"
            value={metrics.sharpe_ratio?.toFixed(2) ?? "\u2014"}
          />
        </div>
      </CardContent>
    </Card>
  );
}
