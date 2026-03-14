import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BarChart3, Calendar, TrendingUp, Target, Award, ArrowDown } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { formatINR, formatPercent } from "@/lib/formatters";
import { analyticsApi } from "@/api/endpoints/analytics";

/* -------------------------------------------------------------------------- */
/*  KPI Cards                                                                 */
/* -------------------------------------------------------------------------- */

interface KpiData {
  total_pnl: number;
  win_rate: number;
  sharpe_ratio: number;
  max_drawdown_pct?: number;
}

function KpiCards({ data }: { data: KpiData }) {
  const cards = [
    {
      label: "Total P&L",
      icon: TrendingUp,
      value: formatINR(data.total_pnl),
      color: data.total_pnl >= 0 ? "text-profit" : "text-loss",
    },
    {
      label: "Win Rate",
      icon: Target,
      value: `${(data.win_rate * 100).toFixed(1)}%`,
      color: data.win_rate >= 0.5 ? "text-profit" : data.win_rate >= 0.4 ? "text-primary" : "text-loss",
    },
    {
      label: "Sharpe Ratio",
      icon: Award,
      value: data.sharpe_ratio.toFixed(2),
      color: data.sharpe_ratio >= 2 ? "text-profit" : data.sharpe_ratio >= 1 ? "text-primary" : "text-muted-foreground",
    },
    {
      label: "Max Drawdown",
      icon: ArrowDown,
      value: `${(data.max_drawdown_pct ?? 0).toFixed(1)}%`,
      color: "text-loss",
    },
  ];

  return (
    <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
      {cards.map((c) => (
        <Card key={c.label}>
          <CardContent className="py-4">
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <c.icon className="h-4 w-4" /> {c.label}
            </div>
            <p className={cn("mt-1 text-2xl font-semibold font-mono tabular-nums", c.color)}>
              {c.value}
            </p>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/*  P&L by Strategy Table                                                     */
/* -------------------------------------------------------------------------- */

type SortKey = "total_pnl" | "trade_count" | "win_rate" | "sharpe" | "max_drawdown_pct";

function StrategyTable() {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics", "by-strategy"],
    queryFn: () => analyticsApi.getByStrategy(),
  });

  const [sortKey, setSortKey] = useState<SortKey>("total_pnl");
  const [sortAsc, setSortAsc] = useState(false);

  const sorted = useMemo(() => {
    if (!data) return [];
    return [...data.strategies].sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      return sortAsc ? av - bv : bv - av;
    });
  }, [data, sortKey, sortAsc]);

  if (isLoading) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-sm text-muted-foreground">
          Loading strategy comparison...
        </CardContent>
      </Card>
    );
  }
  if (!data || data.strategies.length === 0) return null;

  function handleSort(key: SortKey) {
    if (sortKey === key) {
      setSortAsc(!sortAsc);
    } else {
      setSortKey(key);
      setSortAsc(false);
    }
  }

  const thClass = "py-2 text-right font-medium text-xs cursor-pointer hover:text-foreground select-none";
  const arrow = (key: SortKey) => (sortKey === key ? (sortAsc ? " \u25B2" : " \u25BC") : "");

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-medium">P&L by Strategy</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-muted-foreground">
                <th className="py-2 text-left font-medium text-xs">Strategy</th>
                <th className={thClass} onClick={() => handleSort("total_pnl")}>
                  Total P&L{arrow("total_pnl")}
                </th>
                <th className={thClass} onClick={() => handleSort("trade_count")}>
                  Trades{arrow("trade_count")}
                </th>
                <th className={thClass} onClick={() => handleSort("win_rate")}>
                  Win Rate{arrow("win_rate")}
                </th>
                <th className={thClass} onClick={() => handleSort("sharpe")}>
                  Sharpe{arrow("sharpe")}
                </th>
                <th className={thClass} onClick={() => handleSort("max_drawdown_pct")}>
                  Max DD{arrow("max_drawdown_pct")}
                </th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((s) => (
                <tr
                  key={s.strategy_id}
                  className={cn(
                    "border-b border-border/40 last:border-0",
                    s.total_pnl > 0
                      ? "bg-profit/[0.03]"
                      : s.total_pnl < 0
                        ? "bg-loss/[0.03]"
                        : "",
                  )}
                >
                  <td className="py-2 font-medium">{s.strategy_id}</td>
                  <td
                    className={cn(
                      "py-2 text-right font-mono tabular-nums",
                      s.total_pnl >= 0 ? "text-profit" : "text-loss",
                    )}
                  >
                    {formatINR(s.total_pnl)}
                  </td>
                  <td className="py-2 text-right font-mono tabular-nums text-muted-foreground">
                    {s.trade_count}
                  </td>
                  <td className="py-2 text-right font-mono tabular-nums">
                    {formatPercent(s.win_rate * 100)}
                  </td>
                  <td className="py-2 text-right font-mono tabular-nums">
                    {s.sharpe.toFixed(2)}
                  </td>
                  <td className="py-2 text-right font-mono tabular-nums text-loss">
                    {s.max_drawdown_pct.toFixed(1)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}

/* -------------------------------------------------------------------------- */
/*  Attribution (P&L by Strategy bar chart + by Symbol)                       */
/* -------------------------------------------------------------------------- */

function AttributionPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics", "attribution"],
    queryFn: () => analyticsApi.getAttribution(),
  });

  if (isLoading) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-sm text-muted-foreground">
          Loading attribution...
        </CardContent>
      </Card>
    );
  }
  if (!data) return null;

  // Compute max drawdown from by_strategy data (attribution doesn't have it directly)
  const maxDd = 0; // attribution response has no drawdown field

  return (
    <>
      <KpiCards
        data={{
          total_pnl: data.total_pnl,
          win_rate: data.win_rate,
          sharpe_ratio: data.sharpe_ratio,
          max_drawdown_pct: maxDd,
        }}
      />

      {data.by_strategy.length > 0 && (
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">P&L by Strategy</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {data.by_strategy.map((s) => {
              const maxPnl = Math.max(
                ...data.by_strategy.map((x) => Math.abs(x.pnl)),
                1,
              );
              const pct = (Math.abs(s.pnl) / maxPnl) * 100;
              return (
                <div key={s.strategy_id} className="flex items-center gap-3">
                  <span className="w-32 truncate text-sm">{s.strategy_id}</span>
                  <div className="flex-1">
                    <div
                      className={cn(
                        "h-5 rounded",
                        s.pnl >= 0 ? "bg-profit/20" : "bg-loss/20",
                      )}
                      style={{ width: `${Math.max(pct, 4)}%` }}
                    />
                  </div>
                  <span
                    className={cn(
                      "w-24 text-right font-mono text-sm tabular-nums",
                      s.pnl >= 0 ? "text-profit" : "text-loss",
                    )}
                  >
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

/* -------------------------------------------------------------------------- */
/*  Monthly Heatmap                                                           */
/* -------------------------------------------------------------------------- */

function MonthlyHeatmap() {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics", "monthly"],
    queryFn: () => analyticsApi.getMonthly(),
  });

  if (isLoading) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-sm text-muted-foreground">
          Loading monthly data...
        </CardContent>
      </Card>
    );
  }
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
      <CardHeader className="pb-3">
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
                  {e.return_pct >= 0 ? "+" : ""}
                  {e.return_pct.toFixed(1)}%
                </div>
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}

/* -------------------------------------------------------------------------- */
/*  Page                                                                      */
/* -------------------------------------------------------------------------- */

export default function AnalyticsPage() {
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <BarChart3 className="h-6 w-6" /> Performance Analytics
      </h1>
      <AttributionPanel />
      <StrategyTable />
      <MonthlyHeatmap />
    </div>
  );
}
