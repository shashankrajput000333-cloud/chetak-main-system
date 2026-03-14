/**
 * E7: Signal Rejection Log — shows signals NOT traded.
 * Glass Cockpit pattern: read-only transparency into why opportunities were skipped.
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
import { formatISTTime } from "@/lib/formatters";
import { cn } from "@/lib/utils";

export interface SignalRejection {
  symbol: string;
  direction: "BUY" | "SELL";
  confidence: number;
  reason: string;
  timestamp: number;
  historicalWinRate?: number;
}

interface SignalRejectionLogProps {
  rejections: SignalRejection[];
  className?: string;
}

export function SignalRejectionLog({ rejections, className }: SignalRejectionLogProps) {
  return (
    <Card className={cn("h-full flex flex-col", className)} data-testid="signal-rejection-log">
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Signal Rejections
        </CardTitle>
        <p className="text-[11px] text-muted-foreground">
          {rejections.length} signal{rejections.length !== 1 ? "s" : ""} rejected today
        </p>
      </CardHeader>

      <CardContent className="flex-1 min-h-0 overflow-auto">
        {rejections.length === 0 ? (
          <p className="text-xs text-muted-foreground text-center py-6">
            No rejected signals
          </p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="text-xs h-7">Symbol</TableHead>
                <TableHead className="text-xs h-7">Dir</TableHead>
                <TableHead className="text-xs text-right h-7">Conf</TableHead>
                <TableHead className="text-xs h-7">Reason</TableHead>
                <TableHead className="text-xs text-right h-7">Win%</TableHead>
                <TableHead className="text-xs text-right h-7">Time</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rejections.map((r, idx) => (
                <TableRow key={`${r.symbol}-${r.timestamp}-${idx}`}>
                  <TableCell className="text-xs font-medium py-1.5">
                    {r.symbol}
                  </TableCell>
                  <TableCell className="py-1.5">
                    <Badge
                      variant={r.direction === "BUY" ? "default" : "destructive"}
                      className="text-[9px] px-1"
                    >
                      {r.direction}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-right py-1.5">
                    <span
                      className={cn(
                        "font-mono text-xs tabular-nums",
                        r.confidence >= 0.7 ? "text-profit" : r.confidence >= 0.4 ? "text-warn" : "text-loss",
                      )}
                    >
                      {(r.confidence * 100).toFixed(0)}%
                    </span>
                  </TableCell>
                  <TableCell className="text-xs py-1.5 max-w-[180px] truncate text-muted-foreground">
                    {r.reason}
                  </TableCell>
                  <TableCell className="text-right py-1.5">
                    {r.historicalWinRate != null ? (
                      <span
                        className={cn(
                          "font-mono text-xs tabular-nums",
                          r.historicalWinRate >= 50 ? "text-profit" : "text-loss",
                        )}
                      >
                        {r.historicalWinRate.toFixed(0)}%
                      </span>
                    ) : (
                      <span className="text-[10px] text-muted-foreground">--</span>
                    )}
                  </TableCell>
                  <TableCell className="text-right font-mono text-[10px] text-muted-foreground py-1.5">
                    {formatISTTime(r.timestamp)}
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
