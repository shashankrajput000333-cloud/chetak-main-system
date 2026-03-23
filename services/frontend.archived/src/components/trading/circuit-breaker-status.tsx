/**
 * E17: Circuit Breaker Status — per-symbol circuit limit proximity.
 * Glass Cockpit pattern: read-only view of how close each symbol
 * is to its upper/lower circuit breaker limits.
 *
 * Color thresholds:
 *   Green  = safe (>5% from circuit)
 *   Yellow = caution (2-5%)
 *   Red    = danger (<2%)
 */
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatINR } from "@/lib/formatters";
import { cn } from "@/lib/utils";

export interface CircuitBreakerSymbol {
  symbol: string;
  upperCircuit: number;
  lowerCircuit: number;
  ltp: number;
  distancePct: number;
}

interface CircuitBreakerStatusProps {
  symbols: CircuitBreakerSymbol[];
  className?: string;
}

function distanceColor(pct: number): string {
  if (pct < 2) return "text-loss";
  if (pct < 5) return "text-warn";
  return "text-profit";
}

function distanceBadgeVariant(pct: number): "destructive" | "secondary" | "default" {
  if (pct < 2) return "destructive";
  if (pct < 5) return "secondary";
  return "default";
}

function distanceLabel(pct: number): string {
  if (pct < 2) return "Danger";
  if (pct < 5) return "Caution";
  return "Safe";
}

export function CircuitBreakerStatus({ symbols, className }: CircuitBreakerStatusProps) {
  const dangerCount = symbols.filter((s) => s.distancePct < 2).length;
  const cautionCount = symbols.filter((s) => s.distancePct >= 2 && s.distancePct < 5).length;

  return (
    <Card className={cn("h-full flex flex-col", className)} data-testid="circuit-breaker-status">
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Circuit Breaker Status
        </CardTitle>
        <div className="flex items-center gap-2 pt-1">
          {dangerCount > 0 && (
            <Badge variant="destructive" className="text-[10px]">
              {dangerCount} Danger
            </Badge>
          )}
          {cautionCount > 0 && (
            <Badge variant="secondary" className="text-[10px]">
              {cautionCount} Caution
            </Badge>
          )}
          {dangerCount === 0 && cautionCount === 0 && (
            <Badge variant="default" className="text-[10px]">
              All Safe
            </Badge>
          )}
        </div>
      </CardHeader>

      <CardContent className="flex-1 min-h-0 overflow-auto">
        {symbols.length === 0 ? (
          <p className="text-xs text-muted-foreground text-center py-6">
            No circuit breaker data
          </p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="text-xs h-7">Symbol</TableHead>
                <TableHead className="text-xs text-right h-7">LTP</TableHead>
                <TableHead className="text-xs text-right h-7">Lower</TableHead>
                <TableHead className="text-xs text-right h-7">Upper</TableHead>
                <TableHead className="text-xs text-right h-7">Distance</TableHead>
                <TableHead className="text-xs h-7">Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {symbols.map((s) => (
                <TableRow key={s.symbol}>
                  <TableCell className="text-xs font-medium py-1.5">
                    {s.symbol}
                  </TableCell>
                  <TableCell className="text-right font-mono text-xs py-1.5 tabular-nums">
                    {formatINR(s.ltp)}
                  </TableCell>
                  <TableCell className="text-right font-mono text-xs py-1.5 tabular-nums text-muted-foreground">
                    {formatINR(s.lowerCircuit)}
                  </TableCell>
                  <TableCell className="text-right font-mono text-xs py-1.5 tabular-nums text-muted-foreground">
                    {formatINR(s.upperCircuit)}
                  </TableCell>
                  <TableCell className="text-right py-1.5">
                    <span
                      className={cn(
                        "font-mono text-xs tabular-nums font-medium",
                        distanceColor(s.distancePct),
                      )}
                    >
                      {s.distancePct.toFixed(1)}%
                    </span>
                  </TableCell>
                  <TableCell className="py-1.5">
                    <Badge
                      variant={distanceBadgeVariant(s.distancePct)}
                      className="text-[9px] px-1"
                    >
                      {distanceLabel(s.distancePct)}
                    </Badge>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
