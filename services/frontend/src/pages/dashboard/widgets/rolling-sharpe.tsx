/**
 * Rolling Sharpe Widget — time-series of rolling Sharpe/Sortino ratios.
 * Uses existing GET /analytics/rolling-metrics endpoint.
 */
import { useQuery } from "@tanstack/react-query";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
} from "recharts";
import { cn } from "@/lib/utils";
import api from "@/api/client";

interface RollingEntry {
  date: string;
  sharpe_30: number;
  sharpe_60: number;
  sharpe_90: number;
  sortino_30: number;
}

export function RollingSharpe() {
  const { data } = useQuery({
    queryKey: ["rolling-metrics"],
    queryFn: async () => {
      const res = await api.get("/analytics/rolling-metrics");
      return (res.data?.entries ?? []) as RollingEntry[];
    },
    staleTime: 60_000,
    refetchInterval: 120_000,
  });

  const entries = data ?? [];

  if (entries.length === 0) {
    return (
      <div className="flex h-full items-center justify-center">
        <p className="text-sm text-muted-foreground">
          Need 30+ trading days for rolling metrics
        </p>
      </div>
    );
  }

  const latest = entries[entries.length - 1];

  return (
    <div className="flex h-full flex-col gap-2">
      {/* Current values */}
      <div className="flex gap-4 text-xs px-1">
        <div>
          <span className="text-muted-foreground">Sharpe 30d: </span>
          <span
            className={cn(
              "font-mono-price font-medium",
              latest.sharpe_30 >= 1
                ? "text-profit"
                : latest.sharpe_30 >= 0
                  ? "text-foreground"
                  : "text-loss",
            )}
          >
            {latest.sharpe_30.toFixed(2)}
          </span>
        </div>
        <div>
          <span className="text-muted-foreground">Sortino: </span>
          <span
            className={cn(
              "font-mono-price font-medium",
              latest.sortino_30 >= 1.5 ? "text-profit" : "text-foreground",
            )}
          >
            {latest.sortino_30.toFixed(2)}
          </span>
        </div>
      </div>

      {/* Chart */}
      <div className="flex-1 min-h-0">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={entries}
            margin={{ top: 5, right: 5, left: -10, bottom: 5 }}
          >
            <XAxis
              dataKey="date"
              tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }}
              tickFormatter={(d: string) => d.slice(5)}
            />
            <YAxis
              tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }}
              domain={["auto", "auto"]}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--color-card)",
                border: "1px solid var(--color-border)",
                borderRadius: "6px",
                fontSize: "11px",
              }}
            />
            <ReferenceLine
              y={1}
              stroke="rgba(107, 114, 128, 0.3)"
              strokeDasharray="3 3"
              label={{
                value: "Sharpe=1",
                fontSize: 9,
                fill: "#6b7280",
              }}
            />
            <ReferenceLine
              y={0}
              stroke="rgba(239, 68, 68, 0.2)"
              strokeDasharray="3 3"
            />
            <Line
              dataKey="sharpe_30"
              stroke="var(--color-profit)"
              dot={false}
              strokeWidth={1.5}
              name="Sharpe 30d"
            />
            <Line
              dataKey="sharpe_90"
              stroke="var(--color-primary)"
              dot={false}
              strokeWidth={1}
              opacity={0.6}
              name="Sharpe 90d"
            />
            <Line
              dataKey="sortino_30"
              stroke="var(--color-warn)"
              dot={false}
              strokeWidth={1}
              opacity={0.5}
              name="Sortino 30d"
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
