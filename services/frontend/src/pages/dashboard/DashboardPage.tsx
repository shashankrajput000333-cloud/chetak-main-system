import { useQuery } from "@tanstack/react-query";
import { Search, Bell } from "lucide-react";
import { Button, Input, Card, StatCard, Table, Badge } from "@/components/ui";
import { tradingApi, strategiesApi, brokersApi } from "@/lib/api";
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

export default function DashboardPage() {
  useMarketData(["NIFTY"]);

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

  const orders: Order[] = ordersRes?.data ?? [];
  const positions: Position[] = positionsRes?.data ?? [];
  const strategies: Strategy[] = strategiesRes?.data ?? [];
  const brokers: BrokerStatus[] = brokersRes?.data ?? [];

  const totalPnl = positions.reduce((sum, p) => sum + (p.pnl ?? 0), 0);
  const openPositionsCount = positions.length;
  const activeStrategiesCount = strategies.filter((s) => s.enabled).length;
  const connectedBrokersCount = brokers.filter((b) => b.connected).length;

  const recentOrders = orders.slice(0, 10);
  const pnlDelta = totalPnl >= 0 ? `+${totalPnl.toFixed(2)}` : totalPnl.toFixed(2);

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
              placeholder="Search symbols..."
              className="pl-9"
              readOnly
              aria-label="Search symbols"
            />
          </div>
          <Button variant="ghost" size="sm" aria-label="Notifications">
            <Bell className="h-5 w-5" />
          </Button>
        </div>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Total P&L"
          value={`₹${totalPnl.toFixed(2)}`}
          delta={pnlDelta}
          deltaType={totalPnl >= 0 ? "up" : "down"}
        />
        <StatCard label="Open Positions" value={openPositionsCount} />
        <StatCard label="Active Strategies" value={activeStrategiesCount} />
        <StatCard label="Connected Brokers" value={connectedBrokersCount} />
      </div>

      {/* Chart + Watchlist */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_320px]">
        <div className="space-y-4">
          <Card title="Live Chart: NIFTY">
            <CandlestickChart symbol="NIFTY" height={450} />
          </Card>
          <Card title="Volume">
            <VolumeChart symbol="NIFTY" height={150} />
          </Card>
        </div>
        <WatchlistPanel />
      </div>

        {/* Recent Orders */}
      {/* Recent Orders */}
      <Card title="Recent Orders">
        <Table
          columns={orderColumns}
          data={recentOrders}
          emptyMessage="No recent orders"
        />
      </Card>
    </div>
  );
}
