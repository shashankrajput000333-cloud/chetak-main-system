/**
 * Strategy Performance Widget — per-strategy Sharpe, win rate, drawdown.
 * Uses existing GET /analytics/by-strategy endpoint.
 */
import { useQuery } from "@tanstack/react-query";
import { cn } from "@/lib/utils";
import api from "@/api/client";

interface StrategyPerf {
  strategy_id: string;
  total_pnl: number;
  trade_count: number;
  win_rate: number;
  sharpe: number;
  max_drawdown_pct: number;
}

export function StrategyPerformance() {
  const { data } = useQuery({
    queryKey: ["analytics-by-strategy"],
    queryFn: async () => {
      const res = await api.get("/analytics/by-strategy");
      return (res.data?.strategies ?? []) as StrategyPerf[];
    },
    staleTime: 30_000,
    refetchInterval: 60_000,
  });

  const strategies = data ?? [];

  if (strategies.length === 0) {
    return (
      <div className="flex h-full items-center justify-center">
        <p className="text-sm text-muted-foreground">
          No strategy performance data yet
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-1.5 overflow-auto">
      <div className="grid grid-cols-5 gap-2 text-[10px] text-muted-foreground uppercase tracking-wider px-2 pb-1 border-b border-border/30">
        <span>Strategy</span>
        <span className="text-right">Sharpe</span>
        <span className="text-right">Win Rate</span>
        <span className="text-right">Trades</span>
        <span className="text-right">Max DD</span>
      </div>
      {strategies.map((s) => (
        <div
          key={s.strategy_id}
          className="grid grid-cols-5 gap-2 items-center px-2 py-1.5 rounded hover:bg-muted/10 transition-colors"
        >
          <span className="text-xs font-medium truncate">
            {s.strategy_id}
          </span>
          <span
            className={cn(
              "text-right font-mono-price text-xs",
              s.sharpe >= 1
                ? "text-profit"
                : s.sharpe >= 0
                  ? "text-foreground"
                  : "text-loss",
            )}
          >
            {s.sharpe.toFixed(2)}
          </span>
          <span
            className={cn(
              "text-right font-mono-price text-xs",
              s.win_rate >= 50 ? "text-profit" : "text-loss",
            )}
          >
            {s.win_rate.toFixed(0)}%
          </span>
          <span className="text-right font-mono-price text-xs text-muted-foreground">
            {s.trade_count}
          </span>
          <span
            className={cn(
              "text-right font-mono-price text-xs",
              s.max_drawdown_pct > 10
                ? "text-loss"
                : "text-muted-foreground",
            )}
          >
            {s.max_drawdown_pct.toFixed(1)}%
          </span>
        </div>
      ))}
    </div>
  );
}
