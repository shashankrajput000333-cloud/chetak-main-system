import { Timer } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export interface LatencyData {
  feedArrival: number;
  strategyCompute: number;
  orderGeneration: number;
  brokerSubmit: number;
  exchangeConfirm: number;
}

export interface LatencyPercentiles {
  p50: number;
  p95: number;
  p99: number;
}

interface LatencyWaterfallProps {
  data: LatencyData;
  percentiles?: LatencyPercentiles;
}

const segments: { key: keyof LatencyData; label: string; color: string }[] = [
  { key: "feedArrival", label: "Feed", color: "bg-blue-500" },
  { key: "strategyCompute", label: "Strategy", color: "bg-violet-500" },
  { key: "orderGeneration", label: "Order Gen", color: "bg-amber-500" },
  { key: "brokerSubmit", label: "Broker", color: "bg-emerald-500" },
  { key: "exchangeConfirm", label: "Exchange", color: "bg-rose-500" },
];

export default function LatencyWaterfall({
  data,
  percentiles,
}: LatencyWaterfallProps) {
  const total =
    data.feedArrival +
    data.strategyCompute +
    data.orderGeneration +
    data.brokerSubmit +
    data.exchangeConfirm;

  return (
    <Card data-testid="latency-waterfall">
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Timer className="h-4 w-4" /> Tick-to-Trade Latency
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Stacked bar */}
        <div className="space-y-2">
          <div className="flex h-7 w-full overflow-hidden rounded-md">
            {segments.map((seg) => {
              const value = data[seg.key];
              const pct = total > 0 ? (value / total) * 100 : 0;
              if (pct <= 0) return null;
              return (
                <div
                  key={seg.key}
                  className={cn("flex items-center justify-center text-[10px] text-white font-medium", seg.color)}
                  style={{ width: `${pct}%` }}
                  title={`${seg.label}: ${value.toFixed(1)}ms`}
                >
                  {pct > 10 ? `${value.toFixed(0)}` : ""}
                </div>
              );
            })}
          </div>

          {/* Total */}
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted-foreground">Total latency</span>
            <span className="font-mono-price font-semibold">
              {total.toFixed(1)} ms
            </span>
          </div>
        </div>

        {/* Legend */}
        <div className="flex flex-wrap gap-3">
          {segments.map((seg) => (
            <div key={seg.key} className="flex items-center gap-1.5 text-xs">
              <div className={cn("h-2.5 w-2.5 rounded-sm", seg.color)} />
              <span className="text-muted-foreground">{seg.label}</span>
              <span className="font-mono-price">{data[seg.key].toFixed(1)}ms</span>
            </div>
          ))}
        </div>

        {/* Percentiles */}
        {percentiles && (
          <div className="flex gap-2">
            <Badge variant="outline" className="text-xs font-mono-price">
              p50: {percentiles.p50.toFixed(1)}ms
            </Badge>
            <Badge variant="outline" className="text-xs font-mono-price">
              p95: {percentiles.p95.toFixed(1)}ms
            </Badge>
            <Badge
              variant="outline"
              className={cn(
                "text-xs font-mono-price",
                percentiles.p99 > 100 && "text-loss border-loss/50",
              )}
            >
              p99: {percentiles.p99.toFixed(1)}ms
            </Badge>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
