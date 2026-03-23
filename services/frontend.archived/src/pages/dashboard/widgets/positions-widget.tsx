import { useState, useRef, useEffect } from "react";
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
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import { useUIStore } from "@/stores/uiStore";
import type { Position } from "@/lib/types";

interface PositionsWidgetProps {
  positions: Position[];
}

/** Infer exchange from symbol name heuristics */
function getExchange(symbol: string): "NSE" | "BSE" {
  // BSE stocks typically have numeric codes; all named symbols are NSE
  return /^\d+$/.test(symbol) ? "BSE" : "NSE";
}

/** Detect if a symbol is an F&O derivative */
function isFnO(symbol: string): boolean {
  return /\d{2}(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)\d{2,}(CE|PE|FUT)/i.test(symbol)
    || symbol.includes("FUT")
    || symbol.endsWith("CE")
    || symbol.endsWith("PE");
}

export function PositionsWidget({ positions }: PositionsWidgetProps) {
  const setLinkedSymbol = useUIStore((s) => s.setLinkedSymbol);

  // Flash-on-change tracking for P&L
  const prevPnlRef = useRef<Map<string, number>>(new Map());
  const [flashMap, setFlashMap] = useState<Map<string, "up" | "down">>(new Map());

  useEffect(() => {
    const prev = prevPnlRef.current;
    const newFlashes = new Map<string, "up" | "down">();
    for (const p of positions) {
      const pnl = p.pnl ?? 0;
      const oldPnl = prev.get(p.symbol);
      if (oldPnl !== undefined && oldPnl !== pnl) {
        newFlashes.set(p.symbol, pnl > oldPnl ? "up" : "down");
      }
      prev.set(p.symbol, pnl);
    }
    if (newFlashes.size > 0) {
      setFlashMap(newFlashes);
      const timer = setTimeout(() => setFlashMap(new Map()), 600);
      return () => clearTimeout(timer);
    }
  }, [positions]);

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
                const flash = flashMap.get(p.symbol);
                return (
                  <TableRow
                    key={p.symbol}
                    className="cursor-pointer hover:bg-muted/50 transition-colors"
                    onClick={() => setLinkedSymbol(p.symbol)}
                  >
                    <TableCell className="font-medium text-sm">
                      <div className="flex items-center gap-1.5">
                        {p.symbol}
                        <Badge variant="outline" className="h-4 px-1 text-[9px] font-normal">
                          {getExchange(p.symbol)}
                        </Badge>
                        {isFnO(p.symbol) && (
                          <Badge variant="secondary" className="h-4 px-1 text-[9px] font-normal">
                            F&O
                          </Badge>
                        )}
                      </div>
                    </TableCell>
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
                      {p.ltp != null ? p.ltp.toLocaleString("en-IN") : "\u2014"}
                    </TableCell>
                    <TableCell className={cn(
                      "text-right font-mono text-sm font-medium",
                      pnl >= 0 ? "text-profit" : "text-loss",
                      flash === "up" && "flash-up",
                      flash === "down" && "flash-down",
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
