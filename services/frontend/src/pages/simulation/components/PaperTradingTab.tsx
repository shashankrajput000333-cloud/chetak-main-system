import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Activity, Play, Square } from "lucide-react";
import { Button, Card, Badge, StatCard, Table } from "@/components/ui";
import { simulationApi } from "@/lib/api";
import type { Position } from "@/lib/types";

export default function PaperTradingTab() {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessionActive, setSessionActive] = useState(false);
  const [virtualPnl] = useState(0);

  const startMutation = useMutation({
    mutationFn: () => simulationApi.startPaperTrading({}),
    onSuccess: (res) => {
      const id = res?.data?.session_id;
      if (id) {
        setSessionId(id);
        setSessionActive(true);
      }
    },
  });

  const stopMutation = useMutation({
    mutationFn: (sid: string) => simulationApi.stopPaperTrading(sid),
    onSuccess: () => {
      setSessionActive(false);
      setSessionId(null);
    },
  });

  const mockPositions: Position[] = sessionActive
    ? [
        { symbol: "RELIANCE", side: "long", quantity: 10, avg_price: 2450.5, ltp: 2480, pnl: 295, pnl_percent: 1.2 },
        { symbol: "TCS", side: "long", quantity: 5, avg_price: 3650, ltp: 3680, pnl: 150, pnl_percent: 0.82 },
      ]
    : [];

  const positionColumns = [
    { key: "symbol", label: "Symbol" },
    { key: "side", label: "Side", render: (row: Position) => row.side },
    { key: "quantity", label: "Qty", render: (row: Position) => row.quantity },
    {
      key: "avg_price",
      label: "Avg Price",
      render: (row: Position) =>
        row.avg_price != null ? row.avg_price.toFixed(2) : "—",
    },
    { key: "ltp", label: "LTP", render: (row: Position) => row.ltp?.toFixed(2) ?? "—" },
    {
      key: "pnl",
      label: "P&L",
      render: (row: Position) => (
        <span className={row.pnl && row.pnl >= 0 ? "text-emerald-500" : "text-red-500"}>
          {row.pnl != null ? `₹${row.pnl.toFixed(2)}` : "—"}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <Card title="Session Control">
        <div className="flex flex-wrap items-center gap-4">
          <Button
            variant="primary"
            disabled={sessionActive}
            loading={startMutation.isPending}
            onClick={() => startMutation.mutate()}
          >
            <Play className="h-4 w-4" />
            Start Session
          </Button>
          <Button
            variant="danger"
            disabled={!sessionActive || !sessionId}
            loading={stopMutation.isPending}
            onClick={() => sessionId && stopMutation.mutate(sessionId)}
          >
            <Square className="h-4 w-4" />
            Stop Session
          </Button>
          <Badge variant={sessionActive ? "active" : "stopped"}>
            {sessionActive ? "Active" : "Stopped"}
          </Badge>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <StatCard
          label="Virtual P&L"
          value={`₹${virtualPnl.toFixed(2)}`}
          icon={<Activity className="h-5 w-5" />}
        />
      </div>

      <Card title="Positions">
        <Table
          columns={positionColumns}
          data={mockPositions}
          emptyMessage="No positions. Start a paper trading session to see live positions."
        />
      </Card>
    </div>
  );
}
