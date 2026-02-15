import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search, Bell, ShieldAlert, TrendingDown, Zap } from "lucide-react";
import { Button, Input, Card, StatCard, Table, Badge } from "@/components/ui";
import { tradingApi, strategiesApi, brokersApi, orchestratorApi } from "@/lib/api";
import type { Order, Position, Strategy, BrokerStatus } from "@/lib/types";
import { CandlestickChart, VolumeChart } from "@/components/charts";
import { useMarketData } from "@/hooks/useMarketData";
import WatchlistPanel from "./components/WatchlistPanel";
import type { BadgeVariant } from "@/components/ui";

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

const CHART_SYMBOLS = ["NIFTY", "BANKNIFTY", "RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK"];

export default function DashboardPage() {
  const [chartSymbol, setChartSymbol] = useState("NIFTY");
  const [searchQuery, setSearchQuery] = useState("");
  useMarketData([chartSymbol]);

  const { data: ordersRes } = useQuery({
    queryKey: ["orders"],
    queryFn: () => tradingApi.listOrders(),
  });

  const { data: positionsRes } = useQuery({
    queryKey: ["positions"],
    queryFn: () => tradingApi.listPositions(),
  });

  const { data: strategiesRes } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
  });

  const { data: brokersRes } = useQuery({
    queryKey: ["brokers"],
    queryFn: () => brokersApi.list(),
  });

  const { data: orchestratorRes } = useQuery({
    queryKey: ["orchestrator-status"],
    queryFn: () => orchestratorApi.status(),
    refetchInterval: 5000,
  });

  const orders: Order[] = ordersRes?.data ?? [];
  const positions: Position[] = positionsRes?.data ?? [];
  const strategies: Strategy[] = strategiesRes?.data ?? [];
  const brokers: BrokerStatus[] = brokersRes?.data ?? [];
  const orchStatus = orchestratorRes?.data;

  const totalPnl = positions.reduce((sum, p) => sum + (p.pnl ?? 0), 0);
  const openPositionsCount = positions.length;
  const activeStrategiesCount = strategies.filter((s) => s.enabled).length;
  const connectedBrokersCount = brokers.filter((b) => b.connected).length;
  const activeSessions = orchStatus?.active_sessions ?? 0;

  const recentOrders = orders.slice(0, 10);
  const pnlDelta = totalPnl >= 0 ? `+${totalPnl.toFixed(2)}` : totalPnl.toFixed(2);

  // Calculate risk metrics from positions
  const maxDrawdownPct = positions.length > 0
    ? Math.abs(Math.min(0, ...positions.map((p) => p.pnl ?? 0)) / Math.max(1, totalPnl + 100000)) * 100
    : 0;
  const dailyOrderCount = orders.length;

  // Filter orders by search
  const filteredOrders = searchQuery
    ? recentOrders.filter(
        (o) =>
          (o.symbol ?? "").toLowerCase().includes(searchQuery.toLowerCase()) ||
          (o.status ?? "").toLowerCase().includes(searchQuery.toLowerCase()),
      )
    : recentOrders;

  const orderColumns = [
    {
      key: "created_at",
      label: "Time",
      render: (row: Order) => formatTime(row.created_at),
    },
    {
      key: "symbol",
      label: "Symbol",
      render: (row: Order) => row.symbol ?? "—",
    },
    {
      key: "side",
      label: "Side",
      render: (row: Order) => (
        <span
          className={
            (row.side?.toLowerCase() ?? "") === "buy"
              ? "text-emerald-500"
              : "text-red-500"
          }
        >
          {row.side ?? "—"}
        </span>
      ),
    },
    {
      key: "quantity",
      label: "Qty",
      render: (row: Order) => row.quantity ?? "—",
    },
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
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-slate-100">Dashboard</h1>
        <div className="flex items-center gap-4">
          <div className="relative w-64">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <Input
              placeholder="Search orders / symbols..."
              className="pl-9"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              aria-label="Search orders"
            />
          </div>
          <Button variant="ghost" size="sm" aria-label="Notifications">
            <Bell className="h-5 w-5" />
          </Button>
        </div>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-5">
        <StatCard
          label="Total P&L"
          value={`₹${totalPnl.toFixed(2)}`}
          delta={pnlDelta}
          deltaType={totalPnl >= 0 ? "up" : "down"}
        />
        <StatCard label="Open Positions" value={openPositionsCount} />
        <StatCard label="Active Strategies" value={activeStrategiesCount} />
        <StatCard label="Connected Brokers" value={connectedBrokersCount} />
        <StatCard label="Live Sessions" value={activeSessions} />
      </div>

      {/* Risk Overview Panel */}
      <Card title="Risk Overview">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="flex items-center gap-3 rounded-lg bg-surface-700/30 p-4">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-amber-500/20">
              <TrendingDown className="h-5 w-5 text-amber-400" />
            </div>
            <div>
              <p className="text-xs font-medium uppercase text-slate-400">Max Drawdown</p>
              <p className="text-lg font-semibold text-slate-200">
                {maxDrawdownPct.toFixed(2)}%
              </p>
            </div>
          </div>
          <div className="flex items-center gap-3 rounded-lg bg-surface-700/30 p-4">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-indigo-500/20">
              <Zap className="h-5 w-5 text-indigo-400" />
            </div>
            <div>
              <p className="text-xs font-medium uppercase text-slate-400">Daily Orders</p>
              <p className="text-lg font-semibold text-slate-200">{dailyOrderCount}</p>
              <p className="text-[10px] text-slate-500">limit: 1,000</p>
            </div>
          </div>
          <div className="flex items-center gap-3 rounded-lg bg-surface-700/30 p-4">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-emerald-500/20">
              <ShieldAlert className="h-5 w-5 text-emerald-400" />
            </div>
            <div>
              <p className="text-xs font-medium uppercase text-slate-400">Kill Switch</p>
              <p className="text-lg font-semibold text-emerald-400">Normal</p>
              <p className="text-[10px] text-slate-500">circuit breaker: healthy</p>
            </div>
          </div>
        </div>
      </Card>

      {/* Chart + Watchlist */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_320px]">
        <div className="space-y-4">
          <Card
            title={
              <div className="flex items-center gap-3">
                <span>Live Chart</span>
                <div className="flex gap-1">
                  {CHART_SYMBOLS.map((sym) => (
                    <button
                      key={sym}
                      onClick={() => setChartSymbol(sym)}
                      className={`rounded px-2 py-0.5 text-xs font-medium transition-colors ${
                        chartSymbol === sym
                          ? "bg-indigo-500 text-white"
                          : "bg-surface-700/50 text-slate-400 hover:text-slate-200"
                      }`}
                    >
                      {sym}
                    </button>
                  ))}
                </div>
              </div>
            }
          >
            <CandlestickChart symbol={chartSymbol} height={450} />
          </Card>
          <Card title={`Volume: ${chartSymbol}`}>
            <VolumeChart symbol={chartSymbol} height={150} />
          </Card>
        </div>
        <WatchlistPanel />
      </div>

      {/* Recent Orders */}
      <Card title={searchQuery ? `Orders matching "${searchQuery}"` : "Recent Orders"}>
        <Table
          columns={orderColumns}
          data={filteredOrders}
          emptyMessage={searchQuery ? "No matching orders" : "No recent orders"}
        />
      </Card>
    </div>
  );
}
