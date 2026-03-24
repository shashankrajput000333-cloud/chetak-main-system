import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Trophy,
  PieChart as PieChartIcon,
  Brain,
  ScrollText,
  TrendingUp,
  TrendingDown,
  Minus,
  ArrowUpDown,
} from "lucide-react";
import {
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";
import { intelligenceApi } from "@/api/endpoints/intelligence";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/feedback/empty-state";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { formatINR, formatPercent, formatISTDate } from "@/lib/formatters";
import type {
  AllocationEntry,
} from "@/types/intelligence";

const CHART_COLORS = [
  "var(--color-primary)",
  "var(--color-profit)",
  "var(--color-info)",
  "var(--color-warn)",
  "var(--color-loss)",
  "#8b5cf6",
  "#ec4899",
  "#14b8a6",
  "#f97316",
  "#6366f1",
];

type SortField = "score" | "sharpe" | "pnl" | "win_rate";
type SortDirection = "asc" | "desc";

function TrendIcon({ pnl }: { pnl: number }) {
  if (pnl > 0) return <TrendingUp className="h-4 w-4 text-[var(--color-profit)]" />;
  if (pnl < 0) return <TrendingDown className="h-4 w-4 text-[var(--color-loss)]" />;
  return <Minus className="h-4 w-4 text-[var(--color-text-muted)]" />;
}

export default function IntelligencePage() {
  const [sortField, setSortField] = useState<SortField>("score");
  const [sortDirection, setSortDirection] = useState<SortDirection>("desc");

  const { data: leaderboard, isLoading: lbLoading } = useQuery({
    queryKey: ["intelligence-leaderboard"],
    queryFn: () => intelligenceApi.getLeaderboard().then((r) => r.data),
  });

  const { data: allocation, isLoading: allocLoading } = useQuery({
    queryKey: ["intelligence-allocation"],
    queryFn: () => intelligenceApi.getAllocation().then((r) => r.data),
  });

  const { data: mlComparison, isLoading: mlLoading } = useQuery({
    queryKey: ["intelligence-ml"],
    queryFn: () => intelligenceApi.getMLComparison().then((r) => r.data),
  });

  const { data: logEntries, isLoading: logLoading } = useQuery({
    queryKey: ["intelligence-autopilot-log"],
    queryFn: () => intelligenceApi.getAutopilotLog().then((r) => r.data),
  });

  const sortedLeaderboard = useMemo(() => {
    if (!leaderboard) return [];
    return [...leaderboard].sort((a, b) => {
      const aVal = a[sortField];
      const bVal = b[sortField];
      return sortDirection === "desc" ? bVal - aVal : aVal - bVal;
    });
  }, [leaderboard, sortField, sortDirection]);

  function handleSort(field: SortField) {
    if (field === sortField) {
      setSortDirection((d) => (d === "desc" ? "asc" : "desc"));
    } else {
      setSortField(field);
      setSortDirection("desc");
    }
  }

  function SortButton({ field, label }: { field: SortField; label: string }) {
    const active = sortField === field;
    return (
      <button
        onClick={() => handleSort(field)}
        className={`flex items-center gap-1 text-xs font-medium ${
          active
            ? "text-[var(--color-primary)]"
            : "text-[var(--color-text-secondary)]"
        }`}
      >
        {label}
        {active && <ArrowUpDown className="h-3 w-3" />}
      </button>
    );
  }

  const allEmpty =
    !lbLoading &&
    !allocLoading &&
    !mlLoading &&
    !logLoading &&
    !leaderboard?.length &&
    !allocation?.length &&
    !mlComparison?.models?.length &&
    !logEntries?.length;

  if (allEmpty) {
    return (
      <div className="p-4">
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)] mb-4">
          Intelligence Center
        </h1>
        <EmptyState
          icon={<Brain className="h-10 w-10" />}
          title="No intelligence data"
          description="Data will appear after autopilot runs and strategies generate trades"
        />
      </div>
    );
  }

  return (
    <div className="p-4 space-y-4">
      {/* Header */}
      <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
        Intelligence Center
      </h1>

      {/* Top row: Leaderboard (2/3) + Allocation donut (1/3) */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {/* Strategy Leaderboard */}
        <Card className="xl:col-span-2">
          <CardHeader className="py-3">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <Trophy className="h-4 w-4 text-[var(--color-primary)]" />
              Strategy Leaderboard
              {leaderboard && (
                <Badge variant="secondary" className="text-xs ml-auto">
                  {leaderboard.length} strategies
                </Badge>
              )}
            </CardTitle>
          </CardHeader>
          <CardContent>
            {lbLoading ? (
              <LoadingSkeleton rows={6} />
            ) : sortedLeaderboard.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-[var(--color-surface-3)]">
                      <th className="text-left py-2 px-2 text-xs text-[var(--color-text-muted)]">
                        #
                      </th>
                      <th className="text-left py-2 px-2 text-xs text-[var(--color-text-muted)]">
                        Strategy
                      </th>
                      <th className="text-right py-2 px-2">
                        <SortButton field="score" label="Score" />
                      </th>
                      <th className="text-right py-2 px-2">
                        <SortButton field="sharpe" label="Sharpe" />
                      </th>
                      <th className="text-right py-2 px-2">
                        <SortButton field="pnl" label="P&L" />
                      </th>
                      <th className="text-right py-2 px-2">
                        <SortButton field="win_rate" label="Win Rate" />
                      </th>
                      <th className="text-center py-2 px-2 text-xs text-[var(--color-text-muted)]">
                        Alloc%
                      </th>
                      <th className="text-center py-2 px-2 text-xs text-[var(--color-text-muted)]">
                        Trend
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {sortedLeaderboard.map((entry, i) => (
                      <tr
                        key={entry.strategy_id}
                        className="border-b border-[var(--color-surface-2)] hover:bg-[var(--color-surface-1)] transition-colors"
                      >
                        <td className="py-2 px-2 text-[var(--color-text-muted)]">
                          {i + 1}
                        </td>
                        <td className="py-2 px-2">
                          <div className="flex flex-col">
                            <span className="font-medium text-[var(--color-text-primary)]">
                              {entry.strategy_id}
                            </span>
                            <span className="text-xs text-[var(--color-text-muted)]">
                              {entry.symbol}
                            </span>
                          </div>
                        </td>
                        <td className="py-2 px-2 text-right font-mono text-[var(--color-text-primary)]">
                          {entry.score.toFixed(2)}
                        </td>
                        <td className="py-2 px-2 text-right font-mono text-[var(--color-text-primary)]">
                          {entry.sharpe.toFixed(2)}
                        </td>
                        <td
                          className={`py-2 px-2 text-right font-mono ${
                            entry.pnl >= 0
                              ? "text-[var(--color-profit)]"
                              : "text-[var(--color-loss)]"
                          }`}
                        >
                          {formatINR(entry.pnl)}
                        </td>
                        <td className="py-2 px-2 text-right font-mono text-[var(--color-text-primary)]">
                          {formatPercent(entry.win_rate)}
                        </td>
                        <td className="py-2 px-2 text-center font-mono text-[var(--color-text-secondary)]">
                          {formatPercent(entry.allocation_pct)}
                        </td>
                        <td className="py-2 px-2 flex justify-center">
                          <TrendIcon pnl={entry.pnl} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState title="No leaderboard data" />
            )}
          </CardContent>
        </Card>

        {/* Capital Allocation Donut */}
        <Card>
          <CardHeader className="py-3">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <PieChartIcon className="h-4 w-4 text-[var(--color-primary)]" />
              Capital Allocation
            </CardTitle>
          </CardHeader>
          <CardContent>
            {allocLoading ? (
              <LoadingSkeleton rows={4} />
            ) : allocation && allocation.length > 0 ? (
              <div className="flex flex-col items-center">
                <ResponsiveContainer width="100%" height={240}>
                  <PieChart>
                    <Pie
                      data={allocation}
                      dataKey="weight_pct"
                      nameKey="strategy_type"
                      cx="50%"
                      cy="50%"
                      innerRadius={55}
                      outerRadius={90}
                      paddingAngle={2}
                      label={({ strategy_type, weight_pct }: AllocationEntry) =>
                        `${strategy_type} ${weight_pct.toFixed(0)}%`
                      }
                    >
                      {allocation.map((_, idx) => (
                        <Cell
                          key={idx}
                          fill={CHART_COLORS[idx % CHART_COLORS.length]}
                        />
                      ))}
                    </Pie>
                    <Tooltip
                      formatter={(value: number) => formatPercent(value)}
                      contentStyle={{
                        background: "var(--color-surface-2)",
                        border: "1px solid var(--color-surface-3)",
                        borderRadius: 8,
                        fontSize: 12,
                      }}
                    />
                  </PieChart>
                </ResponsiveContainer>
                <div className="flex flex-wrap gap-2 mt-2 justify-center">
                  {allocation.map((entry, idx) => (
                    <div
                      key={entry.strategy_type}
                      className="flex items-center gap-1 text-xs"
                    >
                      <div
                        className="w-2.5 h-2.5 rounded-full"
                        style={{
                          backgroundColor:
                            CHART_COLORS[idx % CHART_COLORS.length],
                        }}
                      />
                      <span className="text-[var(--color-text-secondary)]">
                        {entry.strategy_type} ({entry.strategy_count})
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <EmptyState title="No allocation data" />
            )}
          </CardContent>
        </Card>
      </div>

      {/* Bottom row: ML Comparison (2/3) + AutoPilot Log (1/3) */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {/* ML Comparison */}
        <Card className="xl:col-span-2">
          <CardHeader className="py-3">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <Brain className="h-4 w-4 text-[var(--color-primary)]" />
              ML vs Baseline Comparison
            </CardTitle>
          </CardHeader>
          <CardContent>
            {mlLoading ? (
              <LoadingSkeleton rows={4} />
            ) : mlComparison?.models && mlComparison.models.length > 0 ? (
              <ResponsiveContainer width="100%" height={280}>
                <BarChart
                  data={mlComparison.models}
                  margin={{ top: 5, right: 20, bottom: 5, left: 0 }}
                >
                  <XAxis
                    dataKey="model_type"
                    tick={{
                      fontSize: 11,
                      fill: "var(--color-text-secondary)",
                    }}
                  />
                  <YAxis
                    tick={{
                      fontSize: 11,
                      fill: "var(--color-text-secondary)",
                    }}
                    tickFormatter={(v: number) => formatPercent(v)}
                  />
                  <Tooltip
                    formatter={(value: number, name: string) => [
                      formatPercent(value),
                      name === "accuracy" ? "ML Accuracy" : "Profit Attribution",
                    ]}
                    contentStyle={{
                      background: "var(--color-surface-2)",
                      border: "1px solid var(--color-surface-3)",
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar
                    dataKey="accuracy"
                    name="ML Accuracy"
                    fill="var(--color-primary)"
                    radius={[4, 4, 0, 0]}
                  />
                  <Bar
                    dataKey="profit_attribution"
                    name="Profit Attribution"
                    fill="var(--color-profit)"
                    radius={[4, 4, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <EmptyState title="No ML comparison data" />
            )}
          </CardContent>
        </Card>

        {/* AutoPilot Log */}
        <Card>
          <CardHeader className="py-3">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <ScrollText className="h-4 w-4 text-[var(--color-primary)]" />
              AutoPilot Log
            </CardTitle>
          </CardHeader>
          <CardContent>
            {logLoading ? (
              <LoadingSkeleton rows={6} />
            ) : logEntries && logEntries.length > 0 ? (
              <div className="space-y-3 max-h-[280px] overflow-y-auto pr-1">
                {logEntries.map((entry, idx) => (
                  <div
                    key={`${entry.date}-${idx}`}
                    className="flex flex-col gap-1 border-b border-[var(--color-surface-2)] pb-2 last:border-0"
                  >
                    <div className="flex items-center justify-between">
                      <Badge
                        variant={
                          entry.action === "rebalance"
                            ? "default"
                            : entry.action === "enable"
                              ? "secondary"
                              : "outline"
                        }
                        className="text-[10px] uppercase"
                      >
                        {entry.action}
                      </Badge>
                      <span className="text-[10px] text-[var(--color-text-muted)]">
                        {formatISTDate(entry.date)}
                      </span>
                    </div>
                    <p className="text-xs text-[var(--color-text-secondary)]">
                      {entry.details}
                    </p>
                    {entry.strategy_id && (
                      <span className="text-[10px] font-mono text-[var(--color-text-muted)]">
                        {entry.strategy_id}
                      </span>
                    )}
                    {entry.outcome && (
                      <span className="text-[10px] text-[var(--color-info)]">
                        {entry.outcome}
                      </span>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState title="No autopilot activity" />
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}