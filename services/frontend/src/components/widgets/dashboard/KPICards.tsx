import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { PriceFlash } from "@/components/trading/PriceFlash";
import { SparklineChart } from "@/components/charts/SparklineChart";
import { useDashboardSummary } from "@/hooks/queries/useDashboard";
import { formatPnL, formatINR, formatPercent } from "@/lib/formatters";
import { cn } from "@/lib/utils";

interface KPICardProps {
  label: string;
  value: number;
  format: (v: number) => string;
  sparkData: number[];
  colorBySign?: boolean;
  isLoading?: boolean;
  testId?: string;
}

function KPICard({
  label,
  value,
  format,
  sparkData,
  colorBySign = false,
  isLoading = false,
  testId,
}: KPICardProps) {
  if (isLoading) {
    return (
      <Card
        className={cn(
          "bg-[var(--color-surface-1)] border-[var(--color-surface-3)]",
        )}
        data-testid={testId ? `${testId}-loading` : undefined}
      >
        <CardContent className="p-4 space-y-2">
          <Skeleton className="h-3 w-20 bg-[var(--color-surface-2)]" />
          <Skeleton className="h-7 w-28 bg-[var(--color-surface-2)]" />
          <Skeleton className="h-5 w-16 bg-[var(--color-surface-2)]" />
        </CardContent>
      </Card>
    );
  }

  return (
    <Card
      className={cn(
        "bg-[var(--color-surface-1)] border-[var(--color-surface-3)]",
      )}
      data-testid={testId}
    >
      <CardContent className="p-4">
        <p className="text-xs text-[var(--color-text-secondary)] uppercase tracking-wider mb-1">
          {label}
        </p>
        <div className="flex items-end justify-between gap-2">
          <div className="min-w-0">
            {colorBySign ? (
              <PriceFlash
                value={value}
                format={format}
                className="text-xl font-mono font-semibold"
              />
            ) : (
              <span className="text-xl font-mono font-semibold text-[var(--color-text-primary)]">
                {format(value)}
              </span>
            )}
          </div>
          {sparkData.length > 0 && (
            <SparklineChart
              data={sparkData}
              color={
                colorBySign && value < 0
                  ? "var(--color-loss)"
                  : "var(--color-primary)"
              }
              width={72}
              height={28}
            />
          )}
        </div>
      </CardContent>
    </Card>
  );
}

/**
 * KPICards — 4 stat cards: Today's P&L, Total Equity, Win Rate, Sharpe Ratio.
 * Data from useDashboardSummary(), refreshed every 5s.
 */
export function KPICards() {
  const { data, isLoading, error } = useDashboardSummary();

  if (error && !data) {
    return (
      <div
        className="flex items-center justify-center h-full text-[var(--color-text-muted)] text-sm p-4"
        data-testid="kpi-cards-error"
      >
        Failed to load KPI data
      </div>
    );
  }

  const summary = data as
    | {
        today_pnl?: number;
        total_equity?: number;
        win_rate?: number;
        sharpe_ratio?: number;
        pnl_history?: number[];
        equity_history?: number[];
        win_rate_history?: number[];
        sharpe_history?: number[];
      }
    | undefined;

  return (
    <div
      className="grid grid-cols-2 lg:grid-cols-4 gap-3 p-3"
      data-testid="kpi-cards"
    >
      <KPICard
        label="Today's P&L"
        value={summary?.today_pnl ?? 0}
        format={formatPnL}
        sparkData={summary?.pnl_history ?? []}
        colorBySign
        isLoading={isLoading}
        testId="kpi-today-pnl"
      />
      <KPICard
        label="Total Equity"
        value={summary?.total_equity ?? 0}
        format={formatINR}
        sparkData={summary?.equity_history ?? []}
        isLoading={isLoading}
        testId="kpi-total-equity"
      />
      <KPICard
        label="Win Rate"
        value={summary?.win_rate ?? 0}
        format={formatPercent}
        sparkData={summary?.win_rate_history ?? []}
        isLoading={isLoading}
        testId="kpi-win-rate"
      />
      <KPICard
        label="Sharpe Ratio"
        value={summary?.sharpe_ratio ?? 0}
        format={(v) => v.toFixed(2)}
        sparkData={summary?.sharpe_history ?? []}
        isLoading={isLoading}
        testId="kpi-sharpe"
      />
    </div>
  );
}
