import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Grid3x3, AlertTriangle, TrendingUp } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { correlationApi } from "@/api/endpoints/correlation";

/**
 * Maps a correlation value (-1 to +1) to an HSL color.
 * -1 = deep red, 0 = neutral gray, +1 = deep green.
 */
function correlationColor(value: number): string {
  if (value >= 0) {
    // Green scale: 0 = gray, 1 = vivid green
    const intensity = Math.round(value * 100);
    return `hsl(142 ${intensity}% ${50 - value * 15}%)`;
  }
  // Red scale: 0 = gray, -1 = vivid red
  const intensity = Math.round(Math.abs(value) * 100);
  return `hsl(0 ${intensity}% ${50 + value * 15}%)`;
}

function HeatmapGrid({
  strategies,
  matrix,
}: {
  strategies: string[];
  matrix: number[][];
}) {
  const n = strategies.length;
  if (n === 0) return null;

  // Cell size adapts to number of strategies
  const cellSize = n <= 6 ? 64 : n <= 10 ? 48 : 36;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Grid3x3 className="h-4 w-4" /> Correlation Heatmap
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <div className="inline-block">
            {/* Header row */}
            <div className="flex">
              <div style={{ width: cellSize * 2, minWidth: cellSize * 2 }} />
              {strategies.map((s) => (
                <div
                  key={`h-${s}`}
                  style={{ width: cellSize, minWidth: cellSize }}
                  className="text-center"
                >
                  <span
                    className="inline-block -rotate-45 origin-bottom-left text-[10px] text-muted-foreground truncate"
                    style={{ maxWidth: cellSize * 1.4 }}
                    title={s}
                  >
                    {s}
                  </span>
                </div>
              ))}
            </div>

            {/* Matrix rows */}
            {strategies.map((rowName, ri) => (
              <div key={rowName} className="flex items-center">
                <div
                  style={{ width: cellSize * 2, minWidth: cellSize * 2 }}
                  className="pr-2 text-right text-xs text-muted-foreground truncate"
                  title={rowName}
                >
                  {rowName}
                </div>
                {strategies.map((colName, ci) => {
                  const val = matrix[ri]?.[ci] ?? 0;
                  const isDiagonal = ri === ci;
                  return (
                    <Tooltip key={`${ri}-${ci}`} delayDuration={0}>
                      <TooltipTrigger asChild>
                        <div
                          style={{
                            width: cellSize,
                            height: cellSize,
                            minWidth: cellSize,
                            backgroundColor: isDiagonal
                              ? "hsl(var(--muted))"
                              : correlationColor(val),
                          }}
                          className={cn(
                            "flex items-center justify-center border border-background/50 text-[10px] font-mono tabular-nums cursor-default transition-opacity hover:opacity-80",
                            isDiagonal
                              ? "text-muted-foreground"
                              : Math.abs(val) > 0.5
                                ? "text-white font-medium"
                                : "text-foreground/80",
                          )}
                        >
                          {isDiagonal ? "1.00" : val.toFixed(2)}
                        </div>
                      </TooltipTrigger>
                      <TooltipContent>
                        <p className="text-xs">
                          {rowName} vs {colName}:{" "}
                          <span className="font-mono font-medium">
                            {val.toFixed(4)}
                          </span>
                        </p>
                      </TooltipContent>
                    </Tooltip>
                  );
                })}
              </div>
            ))}
          </div>
        </div>

        {/* Legend */}
        <div className="mt-4 flex items-center justify-center gap-2">
          <span className="text-[10px] text-muted-foreground">-1.0</span>
          <div className="flex h-3 w-48 rounded overflow-hidden">
            {Array.from({ length: 20 }).map((_, i) => (
              <div
                key={i}
                className="flex-1"
                style={{
                  backgroundColor: correlationColor((i - 10) / 10),
                }}
              />
            ))}
          </div>
          <span className="text-[10px] text-muted-foreground">+1.0</span>
        </div>
      </CardContent>
    </Card>
  );
}

function HighCorrelationWarnings({
  pairs,
  highCount,
}: {
  pairs: Array<{ strategy_a: string; strategy_b: string; correlation: number }>;
  highCount: number;
}) {
  // Only show pairs with |correlation| > 0.7
  const highPairs = pairs.filter((p) => Math.abs(p.correlation) > 0.7);

  if (highPairs.length === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center py-8 text-muted-foreground">
          <TrendingUp className="mb-2 h-8 w-8 opacity-40" />
          <span className="text-sm">
            No high correlations detected — portfolio is well-diversified
          </span>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <AlertTriangle className="h-4 w-4 text-warn" /> High Correlation Pairs
          <Badge variant="outline" className="ml-auto text-warn">
            {highCount} pairs
          </Badge>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {highPairs
          .sort((a, b) => Math.abs(b.correlation) - Math.abs(a.correlation))
          .map((p) => {
            const isPositive = p.correlation > 0;
            return (
              <div
                key={`${p.strategy_a}-${p.strategy_b}`}
                className="flex items-center gap-3 rounded-lg bg-muted/50 px-3 py-2"
              >
                <span className="text-sm font-medium">{p.strategy_a}</span>
                <span className="text-xs text-muted-foreground">&harr;</span>
                <span className="text-sm font-medium">{p.strategy_b}</span>
                <span
                  className={cn(
                    "ml-auto font-mono text-sm tabular-nums font-medium",
                    isPositive ? "text-loss" : "text-profit",
                  )}
                >
                  {p.correlation > 0 ? "+" : ""}
                  {p.correlation.toFixed(3)}
                </span>
                <Badge
                  variant="outline"
                  className={cn(
                    "text-[10px]",
                    Math.abs(p.correlation) > 0.9
                      ? "text-loss"
                      : "text-warn",
                  )}
                >
                  {Math.abs(p.correlation) > 0.9 ? "Critical" : "Warning"}
                </Badge>
              </div>
            );
          })}
        <p className="text-xs text-muted-foreground mt-2">
          High positive correlation reduces diversification benefit. Consider
          disabling one strategy in correlated pairs.
        </p>
      </CardContent>
    </Card>
  );
}

export default function CorrelationMatrixPage() {
  const [lookback, setLookback] = useState("30");

  const { data, isLoading } = useQuery({
    queryKey: ["strategy-correlations", lookback],
    queryFn: () =>
      correlationApi.getStrategyCorrelations(Number(lookback)),
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="flex items-center gap-2 text-2xl font-semibold">
          <Grid3x3 className="h-6 w-6" /> Strategy Correlations
        </h1>
        <Select value={lookback} onValueChange={setLookback}>
          <SelectTrigger className="w-[140px]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="14">14 days</SelectItem>
            <SelectItem value="30">30 days</SelectItem>
            <SelectItem value="60">60 days</SelectItem>
            <SelectItem value="90">90 days</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {isLoading && (
        <Card>
          <CardContent className="py-8 text-center text-sm text-muted-foreground">
            Loading correlation data...
          </CardContent>
        </Card>
      )}

      {data && (
        <>
          <HeatmapGrid strategies={data.strategies} matrix={data.matrix} />
          <HighCorrelationWarnings
            pairs={data.pairs}
            highCount={data.high_correlation_count}
          />
        </>
      )}
    </div>
  );
}
