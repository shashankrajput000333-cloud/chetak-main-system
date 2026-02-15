import { useState, useCallback, FormEvent } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { tradingApi } from "@/lib/api";
import type { Order, Position } from "@/lib/types";
import { Button, Card, Input, Select, Badge, Table } from "@/components/ui";
import { ArrowUpCircle, ArrowDownCircle, X, XCircle } from "lucide-react";
import type { BadgeVariant } from "@/components/ui";
import PinChallenge from "@/components/forms/PinChallenge";

const ORDER_TYPES = [
  { value: "MARKET", label: "Market" },
  { value: "LIMIT", label: "Limit" },
  { value: "SL", label: "SL" },
  { value: "SL-M", label: "SL-M" },
  { value: "BRACKET", label: "Bracket (BO)" },
  { value: "COVER", label: "Cover (CO)" },
  { value: "GTT", label: "GTT (Trigger)" },
];

// Order types that require SL/Target
const NEEDS_SL = ["SL", "SL-M", "BRACKET", "COVER"];
const NEEDS_TARGET = ["BRACKET"];

function mapOrderStatusToBadge(status: string): BadgeVariant {
  const s = status?.toLowerCase() ?? "";
  if (s === "filled" || s === "executed") return "active";
  if (s === "pending" || s === "open" || s === "submitted") return "pending";
  if (s === "cancelled" || s === "canceled" || s === "rejected") return "stopped";
  if (s === "error" || s === "failed") return "error";
  return "info";
}

function formatTime(iso?: string): string {
  if (!iso) return "—";
  try {
    const d = new Date(iso);
    return d.toLocaleTimeString("en-IN", {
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
  const [orderType, setOrderType] = useState("MARKET");
  const [stopLoss, setStopLoss] = useState("");
  const [target, setTarget] = useState("");
  const [triggerPrice, setTriggerPrice] = useState("");

  // PIN challenge state
  const [pinOpen, setPinOpen] = useState(false);
  const [pinAction, setPinAction] = useState<
    | { type: "place"; payload: Parameters<typeof tradingApi.placeOrder>[0] }
    | { type: "cancel"; orderId: string }
    | { type: "close"; symbol: string }
    | null
  >(null);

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
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["orders"] });
    },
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

  const requestPin = useCallback(
    (action: NonNullable<typeof pinAction>) => {
      setPinAction(action);
      setPinOpen(true);
    },
    [],
  );

  const handlePinSubmit = useCallback(
    (pin: string) => {
      setPinOpen(false);
      if (!pinAction) return;
      switch (pinAction.type) {
        case "place":
          placeOrderMutation.mutate({ data: pinAction.payload, pin });
          break;
        case "cancel":
          cancelOrderMutation.mutate({ id: pinAction.orderId, pin });
          break;
        case "close":
          closePositionMutation.mutate({ symbol: pinAction.symbol, pin });
          break;
      }
      setPinAction(null);
    },
    [pinAction, placeOrderMutation, cancelOrderMutation, closePositionMutation],
  );

  const handlePlaceOrder = (e: FormEvent) => {
    e.preventDefault();
    const qty = parseInt(quantity, 10);
    const prc = parseFloat(price);
    if (!symbol.trim() || !Number.isInteger(qty) || qty < 1 || Number.isNaN(prc) || prc < 0) {
      return;
    }
    const payload = {
      symbol: symbol.trim(),
      side: side.toUpperCase() as "BUY" | "SELL",
      quantity: qty,
      price: prc,
      order_type: orderType as "MARKET" | "LIMIT" | "SL" | "SL-M",
      stop_loss: stopLoss ? parseFloat(stopLoss) : undefined,
      target: target ? parseFloat(target) : undefined,
    };
    requestPin({ type: "place", payload });
    setQuantity("");
    setPrice("");
    setStopLoss("");
    setTarget("");
  };

  const orderColumns = [
    {
      key: "created_at",
      label: "Time",
      render: (row: Order) => formatTime(row.created_at),
    },
    { key: "symbol", label: "Symbol", render: (row: Order) => row.symbol ?? "—" },
    {
      key: "side",
      label: "Side",
      render: (row: Order) => (
        <span
          className={
            (row.side?.toLowerCase() ?? "") === "buy"
              ? "text-emerald-500 font-medium"
              : "text-red-500 font-medium"
          }
        >
          {row.side ?? "—"}
        </span>
      ),
    },
    { key: "order_type", label: "Type", render: (row: Order) => row.order_type ?? "—" },
    { key: "quantity", label: "Qty", render: (row: Order) => row.quantity ?? "—" },
    {
      key: "price",
      label: "Price",
      render: (row: Order) => (
        <span className="font-mono-price">{row.price ?? "—"}</span>
      ),
    },
    {
      key: "status",
      label: "Status",
      render: (row: Order) => (
        <Badge variant={mapOrderStatusToBadge(row.status ?? "")}>
          {row.status ?? "—"}
        </Badge>
      ),
    },
    {
      key: "action",
      label: "Action",
      render: (row: Order) => {
        const canCancel = ["pending", "open", "submitted", "new"].includes(
          (row.status ?? "").toLowerCase(),
        );
        return canCancel ? (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => requestPin({ type: "cancel", orderId: row.id })}
            disabled={cancelOrderMutation.isPending}
            aria-label="Cancel order"
          >
            <X className="h-4 w-4" />
          </Button>
        ) : (
          <span className="text-xs text-slate-500">—</span>
        );
      },
    },
  ];

  const positionColumns = [
    { key: "symbol", label: "Symbol", render: (r: Position) => r.symbol },
    {
      key: "side",
      label: "Side",
      render: (r: Position) => (
        <span
          className={
            r.side === "long" ? "text-emerald-500" : "text-red-500"
          }
        >
          {r.side}
        </span>
      ),
    },
    { key: "quantity", label: "Qty", render: (r: Position) => r.quantity },
    {
      key: "avg_entry",
      label: "Avg Entry",
      render: (r: Position) => (
        <span className="font-mono-price">{r.avg_entry}</span>
      ),
    },
    {
      key: "ltp",
      label: "LTP",
      render: (r: Position) => (
        <span className="font-mono-price">{r.ltp ?? "—"}</span>
      ),
    },
    {
      key: "pnl",
      label: "P&L",
      render: (r: Position) => {
        const pnl = r.pnl ?? 0;
        const cls = pnl >= 0 ? "text-emerald-500" : "text-red-500";
        return (
          <span className={`font-mono-price ${cls}`}>
            {pnl >= 0 ? `+${pnl.toFixed(2)}` : pnl.toFixed(2)}
          </span>
        );
      },
    },
    {
      key: "action",
      label: "Action",
      render: (r: Position) => (
        <Button
          variant="ghost"
          size="sm"
          onClick={() => requestPin({ type: "close", symbol: r.symbol })}
          disabled={closePositionMutation.isPending}
          aria-label={`Close ${r.symbol} position`}
          title="Close position"
        >
          <XCircle className="h-4 w-4 text-red-400 hover:text-red-300" />
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-slate-100">Trading</h1>

      <div className="flex flex-col gap-6 lg:flex-row">
        {/* Left: Order form */}
        <aside className="w-full lg:w-1/3">
          <Card title="Place Order">
            <form onSubmit={handlePlaceOrder} className="space-y-4">
              <Input
                label="Symbol"
                value={symbol}
                onChange={(e) => setSymbol(e.target.value)}
                placeholder="e.g. RELIANCE"
                required
              />
              <div>
                <label className="mb-1.5 block text-sm font-medium text-slate-200">
                  Side
                </label>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    variant={side === "buy" ? "primary" : "secondary"}
                    className={
                      side === "buy"
                        ? "flex-1 bg-emerald-500 hover:bg-emerald-400"
                        : "flex-1"
                    }
                    onClick={() => setSide("buy")}
                  >
                    <ArrowUpCircle className="h-4 w-4" aria-hidden />
                    BUY
                  </Button>
                  <Button
                    type="button"
                    variant={side === "sell" ? "primary" : "secondary"}
                    className={
                      side === "sell"
                        ? "flex-1 bg-red-500 hover:bg-red-400"
                        : "flex-1"
                    }
                    onClick={() => setSide("sell")}
                  >
                    <ArrowDownCircle className="h-4 w-4" aria-hidden />
                    SELL
                  </Button>
                </div>
              </div>
              <Input
                label="Quantity"
                type="number"
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                placeholder="1"
                min={1}
                required
              />
              <Input
                label="Price"
                type="number"
                value={price}
                onChange={(e) => setPrice(e.target.value)}
                placeholder="0.00"
                min={0}
                step={0.01}
                required
              />
              <Select
                label="Order Type"
                options={ORDER_TYPES}
                value={orderType}
                onChange={(e) => setOrderType(e.target.value)}
              />
              {orderType === "GTT" && (
                <Input
                  label="Trigger Price"
                  type="number"
                  value={triggerPrice}
                  onChange={(e) => setTriggerPrice(e.target.value)}
                  placeholder="Trigger price"
                  min={0}
                  step={0.01}
                  required
                />
              )}
              <Input
                label={
                  NEEDS_SL.includes(orderType)
                    ? "Stop Loss"
                    : "Stop Loss (optional)"
                }
                type="number"
                value={stopLoss}
                onChange={(e) => setStopLoss(e.target.value)}
                placeholder="0.00"
                min={0}
                step={0.01}
                required={NEEDS_SL.includes(orderType)}
              />
              {(NEEDS_TARGET.includes(orderType) || target) && (
                <Input
                  label={
                    NEEDS_TARGET.includes(orderType)
                      ? "Target Price"
                      : "Target (optional)"
                  }
                  type="number"
                  value={target}
                  onChange={(e) => setTarget(e.target.value)}
                  placeholder="0.00"
                  min={0}
                  step={0.01}
                  required={NEEDS_TARGET.includes(orderType)}
                />
              )}
              <Button
                type="submit"
                className="w-full"
                loading={placeOrderMutation.isPending}
              >
                Place Order
              </Button>
            </form>
          </Card>
        </aside>

        {/* Right: Orders + Positions */}
        <div className="flex flex-1 flex-col gap-6 lg:w-2/3">
          <Card title="Open Orders">
            <Table
              columns={orderColumns}
              data={orders}
              emptyMessage="No open orders"
            />
          </Card>
          <Card title="Positions">
            <Table
              columns={positionColumns}
              data={positions}
              emptyMessage="No positions"
            />
          </Card>
        </div>
      </div>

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
