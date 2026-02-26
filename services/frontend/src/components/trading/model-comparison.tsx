/**
 * Champion vs Challenger Model Comparison.
 * Side-by-side metrics comparison for ML model transparency.
 */
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { cn } from "@/lib/utils";
import { Trophy, FlaskConical } from "lucide-react";

export interface ModelMetrics {
  name: string;
  accuracy: number;
  avgConfidence: number;
  pnlContribution: number;
  signalCount: number;
  avgLatencyMs?: number;
}

interface ModelComparisonProps {
  champion: ModelMetrics;
  challenger: ModelMetrics;
  className?: string;
}

function MetricRow({
  label,
  champVal,
  challVal,
  format = "number",
  higherIsBetter = true,
}: {
  label: string;
  champVal: number;
  challVal: number;
  format?: "number" | "percent" | "currency" | "ms";
  higherIsBetter?: boolean;
}) {
  const champBetter = higherIsBetter ? champVal >= challVal : champVal <= challVal;

  const fmt = (v: number) => {
    switch (format) {
      case "percent":
        return `${(v * 100).toFixed(1)}%`;
      case "currency":
        return `${v >= 0 ? "+" : ""}${v.toLocaleString("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 })}`;
      case "ms":
        return `${v.toFixed(0)}ms`;
      default:
        return v.toLocaleString();
    }
  };

  return (
    <div className="grid grid-cols-3 items-center gap-2 py-1.5 border-b border-border/20 last:border-0">
      <span className="text-xs text-muted-foreground">{label}</span>
      <span
        className={cn(
          "text-right font-mono text-xs",
          champBetter ? "text-profit font-medium" : "text-muted-foreground",
        )}
      >
        {fmt(champVal)}
      </span>
      <span
        className={cn(
          "text-right font-mono text-xs",
          !champBetter ? "text-profit font-medium" : "text-muted-foreground",
        )}
      >
        {fmt(challVal)}
      </span>
    </div>
  );
}

export function ModelComparison({ champion, challenger, className }: ModelComparisonProps) {
  const champAccPct = champion.accuracy * 100;
  const challAccPct = challenger.accuracy * 100;

  return (
    <Card className={cn("flex flex-col", className)}>
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Model Comparison
        </CardTitle>
        {/* Column headers */}
        <div className="grid grid-cols-3 gap-2 pt-2">
          <div />
          <div className="flex items-center justify-end gap-1">
            <Trophy className="h-3 w-3 text-amber-500" />
            <Badge variant="default" className="text-[10px]">Champion</Badge>
          </div>
          <div className="flex items-center justify-end gap-1">
            <FlaskConical className="h-3 w-3 text-info" />
            <Badge variant="secondary" className="text-[10px]">Challenger</Badge>
          </div>
        </div>
      </CardHeader>
      <CardContent className="space-y-1">
        {/* Name row */}
        <div className="grid grid-cols-3 items-center gap-2 pb-2">
          <span className="text-xs text-muted-foreground">Model</span>
          <span className="text-right text-xs font-medium truncate">{champion.name}</span>
          <span className="text-right text-xs font-medium truncate">{challenger.name}</span>
        </div>

        {/* Accuracy with visual bars */}
        <div className="space-y-1">
          <div className="grid grid-cols-3 items-center gap-2">
            <span className="text-xs text-muted-foreground">Accuracy</span>
            <span className={cn(
              "text-right font-mono text-xs",
              champAccPct >= challAccPct ? "text-profit font-medium" : "text-muted-foreground",
            )}>
              {champAccPct.toFixed(1)}%
            </span>
            <span className={cn(
              "text-right font-mono text-xs",
              challAccPct > champAccPct ? "text-profit font-medium" : "text-muted-foreground",
            )}>
              {challAccPct.toFixed(1)}%
            </span>
          </div>
          <div className="grid grid-cols-3 gap-2">
            <div />
            <Progress value={champAccPct} className="h-1" />
            <Progress value={challAccPct} className="h-1" />
          </div>
        </div>

        <MetricRow label="Avg Confidence" champVal={champion.avgConfidence} challVal={challenger.avgConfidence} format="percent" />
        <MetricRow label="P&L Contribution" champVal={champion.pnlContribution} challVal={challenger.pnlContribution} format="currency" />
        <MetricRow label="Signal Count" champVal={champion.signalCount} challVal={challenger.signalCount} />
        {champion.avgLatencyMs != null && challenger.avgLatencyMs != null && (
          <MetricRow label="Avg Latency" champVal={champion.avgLatencyMs} challVal={challenger.avgLatencyMs} format="ms" higherIsBetter={false} />
        )}
      </CardContent>
    </Card>
  );
}
