import { useQuery } from "@tanstack/react-query";
import { BarChart3, Calendar, TrendingUp, Award, Target, Activity, ArrowDown, Scale } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { cn } from "@/lib/utils";
import { formatINR, formatPercent } from "@/lib/formatters";
import { analyticsApi } from "@/api/endpoints/analytics";

function StatsRow({ data }: { data: { total_pnl: number; total_trades: number; win_rate: number; sharpe_ratio: number } }) {
  return (
    <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
      <Card>
        <CardContent className="py-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <TrendingUp className="h-4 w-4" /> Total P&L
          </div>
          <p className={cn("mt-1 text-2xl font-semibold font-mono tabular-nums", data.total_pnl >= 0 ? "text-profit" : "text-loss")}>
            {formatINR(data.total_pnl)}
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="py-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Activity className="h-4 w-4" /> Total Trades
          </div>
          <p className="mt-1 text-2xl font-semibold font-mono tabular-nums">{data.total_trades}</p>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="py-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Target className="h-4 w-4" /> Win Rate
          </div>
          <p className="mt-1 text-2xl font-semibold font-mono tabular-nums text-primary">
            {(data.win_rate * 100).toFixed(1)}%
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="py-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Award className="h-4 w-4" /> Sharpe Ratio
          </div>
          <p className="mt-1 text-2xl font-semibold font-mono tabular-nums">{data.sharpe_ratio.toFixed(2)}</p>
        </CardContent>
      </Card>
    </div>
  );
}

function AttributionPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics", "attribution"],
    queryFn: () => analyticsApi.getAttribution(),
  });

  if (isLoading) return <Card><CardContent className="py-8 text-center text-sm text-muted-foreground">Loading attribution...</CardContent></Card>;
  if (!data) return null;

  return (
    <>
      <StatsRow data={data} />

      {data.by_strategy.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium">P&L by Strategy</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {data.by_strategy.map((s) => {
              const maxPnl = Math.max(...data.by_strategy.map((x) => Math.abs(x.pnl)), 1);
              const pct = (Math.abs(s.pnl) / maxPnl) * 100;
              return (
                <div key={s.strategy_id} className="flex items-center gap-3">
                  <span className="w-32 truncate text-sm">{s.strategy_id}</span>
                  <div className="flex-1">
                    <div
                      className={cn("h-5 rounded", s.pnl >= 0 ? "bg-profit/20" : "bg-loss/20")}
                      style={{ width: `${Math.max(pct, 4)}%` }}
                    />
                  </div>
                  <span className={cn("w-24 text-right font-mono text-sm tabular-nums", s.pnl >= 0 ? "text-profit" : "text-loss")}>
                    {formatINR(s.pnl)}
                  </span>
                </div>
              );
            })}
          </CardContent>
        </Card>
      )}
    </>
  );
}

function MonthlyHeatmap() {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics", "monthly"],
    queryFn: () => analyticsApi.getMonthly(),
  });

  if (isLoading) return <Card><CardContent className="py-8 text-center text-sm text-muted-foreground">Loading monthly data...</CardContent></Card>;
  if (!data || data.entries.length === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center py-12 text-muted-foreground">
          <Calendar className="mb-2 h-8 w-8 opacity-40" />
          <span className="text-sm">No monthly data available yet</span>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Calendar className="h-4 w-4" /> Monthly Returns
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-4 gap-2 sm:grid-cols-6 md:grid-cols-12">
          {data.entries.map((e) => {
            const isProfit = e.pnl >= 0;
            return (
              <div
                key={`${e.year}-${e.month}`}
                className={cn(
                  "rounded-md p-2 text-center text-xs",
                  isProfit ? "bg-profit/10 text-profit" : "bg-loss/10 text-loss",
                )}
                title={`${e.year}-${String(e.month).padStart(2, "0")}: ${formatINR(e.pnl)} (${e.return_pct.toFixed(1)}%)`}
              >
                <div className="text-[10px] text-muted-foreground">
                  {String(e.month).padStart(2, "0")}/{String(e.year).slice(2)}
                </div>
                <div className="font-mono font-medium tabular-nums">
                  {e.return_pct >= 0 ? "+" : ""}{e.return_pct.toFixed(1)}%
                </div>
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}

function StrategyComparison() {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics", "by-strategy"],
    queryFn: () => analyticsApi.getByStrategy(),
  });

  if (isLoading) return <Card><CardContent className="py-8 text-center text-sm text-muted-foreground">Loading strategy comparison...</CardContent></Card>;
  if (!data || data.strategies.length === 0) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Scale className="h-4 w-4" /> Strategy Comparison
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-muted-foreground">
                <th className="py-2 text-left font-medium text-xs">Strategy</th>
                <th className="py-2 text-right font-medium text-xs">P&L</th>
                <th className="py-2 text-right font-medium text-xs">Trades</th>
                <th className="py-2 text-right font-medium text-xs">Win Rate</th>
                <th className="py-2 text-right font-medium text-xs">Sharpe</th>
                <th className="py-2 text-right font-medium text-xs">Max DD</th>
                <th className="py-2 text-center font-medium text-xs">Grade</th>
              </tr>
            </thead>
            <tbody>
              {data.strategies.map((s) => {
                const grade = s.sharpe >= 2 ? "A" : s.sharpe >= 1 ? "B" : s.sharpe >= 0.5 ? "C" : "D";
                const gradeColor = grade === "A" ? "text-profit" : grade === "B" ? "text-primary" : grade === "C" ? "text-warn" : "text-loss";
                return (
                  <tr key={s.strategy_id} className="border-b border-border/40 last:border-0">
                    <td className="py-2 font-medium">{s.strategy_id}</td>
                    <td className={cn("py-2 text-right font-mono tabular-nums", s.total_pnl >= 0 ? "text-profit" : "text-loss")}>
                      {formatINR(s.total_pnl)}
                    </td>
                    <td className="py-2 text-right font-mono tabular-nums text-muted-foreground">
                      {s.trade_count}
                    </td>
                    <td className="py-2 text-right">
                      <div className="flex items-center justify-end gap-1.5">
                        <Progress
                          value={s.win_rate * 100}
                          className={cn("h-1.5 w-12", s.win_rate >= 0.5 ? "[&>div]:bg-profit" : "[&>div]:bg-loss")}
                        />
                        <span className="font-mono text-xs tabular-nums">{formatPercent(s.win_rate * 100)}</span>
                      </div>
                    </td>
                    <td className="py-2 text-right font-mono tabular-nums">{s.sharpe.toFixed(2)}</td>
                    <td className="py-2 text-right font-mono tabular-nums text-loss">
                      {s.max_drawdown_pct.toFixed(1)}%
                    </td>
                    <td className="py-2 text-center">
                      <Badge variant="outline" className={cn("text-[10px] px-1.5", gradeColor)}>
                        {grade}
                      </Badge>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}

function DrawdownPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics", "attribution"],
    queryFn: () => analyticsApi.getAttribution(),
  });

  if (isLoading || !data) return null;

  // Compute simple drawdown metrics from strategy data
  const bestStrategy = data.by_strategy.length > 0
    ? data.by_strategy.reduce((a, b) => (a.pnl > b.pnl ? a : b))
    : null;
  const worstStrategy = data.by_strategy.length > 0
    ? data.by_strategy.reduce((a, b) => (a.pnl < b.pnl ? a : b))
    : null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <ArrowDown className="h-4 w-4 text-loss" /> Drawdown & Extremes
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
          <div className="rounded-lg bg-muted/50 p-3 text-center">
            <div className="text-xs text-muted-foreground">Total P&L</div>
            <div className={cn("text-lg font-mono tabular-nums font-semibold", data.total_pnl >= 0 ? "text-profit" : "text-loss")}>
              {formatINR(data.total_pnl)}
            </div>
          </div>
          <div className="rounded-lg bg-muted/50 p-3 text-center">
            <div className="text-xs text-muted-foreground">Sharpe Ratio</div>
            <div className="text-lg font-mono tabular-nums font-semibold">
              {data.sharpe_ratio.toFixed(2)}
            </div>
          </div>
          {bestStrategy && (
            <div className="rounded-lg bg-profit/5 border border-profit/20 p-3 text-center">
              <div className="text-xs text-muted-foreground">Best Strategy</div>
              <div className="text-sm font-medium text-profit">{bestStrategy.strategy_id}</div>
              <div className="text-xs font-mono text-profit">{formatINR(bestStrategy.pnl)}</div>
            </div>
          )}
          {worstStrategy && (
            <div className="rounded-lg bg-loss/5 border border-loss/20 p-3 text-center">
              <div className="text-xs text-muted-foreground">Worst Strategy</div>
              <div className="text-sm font-medium text-loss">{worstStrategy.strategy_id}</div>
              <div className="text-xs font-mono text-loss">{formatINR(worstStrategy.pnl)}</div>
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

export default function AnalyticsPage() {
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <BarChart3 className="h-6 w-6" /> Performance Analytics
      </h1>
      <AttributionPanel />
      <DrawdownPanel />
      <StrategyComparison />
      <MonthlyHeatmap />
    </div>
  );
}
