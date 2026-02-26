/**
 * KPI Hero Strip — fixed horizontal bar above the dashboard grid.
 * Shows 8 key trading metrics at a glance.
 */
import { useQuery } from "@tanstack/react-query";
import {
  Wallet,
  TrendingUp,
  TrendingDown,
  BarChart3,
  Target,
  Activity,
  ShieldAlert,
  ClipboardList,
} from "lucide-react";
import { dashboardApi, type DashboardSummary } from "@/api/endpoints/dashboard";
import { NumberTicker } from "@/components/ui/number-ticker";
import { BadgeDelta } from "@/components/ui/badge-delta";
import { formatINR, formatPercent, formatCompact } from "@/lib/formatters";
import { cn } from "@/lib/utils";

function KpiCell({
  label,
  icon: Icon,
  children,
  className,
}: {
  label: string;
  icon: typeof Wallet;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col gap-0.5 px-4 py-2.5 min-w-[110px]",
        className,
      )}
    >
      <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
        <Icon className="h-3 w-3 shrink-0" />
        <span className="truncate">{label}</span>
      </div>
      <div className="font-mono text-sm font-semibold tabular-nums leading-tight">
        {children}
      </div>
    </div>
  );
}

export function KpiStrip() {
  const { data: summary } = useQuery<DashboardSummary>({
    queryKey: ["dashboard-summary"],
    queryFn: () => dashboardApi.getSummary(),
    refetchInterval: 10_000,
    staleTime: 5_000,
  });

  const s = summary ?? {
    portfolio_value: 0,
    day_pnl: 0,
    total_pnl: 0,
    open_positions: 0,
    win_rate: 0,
    sharpe_ratio: 0,
    max_drawdown_pct: 0,
    todays_orders: 0,
    realized_pnl: 0,
    unrealized_pnl: 0,
  };

  const dayPnlDelta = s.day_pnl >= 0 ? "increase" : "decrease";

  return (
    <div className="flex items-stretch overflow-x-auto rounded-lg border border-border/40 bg-card/80 backdrop-blur-sm divide-x divide-border/30">
      <KpiCell label="Portfolio Value" icon={Wallet}>
        <NumberTicker
          value={s.portfolio_value}
          formatter={(v) => formatCompact(v)}
          className="text-foreground"
        />
      </KpiCell>

      <KpiCell label="Day P&L" icon={TrendingUp}>
        <div className="flex items-center gap-1.5">
          <span className={cn(s.day_pnl >= 0 ? "text-profit" : "text-loss")}>
            {s.day_pnl >= 0 ? "+" : ""}
            {formatINR(s.day_pnl)}
          </span>
          <BadgeDelta
            value={formatPercent(
              s.portfolio_value > 0
                ? (s.day_pnl / s.portfolio_value) * 100
                : 0,
            )}
            deltaType={dayPnlDelta}
          />
        </div>
      </KpiCell>

      <KpiCell label="Total P&L" icon={TrendingDown}>
        <span className={cn(s.total_pnl >= 0 ? "text-profit" : "text-loss")}>
          {s.total_pnl >= 0 ? "+" : ""}
          {formatINR(s.total_pnl)}
        </span>
      </KpiCell>

      <KpiCell label="Open Positions" icon={BarChart3}>
        <span className="text-foreground">{s.open_positions}</span>
      </KpiCell>

      <KpiCell label="Win Rate" icon={Target}>
        <span
          className={cn(
            s.win_rate >= 50 ? "text-profit" : "text-loss",
          )}
        >
          {formatPercent(s.win_rate)}
        </span>
      </KpiCell>

      <KpiCell label="Sharpe Ratio" icon={Activity}>
        <span
          className={cn(
            s.sharpe_ratio >= 1 ? "text-profit" : s.sharpe_ratio >= 0 ? "text-warn" : "text-loss",
          )}
        >
          {s.sharpe_ratio.toFixed(2)}
        </span>
      </KpiCell>

      <KpiCell label="Max Drawdown" icon={ShieldAlert}>
        <span className={cn(s.max_drawdown_pct > 10 ? "text-loss" : "text-warn")}>
          {formatPercent(s.max_drawdown_pct)}
        </span>
      </KpiCell>

      <KpiCell label="Today's Orders" icon={ClipboardList}>
        <span className="text-foreground">{s.todays_orders}</span>
      </KpiCell>
    </div>
  );
}
