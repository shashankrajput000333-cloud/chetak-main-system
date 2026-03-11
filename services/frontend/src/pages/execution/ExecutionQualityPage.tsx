import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Gauge,
  Clock,
  TrendingDown,
  BarChart3,
  ArrowUpDown,
  Zap,
  Target,
  Activity,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { formatINR, formatISTTime } from "@/lib/formatters";
import { executionApi } from "@/api/endpoints/execution";
import type { BrokerScore, SlippageEntry } from "@/api/endpoints/execution";

function SummaryCards({
  data,
}: {
  data: {
    avg_slippage_bps: number;
    median_slippage_bps: number;
    p95_slippage_bps: number;
    avg_latency_ms: number;
    median_latency_ms: number;
    p95_latency_ms: number;
    fill_rate: number;
    total_orders: number;
    implementation_shortfall_bps: number;
  };
}) {
  return (
    <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
      <Card>
        <CardContent className="py-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <TrendingDown className="h-4 w-4" /> Avg Slippage
          </div>
          <p
            className={cn(
              "mt-1 text-2xl font-semibold font-mono tabular-nums",
              data.avg_slippage_bps <= 5 ? "text-profit" : "text-loss",
            )}
          >
            {data.avg_slippage_bps.toFixed(1)} bps
          </p>
          <p className="text-xs text-muted-foreground">
            p95: {data.p95_slippage_bps.toFixed(1)} bps
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="py-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Clock className="h-4 w-4" /> Avg Latency
          </div>
          <p
            className={cn(
              "mt-1 text-2xl font-semibold font-mono tabular-nums",
              data.avg_latency_ms <= 100 ? "text-profit" : "text-loss",
            )}
          >
            {data.avg_latency_ms.toFixed(0)} ms
          </p>
          <p className="text-xs text-muted-foreground">
            p95: {data.p95_latency_ms.toFixed(0)} ms
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="py-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Target className="h-4 w-4" /> Fill Rate
          </div>
          <p className="mt-1 text-2xl font-semibold font-mono tabular-nums text-primary">
            {(data.fill_rate * 100).toFixed(1)}%
          </p>
          <p className="text-xs text-muted-foreground">
            {data.total_orders} total orders
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="py-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Zap className="h-4 w-4" /> Impl. Shortfall
          </div>
          <p
            className={cn(
              "mt-1 text-2xl font-semibold font-mono tabular-nums",
              data.implementation_shortfall_bps <= 10
                ? "text-profit"
                : "text-loss",
            )}
          >
            {data.implementation_shortfall_bps.toFixed(1)} bps
          </p>
          <p className="text-xs text-muted-foreground">actual vs arrival</p>
        </CardContent>
      </Card>
    </div>
  );
}

function BrokerComparison({ brokers }: { brokers: BrokerScore[] }) {
  if (brokers.length === 0) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <ArrowUpDown className="h-4 w-4" /> Broker Execution Comparison
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-muted-foreground">
                <th className="py-2 text-left font-medium text-xs">Broker</th>
                <th className="py-2 text-right font-medium text-xs">
                  Avg Slippage
                </th>
                <th className="py-2 text-right font-medium text-xs">
                  Avg Latency
                </th>
                <th className="py-2 text-right font-medium text-xs">
                  Fill Rate
                </th>
                <th className="py-2 text-right font-medium text-xs">Orders</th>
                <th className="py-2 text-right font-medium text-xs">
                  Rejected
                </th>
                <th className="py-2 text-center font-medium text-xs">Score</th>
              </tr>
            </thead>
            <tbody>
              {brokers.map((b) => {
                const score =
                  b.fill_rate >= 0.98 && b.avg_slippage_bps <= 3
                    ? "A"
                    : b.fill_rate >= 0.95 && b.avg_slippage_bps <= 5
                      ? "B"
                      : b.fill_rate >= 0.9
                        ? "C"
                        : "D";
                const scoreColor =
                  score === "A"
                    ? "text-profit"
                    : score === "B"
                      ? "text-primary"
                      : score === "C"
                        ? "text-warn"
                        : "text-loss";
                return (
                  <tr
                    key={b.broker}
                    className="border-b border-border/40 last:border-0"
                  >
                    <td className="py-2 font-medium capitalize">
                      {b.broker}
                    </td>
                    <td
                      className={cn(
                        "py-2 text-right font-mono tabular-nums",
                        b.avg_slippage_bps <= 5 ? "text-profit" : "text-loss",
                      )}
                    >
                      {b.avg_slippage_bps.toFixed(1)} bps
                    </td>
                    <td
                      className={cn(
                        "py-2 text-right font-mono tabular-nums",
                        b.avg_latency_ms <= 100 ? "text-profit" : "text-loss",
                      )}
                    >
                      {b.avg_latency_ms.toFixed(0)} ms
                    </td>
                    <td className="py-2 text-right">
                      <div className="flex items-center justify-end gap-1.5">
                        <Progress
                          value={b.fill_rate * 100}
                          className={cn(
                            "h-1.5 w-12",
                            b.fill_rate >= 0.95
                              ? "[&>div]:bg-profit"
                              : "[&>div]:bg-loss",
                          )}
                        />
                        <span className="font-mono text-xs tabular-nums">
                          {(b.fill_rate * 100).toFixed(1)}%
                        </span>
                      </div>
                    </td>
                    <td className="py-2 text-right font-mono tabular-nums text-muted-foreground">
                      {b.total_orders}
                    </td>
                    <td className="py-2 text-right font-mono tabular-nums text-loss">
                      {b.total_rejected}
                    </td>
                    <td className="py-2 text-center">
                      <Badge
                        variant="outline"
                        className={cn("text-[10px] px-1.5", scoreColor)}
                      >
                        {score}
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

function SlippageHistogram({
  distribution,
}: {
  distribution: Array<{ bucket: string; count: number }>;
}) {
  if (distribution.length === 0) return null;
  const maxCount = Math.max(...distribution.map((d) => d.count), 1);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <BarChart3 className="h-4 w-4" /> Slippage Distribution
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="flex items-end gap-1.5" style={{ height: 120 }}>
          {distribution.map((d) => {
            const height = (d.count / maxCount) * 100;
            const isNegative = d.bucket.startsWith("-") || d.bucket.startsWith("<-");
            return (
              <div key={d.bucket} className="flex flex-1 flex-col items-center gap-1">
                <span className="text-[10px] font-mono text-muted-foreground tabular-nums">
                  {d.count}
                </span>
                <div
                  className={cn(
                    "w-full rounded-t",
                    isNegative ? "bg-profit/60" : "bg-loss/60",
                  )}
                  style={{ height: `${Math.max(height, 4)}%` }}
                />
                <span className="text-[9px] text-muted-foreground truncate w-full text-center">
                  {d.bucket}
                </span>
              </div>
            );
          })}
        </div>
        <p className="mt-2 text-xs text-muted-foreground text-center">
          Slippage (basis points) — green = favorable, red = adverse
        </p>
      </CardContent>
    </Card>
  );
}

function RecentFills({ fills }: { fills: SlippageEntry[] }) {
  if (fills.length === 0) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Activity className="h-4 w-4" /> Recent Fills
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-muted-foreground">
                <th className="py-2 text-left font-medium text-xs">Time</th>
                <th className="py-2 text-left font-medium text-xs">Symbol</th>
                <th className="py-2 text-left font-medium text-xs">Side</th>
                <th className="py-2 text-right font-medium text-xs">
                  Expected
                </th>
                <th className="py-2 text-right font-medium text-xs">Filled</th>
                <th className="py-2 text-right font-medium text-xs">
                  Slippage
                </th>
                <th className="py-2 text-right font-medium text-xs">
                  Latency
                </th>
                <th className="py-2 text-left font-medium text-xs">Broker</th>
              </tr>
            </thead>
            <tbody>
              {fills.map((f) => (
                <tr
                  key={f.order_id}
                  className="border-b border-border/40 last:border-0"
                >
                  <td className="py-2 font-mono text-xs text-muted-foreground tabular-nums">
                    {formatISTTime(f.filled_at)}
                  </td>
                  <td className="py-2 font-medium">{f.symbol}</td>
                  <td className="py-2">
                    <Badge
                      variant="outline"
                      className={cn(
                        "text-[10px]",
                        f.side === "buy" ? "text-profit" : "text-loss",
                      )}
                    >
                      {f.side.toUpperCase()}
                    </Badge>
                  </td>
                  <td className="py-2 text-right font-mono tabular-nums">
                    {formatINR(f.expected_price)}
                  </td>
                  <td className="py-2 text-right font-mono tabular-nums">
                    {formatINR(f.fill_price)}
                  </td>
                  <td
                    className={cn(
                      "py-2 text-right font-mono tabular-nums",
                      f.slippage_bps <= 0 ? "text-profit" : "text-loss",
                    )}
                  >
                    {f.slippage_bps > 0 ? "+" : ""}
                    {f.slippage_bps.toFixed(1)} bps
                  </td>
                  <td
                    className={cn(
                      "py-2 text-right font-mono tabular-nums",
                      f.latency_ms <= 100 ? "text-profit" : "text-loss",
                    )}
                  >
                    {f.latency_ms} ms
                  </td>
                  <td className="py-2 capitalize text-muted-foreground">
                    {f.broker}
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

export default function ExecutionQualityPage() {
  const [lookbackDays, setLookbackDays] = useState("30");

  const { data, isLoading } = useQuery({
    queryKey: ["execution-quality", lookbackDays],
    queryFn: () => executionApi.getExecutionQuality({ days: Number(lookbackDays) }),
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="flex items-center gap-2 text-2xl font-semibold">
          <Gauge className="h-6 w-6" /> Execution Quality
        </h1>
        <Select value={lookbackDays} onValueChange={setLookbackDays}>
          <SelectTrigger className="w-[140px]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="7">Last 7 days</SelectItem>
            <SelectItem value="30">Last 30 days</SelectItem>
            <SelectItem value="90">Last 90 days</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {isLoading && (
        <Card>
          <CardContent className="py-8 text-center text-sm text-muted-foreground">
            Loading execution quality data...
          </CardContent>
        </Card>
      )}

      {data && (
        <>
          <SummaryCards data={data.summary} />
          <div className="grid gap-6 md:grid-cols-2">
            <SlippageHistogram distribution={data.slippage_distribution} />
            <BrokerComparison brokers={data.by_broker} />
          </div>
          <RecentFills fills={data.recent_fills} />
        </>
      )}
    </div>
  );
}
