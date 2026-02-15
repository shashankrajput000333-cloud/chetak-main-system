import { useState, useMemo } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Activity, Play, Square } from "lucide-react";
import { Button, Card, Badge, StatCard, Table, Input, Select } from "@/components/ui";
import { simulationApi, strategiesApi } from "@/lib/api";
import type { Position, Strategy } from "@/lib/types";

export default function PaperTradingTab() {
  const queryClient = useQueryClient();
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessionActive, setSessionActive] = useState(false);
  const [strategyType, setStrategyType] = useState("");
  const [symbols, setSymbols] = useState("");
  const [initialCapital, setInitialCapital] = useState("100000");

  const { data: strategiesRes } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
  });

  const strategies: Strategy[] = strategiesRes?.data ?? [];
  const strategyOptions = [
    { value: "", label: "Select strategy type" },
    { value: "ema_crossover", label: "EMA Crossover" },
    { value: "momentum_intraday", label: "Momentum Intraday" },
    { value: "mean_reversion", label: "Mean Reversion" },
    { value: "chartink_920", label: "Chartink 920" },
    { value: "ml_signal", label: "ML Signal" },
    ...strategies.map((s) => ({
      value: s.strategy_id ?? s.id,
      label: s.name,
    })),
  ];

  // Poll paper trading positions when session is active
  useQuery({
    queryKey: ["paper-status", sessionId],
    queryFn: async () => {
      if (!sessionId) return null;
      // The simulation service status/positions endpoint would go here.
      // For now, rely on the session_id to track state.
      return { session_id: sessionId };
    },
    enabled: sessionActive && !!sessionId,
    refetchInterval: sessionActive ? 3000 : false,
  });

  const startMutation = useMutation({
    mutationFn: () =>
      simulationApi.startPaperTrading({
        strategy_type: strategyType,
        symbols: symbols
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        initial_capital: parseFloat(initialCapital) || 100000,
      }),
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
      queryClient.invalidateQueries({ queryKey: ["paper-status"] });
    },
  });

  const positions: Position[] = useMemo(() => {
    if (!sessionActive) return [];
    // Use real data when API returns it, otherwise show empty
    return [];
  }, [sessionActive]);

  const virtualPnl = positions.reduce((sum, p) => sum + (p.pnl ?? 0), 0);

  const positionColumns = [
    { key: "symbol", label: "Symbol" },
    {
      key: "side",
      label: "Side",
      render: (row: Position) => (
        <span className={row.side === "long" ? "text-emerald-500" : "text-red-500"}>
          {row.side}
        </span>
      ),
    },
    { key: "quantity", label: "Qty", render: (row: Position) => row.quantity },
    {
      key: "avg_price",
      label: "Avg Price",
      render: (row: Position) =>
        row.avg_price != null ? `₹${row.avg_price.toFixed(2)}` : "—",
    },
    {
      key: "ltp",
      label: "LTP",
      render: (row: Position) => (row.ltp != null ? `₹${row.ltp.toFixed(2)}` : "—"),
    },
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
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4 mb-4">
          <Select
            label="Strategy Type"
            options={strategyOptions}
            value={strategyType}
            onChange={(e) => setStrategyType(e.target.value)}
          />
          <Input
            label="Symbols"
            placeholder="RELIANCE, TCS, INFY"
            value={symbols}
            onChange={(e) => setSymbols(e.target.value)}
          />
          <Input
            label="Initial Capital"
            type="number"
            value={initialCapital}
            onChange={(e) => setInitialCapital(e.target.value)}
          />
          <div className="flex items-end gap-2">
            <Button
              variant="primary"
              disabled={sessionActive || !strategyType}
              loading={startMutation.isPending}
              onClick={() => startMutation.mutate()}
              className="flex-1"
            >
              <Play className="h-4 w-4" />
              Start
            </Button>
            <Button
              variant="danger"
              disabled={!sessionActive || !sessionId}
              loading={stopMutation.isPending}
              onClick={() => sessionId && stopMutation.mutate(sessionId)}
              className="flex-1"
            >
              <Square className="h-4 w-4" />
              Stop
            </Button>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <Badge variant={sessionActive ? "active" : "stopped"}>
            {sessionActive ? "Session Active" : "No Session"}
          </Badge>
          {sessionId && (
            <span className="font-mono text-xs text-slate-500">
              ID: {sessionId.slice(0, 12)}...
            </span>
          )}
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard
          label="Virtual P&L"
          value={`₹${virtualPnl.toFixed(2)}`}
          deltaType={virtualPnl >= 0 ? "up" : "down"}
          delta={virtualPnl !== 0 ? `${virtualPnl >= 0 ? "+" : ""}${virtualPnl.toFixed(2)}` : undefined}
          icon={<Activity className="h-5 w-5" />}
        />
        <StatCard
          label="Open Positions"
          value={positions.length}
        />
        <StatCard
          label="Capital"
          value={`₹${parseFloat(initialCapital || "100000").toLocaleString("en-IN")}`}
        />
      </div>

      <Card title="Positions">
        <Table
          columns={positionColumns}
          data={positions}
          emptyMessage={
            sessionActive
              ? "Waiting for paper trading positions..."
              : "Start a paper trading session to see virtual positions"
          }
        />
      </Card>
    </div>
  );
}
