import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import type { Position } from "@/lib/types";

interface PositionsWidgetProps {
  positions: Position[];
}

export function PositionsWidget({ positions }: PositionsWidgetProps) {
  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Active Positions
        </CardTitle>
        <span className="text-xs font-mono text-muted-foreground">{positions.length}</span>
      </CardHeader>
      <CardContent className="flex-1 overflow-auto pt-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="text-xs">Symbol</TableHead>
              <TableHead className="text-xs">Side</TableHead>
              <TableHead className="text-xs text-right">Qty</TableHead>
              <TableHead className="text-xs text-right">LTP</TableHead>
              <TableHead className="text-xs text-right">P&L</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {positions.length === 0 ? (
              <TableRow>
                <TableCell colSpan={5} className="py-6 text-center text-sm text-muted-foreground">
                  No active positions
                </TableCell>
              </TableRow>
            ) : (
              positions.map((p) => {
                const pnl = p.pnl ?? 0;
                return (
                  <TableRow key={p.symbol}>
                    <TableCell className="font-medium text-sm">{p.symbol}</TableCell>
                    <TableCell>
                      <span className={cn(
                        "text-sm font-medium",
                        p.side === "long" ? "text-profit" : "text-loss",
                      )}>
                        {p.side}
                      </span>
                    </TableCell>
                    <TableCell className="text-right font-mono text-sm">{p.quantity}</TableCell>
                    <TableCell className="text-right font-mono text-sm">
                      {p.ltp != null ? p.ltp.toLocaleString("en-IN") : "—"}
                    </TableCell>
                    <TableCell className={cn(
                      "text-right font-mono text-sm font-medium",
                      pnl >= 0 ? "text-profit" : "text-loss",
                    )}>
                      {pnl >= 0 ? "+" : ""}{formatINR(pnl)}
                    </TableCell>
                  </TableRow>
                );
              })
            )}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}
