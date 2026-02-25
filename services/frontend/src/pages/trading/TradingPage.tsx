import { useState, useCallback, type FormEvent } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { tradingApi } from "@/lib/api";
import type { Order, Position } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ArrowUpCircle, ArrowDownCircle, X, XCircle, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import { CandlestickChart, VolumeChart } from "@/components/charts";
import { useMarketData } from "@/hooks/useMarketData";
import PinChallenge from "@/components/forms/PinChallenge";

const ORDER_TYPES = ["MARKET", "LIMIT", "SL", "SL-M", "BRACKET", "COVER", "GTT"] as const;
const NEEDS_SL = ["SL", "SL-M", "BRACKET", "COVER"];
const NEEDS_TARGET = ["BRACKET"];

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
  const queryClient = useQueryClient();
  const [symbol, setSymbol] = useState("");
  const [side, setSide] = useState<"buy" | "sell">("buy");
  const [quantity, setQuantity] = useState("");
  const [price, setPrice] = useState("");
  const [orderType, setOrderType] = useState<string>("MARKET");
  const [stopLoss, setStopLoss] = useState("");
  const [target, setTarget] = useState("");
  const [triggerPrice, setTriggerPrice] = useState("");
  const [pinOpen, setPinOpen] = useState(false);
  const [pinAction, setPinAction] = useState<
    | { type: "place"; payload: Parameters<typeof tradingApi.placeOrder>[0] }
    | { type: "cancel"; orderId: string }
    | { type: "close"; symbol: string }
    | null
  >(null);

  const chartSymbol = symbol.trim().toUpperCase() || "NIFTY";
  useMarketData([chartSymbol]);

  const { data: ordersRes } = useQuery({
    queryKey: ["orders"],
    queryFn: () => tradingApi.listOrders(),
  });
  const { data: positionsRes } = useQuery({
    queryKey: ["positions"],
    queryFn: () => tradingApi.listPositions(),
  });

  const placeOrderMutation = useMutation({
    mutationFn: ({ data, pin }: { data: Parameters<typeof tradingApi.placeOrder>[0]; pin: string }) =>
      tradingApi.placeOrder(data, pin),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["orders"] });
      queryClient.invalidateQueries({ queryKey: ["positions"] });
    },
  });
  const cancelOrderMutation = useMutation({
    mutationFn: ({ id, pin }: { id: string; pin: string }) =>
      tradingApi.cancelOrder(id, pin),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["orders"] }),
  });
  const closePositionMutation = useMutation({
    mutationFn: ({ symbol, pin }: { symbol: string; pin: string }) =>
      tradingApi.closePosition(symbol, pin),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["positions"] });
      queryClient.invalidateQueries({ queryKey: ["orders"] });
    },
  });

  const orders: Order[] = ordersRes?.data ?? [];
  const positions: Position[] = positionsRes?.data ?? [];

  const requestPin = useCallback((action: NonNullable<typeof pinAction>) => {
    setPinAction(action);
    setPinOpen(true);
  }, []);

  const handlePinSubmit = useCallback((pin: string) => {
    setPinOpen(false);
    if (!pinAction) return;
    switch (pinAction.type) {
      case "place": placeOrderMutation.mutate({ data: pinAction.payload, pin }); break;
      case "cancel": cancelOrderMutation.mutate({ id: pinAction.orderId, pin }); break;
      case "close": closePositionMutation.mutate({ symbol: pinAction.symbol, pin }); break;
    }
    setPinAction(null);
  }, [pinAction, placeOrderMutation, cancelOrderMutation, closePositionMutation]);

  const handlePlaceOrder = (e: FormEvent) => {
    e.preventDefault();
    const qty = parseInt(quantity, 10);
    const prc = parseFloat(price);
    if (!symbol.trim() || !Number.isInteger(qty) || qty < 1 || Number.isNaN(prc) || prc < 0) return;
    requestPin({
      type: "place",
      payload: {
        symbol: symbol.trim(),
        side: side.toUpperCase() as "BUY" | "SELL",
        quantity: qty,
        price: prc,
        order_type: orderType as "MARKET" | "LIMIT" | "SL" | "SL-M",
        stop_loss: stopLoss ? parseFloat(stopLoss) : undefined,
        target: target ? parseFloat(target) : undefined,
      },
    });
    setQuantity("");
    setPrice("");
    setStopLoss("");
    setTarget("");
  };

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Trading</h1>

      {/* Top: Chart + Order Entry */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_340px]">
        {/* Chart Panel */}
        <div className="space-y-2">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm text-muted-foreground">
                {chartSymbol}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 pt-0">
              <CandlestickChart symbol={chartSymbol} height={380} />
              <VolumeChart symbol={chartSymbol} height={100} />
            </CardContent>
          </Card>
        </div>

        {/* Order Entry Panel */}
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">Order Entry</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handlePlaceOrder} className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="symbol">Symbol</Label>
                <Input
                  id="symbol"
                  value={symbol}
                  onChange={(e) => setSymbol(e.target.value.toUpperCase())}
                  placeholder="e.g. RELIANCE"
                  required
                />
              </div>

              {/* Buy/Sell toggle */}
              <div className="grid grid-cols-2 gap-2">
                <Button
                  type="button"
                  variant={side === "buy" ? "default" : "outline"}
                  className={cn(side === "buy" && "bg-profit hover:bg-profit/90")}
                  onClick={() => setSide("buy")}
                >
                  <ArrowUpCircle className="mr-1 h-4 w-4" />
                  BUY
                </Button>
                <Button
                  type="button"
                  variant={side === "sell" ? "default" : "outline"}
                  className={cn(side === "sell" && "bg-loss hover:bg-loss/90")}
                  onClick={() => setSide("sell")}
                >
                  <ArrowDownCircle className="mr-1 h-4 w-4" />
                  SELL
                </Button>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div className="space-y-1.5">
                  <Label htmlFor="qty">Quantity</Label>
                  <Input
                    id="qty"
                    type="number"
                    value={quantity}
                    onChange={(e) => setQuantity(e.target.value)}
                    placeholder="1"
                    min={1}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="price">Price</Label>
                  <Input
                    id="price"
                    type="number"
                    value={price}
                    onChange={(e) => setPrice(e.target.value)}
                    placeholder="0.00"
                    min={0}
                    step={0.05}
                    required
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <Label>Order Type</Label>
                <Select value={orderType} onValueChange={setOrderType}>
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {ORDER_TYPES.map((t) => (
                      <SelectItem key={t} value={t}>{t}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              {orderType === "GTT" && (
                <div className="space-y-1.5">
                  <Label htmlFor="trigger">Trigger Price</Label>
                  <Input
                    id="trigger"
                    type="number"
                    value={triggerPrice}
                    onChange={(e) => setTriggerPrice(e.target.value)}
                    placeholder="Trigger price"
                    min={0}
                    step={0.05}
                    required
                  />
                </div>
              )}

              <div className="grid grid-cols-2 gap-2">
                <div className="space-y-1.5">
                  <Label htmlFor="sl">
                    {NEEDS_SL.includes(orderType) ? "Stop Loss" : "SL (opt)"}
                  </Label>
                  <Input
                    id="sl"
                    type="number"
                    value={stopLoss}
                    onChange={(e) => setStopLoss(e.target.value)}
                    placeholder="0.00"
                    min={0}
                    step={0.05}
                    required={NEEDS_SL.includes(orderType)}
                  />
                </div>
                {(NEEDS_TARGET.includes(orderType) || target) && (
                  <div className="space-y-1.5">
                    <Label htmlFor="tgt">Target</Label>
                    <Input
                      id="tgt"
                      type="number"
                      value={target}
                      onChange={(e) => setTarget(e.target.value)}
                      placeholder="0.00"
                      min={0}
                      step={0.05}
                      required={NEEDS_TARGET.includes(orderType)}
                    />
                  </div>
                )}
              </div>

              <Button
                type="submit"
                className={cn("w-full", side === "buy" ? "bg-profit hover:bg-profit/90" : "bg-loss hover:bg-loss/90")}
                disabled={placeOrderMutation.isPending}
              >
                {placeOrderMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                Place {side === "buy" ? "Buy" : "Sell"} Order
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>

      {/* Bottom: Blotter Tabs */}
      <Tabs defaultValue="positions" className="w-full">
        <TabsList>
          <TabsTrigger value="positions">Positions ({positions.length})</TabsTrigger>
          <TabsTrigger value="orders">Open Orders ({orders.filter((o) => ["pending", "open", "submitted"].includes(o.status?.toLowerCase())).length})</TabsTrigger>
          <TabsTrigger value="history">Order History</TabsTrigger>
        </TabsList>

        <TabsContent value="positions">
          <Card>
            <CardContent className="pt-4">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Symbol</TableHead>
                    <TableHead>Side</TableHead>
                    <TableHead className="text-right">Qty</TableHead>
                    <TableHead className="text-right">Entry</TableHead>
                    <TableHead className="text-right">LTP</TableHead>
                    <TableHead className="text-right">P&L</TableHead>
                    <TableHead className="w-12" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {positions.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={7} className="py-8 text-center text-muted-foreground">No positions</TableCell>
                    </TableRow>
                  ) : positions.map((p) => {
                    const pnl = p.pnl ?? 0;
                    return (
                      <TableRow key={p.symbol}>
                        <TableCell className="font-medium">{p.symbol}</TableCell>
                        <TableCell>
                          <span className={p.side === "long" ? "text-profit font-medium" : "text-loss font-medium"}>
                            {p.side}
                          </span>
                        </TableCell>
                        <TableCell className="text-right font-mono">{p.quantity}</TableCell>
                        <TableCell className="text-right font-mono">{p.avg_entry ?? p.avg_price ?? "—"}</TableCell>
                        <TableCell className="text-right font-mono">{p.ltp ?? "—"}</TableCell>
                        <TableCell className={cn("text-right font-mono font-medium", pnl >= 0 ? "text-profit" : "text-loss")}>
                          {pnl >= 0 ? "+" : ""}{formatINR(pnl)}
                        </TableCell>
                        <TableCell>
                          <Button
                            variant="ghost"
                            size="icon"
                            className="h-7 w-7"
                            onClick={() => requestPin({ type: "close", symbol: p.symbol })}
                            disabled={closePositionMutation.isPending}
                          >
                            <XCircle className="h-4 w-4 text-loss" />
                          </Button>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="orders">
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
                    <TableHead className="w-12" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {orders.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={8} className="py-8 text-center text-muted-foreground">No orders</TableCell>
                    </TableRow>
                  ) : orders.map((o) => {
                    const canCancel = ["pending", "open", "submitted", "new"].includes(o.status?.toLowerCase());
                    return (
                      <TableRow key={o.id}>
                        <TableCell className="font-mono text-xs">{formatTime(o.created_at)}</TableCell>
                        <TableCell className="font-medium">{o.symbol}</TableCell>
                        <TableCell>
                          <span className={o.side?.toLowerCase() === "buy" ? "text-profit font-medium" : "text-loss font-medium"}>
                            {o.side}
                          </span>
                        </TableCell>
                        <TableCell className="text-xs">{o.order_type}</TableCell>
                        <TableCell className="text-right font-mono">{o.quantity}</TableCell>
                        <TableCell className="text-right font-mono">{o.price ?? "MKT"}</TableCell>
                        <TableCell>
                          <Badge variant={statusVariant(o.status)} className="text-[10px]">
                            {o.status}
                          </Badge>
                        </TableCell>
                        <TableCell>
                          {canCancel && (
                            <Button
                              variant="ghost"
                              size="icon"
                              className="h-7 w-7"
                              onClick={() => requestPin({ type: "cancel", orderId: o.id })}
                              disabled={cancelOrderMutation.isPending}
                            >
                              <X className="h-4 w-4" />
                            </Button>
                          )}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="history">
          <Card>
            <CardContent className="pt-4">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Time</TableHead>
                    <TableHead>Symbol</TableHead>
                    <TableHead>Side</TableHead>
                    <TableHead className="text-right">Qty</TableHead>
                    <TableHead className="text-right">Price</TableHead>
                    <TableHead>Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {orders.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={6} className="py-8 text-center text-muted-foreground">No order history</TableCell>
                    </TableRow>
                  ) : orders.map((o) => (
                    <TableRow key={o.id}>
                      <TableCell className="font-mono text-xs">{formatTime(o.created_at)}</TableCell>
                      <TableCell className="font-medium">{o.symbol}</TableCell>
                      <TableCell>
                        <span className={o.side?.toLowerCase() === "buy" ? "text-profit" : "text-loss"}>{o.side}</span>
                      </TableCell>
                      <TableCell className="text-right font-mono">{o.quantity}</TableCell>
                      <TableCell className="text-right font-mono">{o.price ?? "MKT"}</TableCell>
                      <TableCell>
                        <Badge variant={statusVariant(o.status)} className="text-[10px]">{o.status}</Badge>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      <PinChallenge
        open={pinOpen}
        onClose={() => { setPinOpen(false); setPinAction(null); }}
        onSubmit={handlePinSubmit}
        title="Enter Trading PIN"
        length={4}
      />
    </div>
  );
}
