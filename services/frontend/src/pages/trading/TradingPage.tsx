import { useState, useMemo } from "react";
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
import { Skeleton } from "@/components/ui/skeleton";
import { ChevronDown, ArrowUpDown, ArrowUp, ArrowDown } from "lucide-react";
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
  if (!iso) return "\u2014";
  try {
    return new Date(iso).toLocaleTimeString("en-IN", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return "\u2014";
  }
}

// ---------------------------------------------------------------------------
// Sort helpers
// ---------------------------------------------------------------------------

type SortDir = "asc" | "desc";

interface SortState<K extends string> {
  key: K;
  dir: SortDir;
}

function toggleSort<K extends string>(
  current: SortState<K> | null,
  key: K,
): SortState<K> {
  if (current?.key === key) {
    return { key, dir: current.dir === "asc" ? "desc" : "asc" };
  }
  return { key, dir: "desc" };
}

function SortIcon<K extends string>({ sortState, column }: { sortState: SortState<K> | null; column: K }) {
  if (sortState?.key !== column) {
    return <ArrowUpDown className="ml-1 inline h-3 w-3 text-muted-foreground/50" />;
  }
  return sortState.dir === "asc"
    ? <ArrowUp className="ml-1 inline h-3 w-3 text-primary" />
    : <ArrowDown className="ml-1 inline h-3 w-3 text-primary" />;
}

// ---------------------------------------------------------------------------
// Decision Context (SEBI audit trail)
// ---------------------------------------------------------------------------

function DecisionContextRow({ orderId }: { orderId: string }) {
  const { data: decision, isLoading, isError } = useQuery({
    queryKey: ["order-decision", orderId],
    queryFn: () => tradingApi.getOrderDecision(orderId),
    staleTime: 60_000,
    retry: 1,
  });

  if (isLoading) {
    return (
      <TableRow>
        <TableCell colSpan={7} className="bg-muted/30 py-3">
          <div className="flex gap-4 px-4">
            <Skeleton className="h-4 w-24" />
            <Skeleton className="h-4 w-32" />
            <Skeleton className="h-4 w-20" />
          </div>
        </TableCell>
      </TableRow>
    );
  }

  if (isError || !decision?.data) {
    return (
      <TableRow>
        <TableCell colSpan={7} className="bg-muted/30 py-3">
          <p className="px-4 text-xs text-muted-foreground">
            Decision context unavailable for this order
          </p>
        </TableCell>
      </TableRow>
    );
  }

  const d = decision.data;
  return (
    <TableRow>
      <TableCell colSpan={7} className="bg-muted/30 py-3">
        <div className="grid grid-cols-2 gap-x-8 gap-y-2 px-4 text-xs md:grid-cols-4">
          <div>
            <span className="text-muted-foreground">Signal</span>
            <p className="font-medium">{d.signal_type}</p>
          </div>
          <div>
            <span className="text-muted-foreground">Signal Confidence</span>
            <p className="font-mono tabular-nums font-medium">
              {(d.signal_confidence * 100).toFixed(1)}%
            </p>
          </div>
          <div>
            <span className="text-muted-foreground">Regime</span>
            <Badge variant="outline" className="mt-0.5 text-[10px]">
              {d.regime}
            </Badge>
          </div>
          <div>
            <span className="text-muted-foreground">Sizing</span>
            <p className="font-medium">{d.sizing_method}</p>
          </div>
          <div>
            <span className="text-muted-foreground">ML Penalty</span>
            <p className={cn("font-mono tabular-nums", d.ml_penalty < 0.8 ? "text-amber-400" : "text-foreground")}>
              {d.ml_penalty.toFixed(2)}
            </p>
          </div>
          <div>
            <span className="text-muted-foreground">Regime Penalty</span>
            <p className={cn("font-mono tabular-nums", d.regime_penalty < 0.8 ? "text-amber-400" : "text-foreground")}>
              {d.regime_penalty.toFixed(2)}
            </p>
          </div>
          <div>
            <span className="text-muted-foreground">Correlation Penalty</span>
            <p className={cn("font-mono tabular-nums", d.correlation_penalty < 0.8 ? "text-amber-400" : "text-foreground")}>
              {d.correlation_penalty.toFixed(2)}
            </p>
          </div>
          <div>
            <span className="text-muted-foreground">Combined Penalty</span>
            <p className={cn(
              "font-mono tabular-nums font-medium",
              d.combined_penalty < 0.5 ? "text-loss" : d.combined_penalty < 0.8 ? "text-amber-400" : "text-profit",
            )}>
              {d.combined_penalty.toFixed(2)}
            </p>
          </div>
        </div>
      </TableCell>
    </TableRow>
  );
}

// ---------------------------------------------------------------------------
// Position sort keys
// ---------------------------------------------------------------------------
type PositionSortKey = "symbol" | "quantity" | "pnl" | "pctChange";

function getPositionSortValue(p: Position, key: PositionSortKey): number | string {
  const entry = p.avg_entry ?? p.avg_price ?? 0;
  const current = p.ltp ?? p.current_price ?? 0;
  switch (key) {
    case "symbol": return p.symbol ?? "";
    case "quantity": return p.quantity ?? 0;
    case "pnl": return p.pnl ?? 0;
    case "pctChange": return entry > 0 ? ((current - entry) / entry) * 100 : 0;
  }
}

// ---------------------------------------------------------------------------
// Order sort keys
// ---------------------------------------------------------------------------
type OrderSortKey = "time" | "symbol" | "status";

function getOrderSortValue(o: Order, key: OrderSortKey): number | string {
  switch (key) {
    case "time": return o.created_at ?? "";
    case "symbol": return o.symbol ?? "";
    case "status": return o.status ?? "";
  }
}

// ---------------------------------------------------------------------------
// Generic sort comparator
// ---------------------------------------------------------------------------
function sortComparator<T>(
  getValue: (item: T) => number | string,
  dir: SortDir,
): (a: T, b: T) => number {
  return (a, b) => {
    const va = getValue(a);
    const vb = getValue(b);
    let cmp: number;
    if (typeof va === "number" && typeof vb === "number") {
      cmp = va - vb;
    } else {
      cmp = String(va).localeCompare(String(vb));
    }
    return dir === "asc" ? cmp : -cmp;
  };
}

// ---------------------------------------------------------------------------
// Main
// ---------------------------------------------------------------------------

export default function TradingPage() {
  const [expandedOrderId, setExpandedOrderId] = useState<string | null>(null);
  const [posSort, setPosSort] = useState<SortState<PositionSortKey> | null>(null);
  const [orderSort, setOrderSort] = useState<SortState<OrderSortKey> | null>(null);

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

  // Sorted positions
  const sortedPositions = useMemo(() => {
    if (!posSort) return positions;
    return [...positions].sort(
      sortComparator((p) => getPositionSortValue(p, posSort.key), posSort.dir),
    );
  }, [positions, posSort]);

  // Sorted order getter for each tab
  const sortOrders = useMemo(() => {
    if (!orderSort) return (list: Order[]) => list;
    return (list: Order[]) =>
      [...list].sort(sortComparator((o) => getOrderSortValue(o, orderSort.key), orderSort.dir));
  }, [orderSort]);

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

      {/* Positions Table — sortable */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-medium">Active Positions</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead
                  className="cursor-pointer select-none"
                  onClick={() => setPosSort(toggleSort(posSort, "symbol"))}
                >
                  Symbol <SortIcon sortState={posSort} column="symbol" />
                </TableHead>
                <TableHead>Side</TableHead>
                <TableHead
                  className="cursor-pointer select-none text-right"
                  onClick={() => setPosSort(toggleSort(posSort, "quantity"))}
                >
                  Qty <SortIcon sortState={posSort} column="quantity" />
                </TableHead>
                <TableHead className="text-right">Avg Entry</TableHead>
                <TableHead className="text-right">Current</TableHead>
                <TableHead
                  className="cursor-pointer select-none text-right"
                  onClick={() => setPosSort(toggleSort(posSort, "pnl"))}
                >
                  Unrl P&L <SortIcon sortState={posSort} column="pnl" />
                </TableHead>
                <TableHead
                  className="cursor-pointer select-none text-right"
                  onClick={() => setPosSort(toggleSort(posSort, "pctChange"))}
                >
                  % Change <SortIcon sortState={posSort} column="pctChange" />
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {sortedPositions.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={7} className="py-8 text-center text-muted-foreground">
                    No open positions
                  </TableCell>
                </TableRow>
              ) : sortedPositions.map((p) => {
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
                        {(p.side ?? "\u2014").toUpperCase()}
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

      {/* Order Blotter — sortable */}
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

          const sorted = sortOrders(filtered);

          return (
            <TabsContent key={tab} value={tab}>
              <Card>
                <CardContent className="pt-4">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead
                          className="cursor-pointer select-none"
                          onClick={() => setOrderSort(toggleSort(orderSort, "time"))}
                        >
                          Time <SortIcon sortState={orderSort} column="time" />
                        </TableHead>
                        <TableHead
                          className="cursor-pointer select-none"
                          onClick={() => setOrderSort(toggleSort(orderSort, "symbol"))}
                        >
                          Symbol <SortIcon sortState={orderSort} column="symbol" />
                        </TableHead>
                        <TableHead>Side</TableHead>
                        <TableHead>Type</TableHead>
                        <TableHead className="text-right">Qty</TableHead>
                        <TableHead className="text-right">Price</TableHead>
                        <TableHead
                          className="cursor-pointer select-none"
                          onClick={() => setOrderSort(toggleSort(orderSort, "status"))}
                        >
                          Status <SortIcon sortState={orderSort} column="status" />
                        </TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {sorted.length === 0 ? (
                        <TableRow>
                          <TableCell colSpan={7} className="py-8 text-center text-muted-foreground">
                            No orders
                          </TableCell>
                        </TableRow>
                      ) : sorted.flatMap((o) => {
                        const isExpanded = expandedOrderId === o.id;
                        return [
                          <TableRow
                            key={o.id}
                            className="cursor-pointer hover:bg-muted/40"
                            onClick={() => setExpandedOrderId(isExpanded ? null : o.id)}
                          >
                            <TableCell className="font-mono-price text-xs">
                              <span className="flex items-center gap-1">
                                <ChevronDown className={cn(
                                  "h-3 w-3 text-muted-foreground transition-transform",
                                  isExpanded && "rotate-180",
                                )} />
                                {formatTime(o.created_at)}
                              </span>
                            </TableCell>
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
                          </TableRow>,
                          isExpanded && (
                            <DecisionContextRow key={`${o.id}-decision`} orderId={o.id} />
                          ),
                        ];
                      })}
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
