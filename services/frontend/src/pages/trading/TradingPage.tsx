import { useQuery } from "@tanstack/react-query";
import { tradingApi } from "@/lib/api";
import type { Order, Position } from "@/lib/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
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

function statusVariant(status: string) {
  const s = status?.toLowerCase() ?? "";
  if (s === "filled" || s === "executed") return "default" as const;
  if (s === "pending" || s === "open" || s === "submitted") return "outline" as const;
  if (s === "cancelled" || s === "canceled" || s === "rejected") return "secondary" as const;
  return "destructive" as const;
}

function formatTime(iso?: string) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleTimeString("en-IN", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return "—";
  }
}

export default function TradingPage() {
  const { data: ordersRes } = useQuery({
    queryKey: ["orders"],
    queryFn: () => tradingApi.listOrders(),
    refetchInterval: 5000,
  });
  const { data: positionsRes } = useQuery({
    queryKey: ["positions"],
    queryFn: () => tradingApi.listPositions(),
    refetchInterval: 5000,
  });

  const orders: Order[] = ordersRes?.data ?? [];
  const positions: Position[] = positionsRes?.data ?? [];

  const openOrders = orders.filter((o) =>
    ["pending", "open", "submitted"].includes(o.status?.toLowerCase()),
  );
  const netPnl = positions.reduce((s, p) => s + (p.pnl ?? 0), 0);

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Positions & Orders</h1>
          <p className="text-sm text-muted-foreground">
            {positions.length} open · {orders.length} orders today
          </p>
        </div>
        <div className="flex items-center gap-4">
          <div className="text-right">
            <div className="text-xs text-muted-foreground">Net P&L</div>
            <div className={cn(
              "font-mono-price text-lg font-semibold",
              netPnl >= 0 ? "text-profit" : "text-loss",
            )}>
              {netPnl >= 0 ? "+" : ""}{formatINR(netPnl)}
            </div>
          </div>
        </div>
      </div>

      {/* Positions Table */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-medium">Active Positions</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Symbol</TableHead>
                <TableHead>Side</TableHead>
                <TableHead className="text-right">Qty</TableHead>
                <TableHead className="text-right">Avg Entry</TableHead>
                <TableHead className="text-right">Current</TableHead>
                <TableHead className="text-right">Unrl P&L</TableHead>
                <TableHead className="text-right">% Change</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {positions.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={7} className="py-8 text-center text-muted-foreground">
                    No open positions
                  </TableCell>
                </TableRow>
              ) : positions.map((p) => {
                const pnl = p.pnl ?? 0;
                const entry = p.avg_entry ?? p.avg_price ?? 0;
                const current = p.ltp ?? p.current_price ?? 0;
                const pctChange = entry > 0 ? ((current - entry) / entry) * 100 : 0;

                return (
                  <TableRow key={p.symbol}>
                    <TableCell className="font-medium">{p.symbol}</TableCell>
                    <TableCell>
                      <Badge variant="outline" className={cn(
                        "text-[10px]",
                        p.side === "long" ? "text-profit border-profit/30" : "text-loss border-loss/30",
                      )}>
                        {(p.side ?? "—").toUpperCase()}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right font-mono-price">{p.quantity}</TableCell>
                    <TableCell className="text-right font-mono-price">{formatINR(entry)}</TableCell>
                    <TableCell className="text-right font-mono-price">{formatINR(current)}</TableCell>
                    <TableCell className={cn("text-right font-mono-price font-medium", pnl >= 0 ? "text-profit" : "text-loss")}>
                      {pnl >= 0 ? "+" : ""}{formatINR(pnl)}
                    </TableCell>
                    <TableCell className={cn("text-right font-mono-price text-xs", pctChange >= 0 ? "text-profit" : "text-loss")}>
                      {pctChange >= 0 ? "+" : ""}{pctChange.toFixed(2)}%
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* Order Blotter */}
      <Tabs defaultValue="all" className="w-full">
        <TabsList>
          <TabsTrigger value="all">All Orders ({orders.length})</TabsTrigger>
          <TabsTrigger value="open">Open ({openOrders.length})</TabsTrigger>
          <TabsTrigger value="filled">Filled ({orders.filter((o) => o.status?.toLowerCase() === "filled").length})</TabsTrigger>
        </TabsList>

        {["all", "open", "filled"].map((tab) => {
          const filtered = tab === "all"
            ? orders
            : tab === "open"
              ? openOrders
              : orders.filter((o) => o.status?.toLowerCase() === "filled");

          return (
            <TabsContent key={tab} value={tab}>
              <Card>
                <CardContent className="pt-4">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Time</TableHead>
                        <TableHead>Symbol</TableHead>
                        <TableHead>Side</TableHead>
                        <TableHead>Type</TableHead>
                        <TableHead className="text-right">Qty</TableHead>
                        <TableHead className="text-right">Price</TableHead>
                        <TableHead>Status</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {filtered.length === 0 ? (
                        <TableRow>
                          <TableCell colSpan={7} className="py-8 text-center text-muted-foreground">
                            No orders
                          </TableCell>
                        </TableRow>
                      ) : filtered.map((o) => (
                        <TableRow key={o.id}>
                          <TableCell className="font-mono-price text-xs">{formatTime(o.created_at)}</TableCell>
                          <TableCell className="font-medium">{o.symbol}</TableCell>
                          <TableCell>
                            <span className={o.side?.toLowerCase() === "buy" ? "text-profit font-medium" : "text-loss font-medium"}>
                              {o.side}
                            </span>
                          </TableCell>
                          <TableCell className="text-xs">{o.order_type}</TableCell>
                          <TableCell className="text-right font-mono-price">{o.quantity}</TableCell>
                          <TableCell className="text-right font-mono-price">{o.price ?? "MKT"}</TableCell>
                          <TableCell>
                            <Badge variant={statusVariant(o.status)} className="text-[10px]">
                              {o.status}
                            </Badge>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>
            </TabsContent>
          );
        })}
      </Tabs>

      {/* Glass Cockpit notice */}
      <p className="text-center text-xs text-muted-foreground">
        Use AI Chat to place orders, cancel orders, or close positions
      </p>
    </div>
  );
}
