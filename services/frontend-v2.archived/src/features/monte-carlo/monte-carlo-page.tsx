import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import {
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { Dices, Play, AlertTriangle } from "lucide-react";
import { toast } from "sonner";
import { monteCarloApi } from "@/api/endpoints/monte-carlo";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatINR, formatPercent } from "@/lib/formatters";
import type { MonteCarloRequest, MonteCarloResult } from "@/types/monte-carlo";

/** Max equity paths to render (performance guard). */
const MAX_PATHS = 20;

/** Semi-transparent palette for overlaid equity paths. */
const PATH_COLORS = [
  "rgba(59,130,246,0.35)",
  "rgba(168,85,247,0.35)",
  "rgba(34,197,94,0.35)",
  "rgba(249,115,22,0.35)",
  "rgba(236,72,153,0.35)",
  "rgba(14,165,233,0.35)",
  "rgba(234,179,8,0.35)",
  "rgba(99,102,241,0.35)",
  "rgba(244,63,94,0.35)",
  "rgba(20,184,166,0.35)",
];

function parsePnls(raw: string): number[] | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const parts = trimmed.split(/[,\s]+/).filter(Boolean);
  const nums: number[] = [];
  for (const p of parts) {
    const n = Number(p);
    if (Number.isNaN(n)) return null;
    nums.push(n);
  }
  return nums.length > 0 ? nums : null;
}

interface PathDataPoint {
  trade: number;
  [key: string]: number;
}

function buildPathData(paths: number[][]): PathDataPoint[] {
  if (paths.length === 0) return [];
  const sampled = paths.slice(0, MAX_PATHS);
  const length = sampled[0].length;
  const data: PathDataPoint[] = [];
  for (let i = 0; i < length; i++) {
    const point: PathDataPoint = { trade: i };
    for (let j = 0; j < sampled.length; j++) {
      point[`p${j}`] = sampled[j][i];
    }
    data.push(point);
  }
  return data;
}

function SummaryCard({
  label,
  value,
  color,
}: {
  label: string;
  value: string;
  color?: string;
}) {
  return (
    <Card className="bg-[var(--color-surface-2)] border-[var(--color-surface-3)]">
      <CardContent className="pt-4 pb-4">
        <p className="text-xs text-[var(--color-text-muted)] mb-1">{label}</p>
        <p
          className="text-lg font-semibold"
          style={{ color: color ?? "var(--color-text-primary)" }}
        >
          {value}
        </p>
      </CardContent>
    </Card>
  );
}

function ResultsSection({ result }: { result: MonteCarloResult }) {
  const pathData = buildPathData(result.equity_paths);
  const pathKeys = result.equity_paths
    .slice(0, MAX_PATHS)
    .map((_, i) => `p${i}`);

  const ruinPct = result.probability_of_ruin * 100;
  const ruinColor =
    ruinPct > 25
      ? "var(--color-loss)"
      : ruinPct > 10
        ? "var(--color-warning, #f59e0b)"
        : "var(--color-profit)";

  return (
    <div className="space-y-4">
      {/* Summary cards */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <SummaryCard
          label="Median Equity"
          value={formatINR(result.median_final_equity)}
        />
        <SummaryCard
          label="Mean Equity"
          value={formatINR(result.mean_final_equity)}
        />
        <SummaryCard
          label="5th Percentile"
          value={formatINR(result.percentile_5)}
          color="var(--color-loss)"
        />
        <SummaryCard
          label="95th Percentile"
          value={formatINR(result.percentile_95)}
          color="var(--color-profit)"
        />
        <SummaryCard
          label="Prob. of Ruin"
          value={formatPercent(ruinPct)}
          color={ruinColor}
        />
      </div>

      {/* Equity paths chart */}
      <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
        <CardHeader>
          <CardTitle className="text-sm text-[var(--color-text-primary)]">
            Equity Paths ({Math.min(result.equity_paths.length, MAX_PATHS)} of{" "}
            {result.simulations} shown)
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={pathData}
                margin={{ top: 5, right: 10, bottom: 5, left: 10 }}
              >
                <XAxis
                  dataKey="trade"
                  tick={{ fontSize: 11, fill: "var(--color-text-muted)" }}
                  axisLine={false}
                  tickLine={false}
                  label={{
                    value: "Trade #",
                    position: "insideBottomRight",
                    offset: -5,
                    fontSize: 11,
                    fill: "var(--color-text-muted)",
                  }}
                />
                <YAxis
                  tickFormatter={(v: number) => formatINR(v)}
                  tick={{ fontSize: 11, fill: "var(--color-text-muted)" }}
                  axisLine={false}
                  tickLine={false}
                  width={70}
                />
                <Tooltip
                  contentStyle={{
                    background: "var(--color-surface-2)",
                    border: "1px solid var(--color-border)",
                    borderRadius: "6px",
                    fontSize: 12,
                  }}
                  labelFormatter={(v: number) => `Trade ${v}`}
                  formatter={(value: number) => [formatINR(value), ""]}
                  labelStyle={{ color: "var(--color-text-secondary)" }}
                />
                {pathKeys.map((key, i) => (
                  <Line
                    key={key}
                    type="monotone"
                    dataKey={key}
                    stroke={PATH_COLORS[i % PATH_COLORS.length]}
                    strokeWidth={1.5}
                    dot={false}
                    isAnimationActive={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>

      {/* Distribution histogram */}
      <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
        <CardHeader>
          <CardTitle className="text-sm text-[var(--color-text-primary)]">
            Final Equity Distribution
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={result.distribution}
                margin={{ top: 5, right: 10, bottom: 5, left: 10 }}
              >
                <XAxis
                  dataKey="bucket"
                  tickFormatter={(v: number) => formatINR(v)}
                  tick={{ fontSize: 10, fill: "var(--color-text-muted)" }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fontSize: 11, fill: "var(--color-text-muted)" }}
                  axisLine={false}
                  tickLine={false}
                  width={40}
                />
                <Tooltip
                  contentStyle={{
                    background: "var(--color-surface-2)",
                    border: "1px solid var(--color-border)",
                    borderRadius: "6px",
                    fontSize: 12,
                  }}
                  formatter={(value: number) => [value, "Count"]}
                  labelFormatter={(v: number) => formatINR(v)}
                  labelStyle={{ color: "var(--color-text-secondary)" }}
                />
                <Bar
                  dataKey="count"
                  fill="var(--color-primary)"
                  radius={[3, 3, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

export default function MonteCarloPage() {
  const [pnlText, setPnlText] = useState("");
  const [numSimulations, setNumSimulations] = useState("1000");
  const [initialCapital, setInitialCapital] = useState("1000");
  const [ruinThreshold, setRuinThreshold] = useState("0.5");
  const [numTradesForward, setNumTradesForward] = useState("100");

  const mutation = useMutation({
    mutationFn: (data: MonteCarloRequest) =>
      monteCarloApi.run(data).then((r) => r.data),
    onError: () => {
      toast.error("Monte Carlo simulation failed");
    },
  });

  function handleRun() {
    const pnls = parsePnls(pnlText);
    if (!pnls) {
      toast.error("Enter valid comma-separated P&L values");
      return;
    }
    if (pnls.length < 2) {
      toast.error("At least 2 trade P&L values required");
      return;
    }

    mutation.mutate({
      trade_pnls: pnls,
      num_simulations: Number(numSimulations) || 1000,
      initial_capital: Number(initialCapital) || 1000,
      ruin_threshold: Number(ruinThreshold) || 0.5,
      num_trades_forward: Number(numTradesForward) || 100,
    });
  }

  return (
    <div className="p-4 space-y-4">
      {/* Header */}
      <div className="flex items-center gap-2">
        <Dices size={20} className="text-[var(--color-primary)]" />
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
          Monte Carlo Simulation
        </h1>
      </div>

      {/* Input form */}
      <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
        <CardHeader>
          <CardTitle className="text-sm text-[var(--color-text-primary)]">
            Simulation Parameters
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* Trade P&Ls textarea */}
          <div className="space-y-1.5">
            <Label className="text-xs text-[var(--color-text-secondary)]">
              Trade P&Ls (comma-separated)
            </Label>
            <textarea
              value={pnlText}
              onChange={(e) => setPnlText(e.target.value)}
              placeholder="e.g. 50, -20, 30, -10, 80, -40, 25"
              rows={3}
              className="w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-xs placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-ring/50 focus-visible:ring-[3px] outline-none dark:bg-input/30"
            />
          </div>

          {/* Numeric params row */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="space-y-1.5">
              <Label className="text-xs text-[var(--color-text-secondary)]">
                Simulations
              </Label>
              <Input
                type="number"
                value={numSimulations}
                onChange={(e) => setNumSimulations(e.target.value)}
                min={100}
                max={100000}
                className="h-8 text-sm"
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs text-[var(--color-text-secondary)]">
                Initial Capital
              </Label>
              <Input
                type="number"
                value={initialCapital}
                onChange={(e) => setInitialCapital(e.target.value)}
                min={1}
                className="h-8 text-sm"
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs text-[var(--color-text-secondary)]">
                Ruin Threshold (fraction)
              </Label>
              <Input
                type="number"
                value={ruinThreshold}
                onChange={(e) => setRuinThreshold(e.target.value)}
                min={0}
                max={1}
                step={0.05}
                className="h-8 text-sm"
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs text-[var(--color-text-secondary)]">
                Trades Forward
              </Label>
              <Input
                type="number"
                value={numTradesForward}
                onChange={(e) => setNumTradesForward(e.target.value)}
                min={10}
                max={10000}
                className="h-8 text-sm"
              />
            </div>
          </div>

          {/* Run button */}
          <div className="flex items-center gap-3">
            <Button onClick={handleRun} disabled={mutation.isPending}>
              <Play size={16} />
              {mutation.isPending ? "Running..." : "Run Simulation"}
            </Button>
            {mutation.isPending && (
              <span className="text-xs text-[var(--color-text-muted)]">
                Simulating {numSimulations} paths...
              </span>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Error state */}
      {mutation.isError && (
        <Card className="bg-[var(--color-surface-1)] border-[var(--color-loss)]">
          <CardContent className="pt-4 pb-4">
            <div className="flex items-center gap-2 text-[var(--color-loss)]">
              <AlertTriangle size={16} />
              <span className="text-sm">
                Simulation failed. Check your inputs and try again.
              </span>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Results */}
      {mutation.data ? (
        <ResultsSection result={mutation.data} />
      ) : (
        !mutation.isPending &&
        !mutation.isError && (
          <EmptyState
            icon={<Dices size={32} />}
            title="No simulation results"
            description="Enter your trade P&L history and run the Monte Carlo simulation to see equity projections."
          />
        )
      )}
    </div>
  );
}