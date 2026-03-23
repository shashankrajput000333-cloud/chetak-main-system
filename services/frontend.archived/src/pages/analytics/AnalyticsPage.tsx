import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import {
  BarChart3, Calendar, TrendingUp, Target, Award, ArrowDown,
  LineChart as LineChartIcon, BarChart, Zap,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { AnimatedTabs } from "@/components/ui/animated-tabs";
import { CardSpotlight } from "@/components/ui/card-spotlight";
import { StaggeredList } from "@/components/ui/staggered-list";
import { NumberTicker } from "@/components/ui/number-ticker";
import {
  AreaChart, Area, BarChart as RBarChart, Bar,
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid,
} from "recharts";
import { cn } from "@/lib/utils";
import { formatINR, formatPercent } from "@/lib/formatters";
import { analyticsApi } from "@/api/endpoints/analytics";

/* -------------------------------------------------------------------------- */
/*  KPI Cards                                                                  */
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
      icon: <TrendingUp className="h-4 w-4" />,
      numValue: data.total_pnl,
      formatted: formatINR(data.total_pnl),
      color: data.total_pnl >= 0 ? "text-profit" : "text-loss",
      trend: data.total_pnl >= 0 ? "up" as const : "down" as const,
    },
    {
      label: "Win Rate",
      icon: <Target className="h-4 w-4" />,
      numValue: data.win_rate * 100,
      formatted: `${(data.win_rate * 100).toFixed(1)}%`,
      color: data.win_rate >= 0.5 ? "text-profit" : data.win_rate >= 0.4 ? "text-primary" : "text-loss",
      trend: data.win_rate >= 0.5 ? "up" as const : "neutral" as const,
    },
    {
      label: "Sharpe Ratio",
      icon: <Award className="h-4 w-4" />,
      numValue: data.sharpe_ratio,
      formatted: data.sharpe_ratio.toFixed(2),
      color: data.sharpe_ratio >= 2 ? "text-profit" : data.sharpe_ratio >= 1 ? "text-primary" : "text-muted-foreground",
      trend: data.sharpe_ratio >= 1 ? "up" as const : "neutral" as const,
    },
    {
      label: "Max Drawdown",
      icon: <ArrowDown className="h-4 w-4" />,
      numValue: data.max_drawdown_pct ?? 0,
      formatted: `${(data.max_drawdown_pct ?? 0).toFixed(1)}%`,
      color: "text-loss",
      trend: "down" as const,
    },
  ];

  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
      {cards.map((c, i) => (
        <motion.div
          key={c.label}
          initial={{ opacity: 0, y: 10, scale: 0.97 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.25, delay: i * 0.06 }}
        >
          <CardSpotlight className="h-full">
            <div className="p-4">
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                {c.icon} {c.label}
              </div>
              <p className={cn("mt-1 text-2xl font-semibold font-mono tabular-nums", c.color)}>
                <NumberTicker
                  value={c.numValue}
                  decimalPlaces={c.label === "Sharpe Ratio" ? 2 : c.label === "Win Rate" ? 1 : 0}
                  formatter={c.label === "Total P&L" ? (v) => formatINR(v) : undefined}
                />
                {c.label === "Win Rate" || c.label === "Max Drawdown" ? "%" : ""}
              </p>
            </div>
          </CardSpotlight>
        </motion.div>
      ))}
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/*  Equity Curve + Drawdown overlay                                           */
/* -------------------------------------------------------------------------- */

function DrawdownChart() {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics", "drawdown"],
    queryFn: () => analyticsApi.getDrawdown(),
  });

  if (isLoading) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-sm text-muted-foreground">
          Loading drawdown...
        </CardContent>
      </Card>
    );
  }
  if (!data || data.underwater_curve.length === 0) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-sm text-muted-foreground">
          No drawdown data available yet
        </CardContent>
      </Card>
    );
  }

  return (
    <CardSpotlight>
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between">
          <CardTitle className="flex items-center gap-2 text-sm font-medium">
            <ArrowDown className="h-4 w-4 text-loss" /> Underwater Curve
          </CardTitle>
          <div className="flex items-center gap-4 text-xs text-muted-foreground">
            <span>Current: <span className="text-loss font-mono">{data.current_drawdown_pct.toFixed(1)}%</span></span>
            <span>Max: <span className="text-loss font-mono">{data.max_drawdown_pct.toFixed(1)}%</span></span>
            {data.recovery_days != null && (
              <span>Recovery: <span className="font-mono">{data.recovery_days}d</span></span>
            )}
          </div>
        </div>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={180}>
          <AreaChart data={data.underwater_curve}>
            <defs>
              <linearGradient id="ddGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="var(--color-loss)" stopOpacity={0.3} />
                <stop offset="95%" stopColor="var(--color-loss)" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
            <XAxis dataKey="date" tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }} />
            <YAxis tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }} tickFormatter={(v) => `${v}%`} />
            <Tooltip
              contentStyle={{ background: "var(--color-card)", border: "1px solid var(--color-border)", borderRadius: 8, fontSize: 12 }}
              formatter={(value: number | undefined) => [`${(value ?? 0).toFixed(2)}%`, "Drawdown"]}
            />
            <Area type="monotone" dataKey="drawdown_pct" stroke="var(--color-loss)" fill="url(#ddGrad)" strokeWidth={2} />
          </AreaChart>
        </ResponsiveContainer>
      </CardContent>
    </CardSpotlight>
  );
}

/* -------------------------------------------------------------------------- */
/*  Returns Histogram                                                         */
/* -------------------------------------------------------------------------- */

function ReturnsHistogramChart() {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics", "returns-histogram"],
    queryFn: () => analyticsApi.getReturnsHistogram(),
  });

  if (isLoading || !data || data.buckets.length === 0) {
    return null;
  }

  const chartData = data.buckets.map((b) => ({
    range: `${b.range_start.toFixed(1)}`,
    count: b.count,
    positive: b.range_start >= 0,
  }));

  return (
    <CardSpotlight>
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between">
          <CardTitle className="flex items-center gap-2 text-sm font-medium">
            <BarChart className="h-4 w-4" /> Returns Distribution
          </CardTitle>
          <div className="flex items-center gap-4 text-xs text-muted-foreground">
            <span>\u03bc: <span className="font-mono">{data.mean.toFixed(2)}%</span></span>
            <span>\u03c3: <span className="font-mono">{data.std_dev.toFixed(2)}%</span></span>
            {data.skew != null && <span>Skew: <span className="font-mono">{data.skew.toFixed(2)}</span></span>}
          </div>
        </div>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={160}>
          <RBarChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
            <XAxis dataKey="range" tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }} />
            <YAxis tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }} />
            <Tooltip
              contentStyle={{ background: "var(--color-card)", border: "1px solid var(--color-border)", borderRadius: 8, fontSize: 12 }}
            />
            <Bar dataKey="count" radius={[2, 2, 0, 0]}>
              {chartData.map((entry, i) => (
                <motion.rect
                  key={i}
                  fill={entry.positive ? "var(--color-profit)" : "var(--color-loss)"}
                  fillOpacity={0.7}
                />
              ))}
            </Bar>
          </RBarChart>
        </ResponsiveContainer>
      </CardContent>
    </CardSpotlight>
  );
}

/* -------------------------------------------------------------------------- */
/*  Rolling Metrics (Sharpe/Sortino/Calmar)                                   */
/* -------------------------------------------------------------------------- */

function RollingMetricsChart() {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics", "rolling-metrics"],
    queryFn: () => analyticsApi.getRollingMetrics(),
  });

  if (isLoading || !data || data.windows.length === 0) {
    return null;
  }

  const chartData = data.windows.map((w) => ({
    window: `${w.window_days}d`,
    Sharpe: Number(w.sharpe.toFixed(2)),
    Sortino: Number(w.sortino.toFixed(2)),
    Calmar: Number((w.calmar ?? 0).toFixed(2)),
  }));

  return (
    <CardSpotlight>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <LineChartIcon className="h-4 w-4" /> Rolling Risk Metrics
        </CardTitle>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={180}>
          <LineChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
            <XAxis dataKey="window" tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }} />
            <YAxis tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }} />
            <Tooltip
              contentStyle={{ background: "var(--color-card)", border: "1px solid var(--color-border)", borderRadius: 8, fontSize: 12 }}
            />
            <Line type="monotone" dataKey="Sharpe" stroke="var(--color-chart-1)" strokeWidth={2} dot={{ r: 3 }} />
            <Line type="monotone" dataKey="Sortino" stroke="var(--color-chart-2)" strokeWidth={2} dot={{ r: 3 }} />
            <Line type="monotone" dataKey="Calmar" stroke="var(--color-chart-4)" strokeWidth={2} dot={{ r: 3 }} />
          </LineChart>
        </ResponsiveContainer>
        <div className="flex justify-center gap-6 mt-2 text-[10px] text-muted-foreground">
          <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-full bg-chart-1" /> Sharpe</span>
          <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-full bg-chart-2" /> Sortino</span>
          <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-full bg-chart-4" /> Calmar</span>
        </div>
      </CardContent>
    </CardSpotlight>
  );
}

/* -------------------------------------------------------------------------- */
/*  Fill Quality                                                              */
/* -------------------------------------------------------------------------- */

function FillQualityPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics", "fill-quality"],
    queryFn: () => analyticsApi.getFillQuality(),
  });

  if (isLoading || !data) return null;

  const metrics = [
    { label: "Avg Slippage", value: `${data.avg_slippage_bps.toFixed(1)} bps`, icon: <Zap className="h-3.5 w-3.5" /> },
    { label: "Fill Rate", value: `${data.fill_rate_pct.toFixed(1)}%`, icon: <Target className="h-3.5 w-3.5" /> },
    ...(data.avg_latency_ms != null ? [{ label: "Avg Latency", value: `${data.avg_latency_ms.toFixed(0)} ms`, icon: <Zap className="h-3.5 w-3.5" /> }] : []),
    ...(data.vwap_deviation_bps != null ? [{ label: "VWAP Dev", value: `${data.vwap_deviation_bps.toFixed(1)} bps`, icon: <BarChart3 className="h-3.5 w-3.5" /> }] : []),
  ];

  return (
    <CardSpotlight>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium">Fill Quality</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-2 gap-3">
          {metrics.map((m) => (
            <div key={m.label} className="rounded-lg bg-muted/50 p-3">
              <div className="flex items-center gap-1.5 text-xs text-muted-foreground mb-1">
                {m.icon} {m.label}
              </div>
              <div className="text-lg font-mono tabular-nums font-semibold">{m.value}</div>
            </div>
          ))}
        </div>
      </CardContent>
    </CardSpotlight>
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
    <CardSpotlight>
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
    </CardSpotlight>
  );
}

/* -------------------------------------------------------------------------- */
/*  Attribution (P&L by Strategy bar chart + by Symbol)                       */
/* -------------------------------------------------------------------------- */

function AttributionPanel({ onKpiData }: { onKpiData: (data: KpiData) => void }) {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics", "attribution"],
    queryFn: () => analyticsApi.getAttribution(),
  });

  // Push KPI data up when loaded
  useMemo(() => {
    if (data) {
      onKpiData({
        total_pnl: data.total_pnl,
        win_rate: data.win_rate,
        sharpe_ratio: data.sharpe_ratio,
        max_drawdown_pct: 0,
      });
    }
  }, [data, onKpiData]);

  if (isLoading) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-sm text-muted-foreground">
          Loading attribution...
        </CardContent>
      </Card>
    );
  }
  if (!data || data.by_strategy.length === 0) return null;

  return (
    <CardSpotlight>
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-medium">P&L Attribution by Strategy</CardTitle>
      </CardHeader>
      <CardContent>
        <StaggeredList staggerMs={60}>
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
                  <motion.div
                    className={cn(
                      "h-5 rounded",
                      s.pnl >= 0 ? "bg-profit/20" : "bg-loss/20",
                    )}
                    initial={{ width: 0 }}
                    animate={{ width: `${Math.max(pct, 4)}%` }}
                    transition={{ duration: 0.4, ease: "easeOut" }}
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
        </StaggeredList>
      </CardContent>
    </CardSpotlight>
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
    <CardSpotlight>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Calendar className="h-4 w-4" /> Monthly Returns
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-4 gap-2 sm:grid-cols-6 md:grid-cols-12">
          {data.entries.map((e, i) => {
            const isProfit = e.pnl >= 0;
            return (
              <motion.div
                key={`${e.year}-${e.month}`}
                initial={{ opacity: 0, scale: 0.9 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ duration: 0.2, delay: i * 0.02 }}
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
              </motion.div>
            );
          })}
        </div>
      </CardContent>
    </CardSpotlight>
  );
}

/* -------------------------------------------------------------------------- */
/*  Page                                                                      */
/* -------------------------------------------------------------------------- */

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "charts", label: "Charts" },
  { id: "strategies", label: "Strategies" },
];

export default function AnalyticsPage() {
  const [activeTab, setActiveTab] = useState("overview");
  const [kpiData, setKpiData] = useState<KpiData>({
    total_pnl: 0,
    win_rate: 0,
    sharpe_ratio: 0,
    max_drawdown_pct: 0,
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <motion.h1
          className="flex items-center gap-2 text-2xl font-semibold"
          initial={{ opacity: 0, y: -8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
        >
          <BarChart3 className="h-6 w-6" /> Performance Analytics
        </motion.h1>
        <AnimatedTabs
          tabs={TABS}
          defaultTab="overview"
          onTabChange={setActiveTab}
        />
      </div>

      {/* KPI row — always visible */}
      <KpiCards data={kpiData} />

      {/* Tab-specific content */}
      {activeTab === "overview" && (
        <div className="space-y-6">
          <AttributionPanel onKpiData={setKpiData} />
          <MonthlyHeatmap />
          <FillQualityPanel />
        </div>
      )}

      {activeTab === "charts" && (
        <div className="space-y-6">
          <AttributionPanel onKpiData={setKpiData} />
          <DrawdownChart />
          <div className="grid gap-6 lg:grid-cols-2">
            <ReturnsHistogramChart />
            <RollingMetricsChart />
          </div>
        </div>
      )}

      {activeTab === "strategies" && (
        <div className="space-y-6">
          <AttributionPanel onKpiData={setKpiData} />
          <StrategyTable />
        </div>
      )}
    </div>
  );
}
