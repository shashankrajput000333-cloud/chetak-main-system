import { useQuery } from "@tanstack/react-query";
import { BarChart3, Calendar, TrendingUp, Award, Target, Activity } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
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

export default function AnalyticsPage() {
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <BarChart3 className="h-6 w-6" /> Performance Analytics
      </h1>
      <AttributionPanel />
      <MonthlyHeatmap />
    </div>
  );
}
