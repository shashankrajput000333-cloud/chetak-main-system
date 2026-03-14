/**
 * E6: Trade Explanation Card — shows WHY the system traded.
 * Glass Cockpit pattern: read-only transparency into signal reasoning,
 * supporting/contradicting factors, sizing rationale, and model provenance.
 */
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { formatINR } from "@/lib/formatters";
import { cn } from "@/lib/utils";

export interface TradeExplanation {
  symbol: string;
  side: "BUY" | "SELL";
  qty: number;
  price: number;
  confidence: number;
  supporting: string[];
  contradicting: string[];
  sizeRationale: string;
  riskGates: number;
  model: string;
}

interface TradeExplanationCardProps {
  trade: TradeExplanation;
  className?: string;
}

function confidencePctlLabel(confidence: number): string {
  if (confidence >= 0.95) return "99th pctl";
  if (confidence >= 0.9) return "95th pctl";
  if (confidence >= 0.75) return "90th pctl";
  if (confidence >= 0.5) return "75th pctl";
  return "50th pctl";
}

export function TradeExplanationCard({ trade, className }: TradeExplanationCardProps) {
  const allGatesPassed = trade.riskGates >= 11;

  return (
    <Card className={cn("h-full", className)} data-testid="trade-explanation-card">
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Trade Explanation
        </CardTitle>
        <div className="flex items-center gap-2 pt-1">
          <Badge
            variant={trade.side === "BUY" ? "default" : "destructive"}
            className="text-[10px] px-1.5"
          >
            {trade.side}
          </Badge>
          <span className="font-medium text-sm">
            {trade.qty} {trade.symbol}
          </span>
          <span className="text-xs text-muted-foreground">@</span>
          <span className="font-mono text-sm tabular-nums">
            {formatINR(trade.price)}
          </span>
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
        {/* Signal confidence */}
        <div className="flex items-center gap-2 text-xs">
          <span className="text-muted-foreground">Signal:</span>
          <span
            className={cn(
              "font-mono font-medium tabular-nums",
              trade.confidence >= 0.7 ? "text-profit" : trade.confidence >= 0.4 ? "text-warn" : "text-loss",
            )}
          >
            {trade.confidence.toFixed(2)}
          </span>
          <span className="text-muted-foreground">
            ({confidencePctlLabel(trade.confidence)})
          </span>
        </div>

        <Separator />

        {/* Supporting factors */}
        {trade.supporting.length > 0 && (
          <div className="space-y-1">
            <span className="text-[11px] text-muted-foreground font-medium">Supporting</span>
            <div className="flex flex-wrap gap-1">
              {trade.supporting.map((factor) => (
                <Badge
                  key={factor}
                  variant="outline"
                  className="text-[10px] text-profit border-profit/30"
                >
                  +{factor}
                </Badge>
              ))}
            </div>
          </div>
        )}

        {/* Contradicting factors */}
        {trade.contradicting.length > 0 && (
          <div className="space-y-1">
            <span className="text-[11px] text-muted-foreground font-medium">Contradicting</span>
            <div className="flex flex-wrap gap-1">
              {trade.contradicting.map((factor) => (
                <Badge
                  key={factor}
                  variant="outline"
                  className="text-[10px] text-loss border-loss/30"
                >
                  -{factor}
                </Badge>
              ))}
            </div>
          </div>
        )}

        <Separator />

        {/* Size rationale */}
        <div className="flex items-start gap-2 text-xs">
          <span className="text-muted-foreground shrink-0">Size:</span>
          <span className="text-foreground">{trade.sizeRationale}</span>
        </div>

        {/* Risk gates */}
        <div className="flex items-center gap-2 text-xs">
          <span className="text-muted-foreground">Risk gates:</span>
          <span
            className={cn(
              "font-mono font-medium",
              allGatesPassed ? "text-profit" : "text-warn",
            )}
          >
            {trade.riskGates}/11 passed
          </span>
        </div>

        {/* Model */}
        <div className="flex items-center gap-2 text-xs">
          <span className="text-muted-foreground">Model:</span>
          <Badge variant="secondary" className="text-[10px]">
            {trade.model}
          </Badge>
        </div>
      </CardContent>
    </Card>
  );
}
