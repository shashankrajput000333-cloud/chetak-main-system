import { useParams, useNavigate } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { strategiesApi, orchestratorApi, tradingApi } from "@/lib/api";
import type { Strategy, Position } from "@/lib/types";
import { Button, Card, Badge, Table } from "@/components/ui";
import { ArrowLeft, Play, Square, Pause } from "lucide-react";

export default function StrategyDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const { data: strategyRes, isLoading } = useQuery({
    queryKey: ["strategy", id],
    queryFn: () => strategiesApi.get(id!),
    enabled: !!id,
  });

  const { data: positionsRes } = useQuery({
    queryKey: ["positions"],
    queryFn: () => tradingApi.listPositions(),
  });

  const deployMutation = useMutation({
    mutationFn: () =>
      orchestratorApi.deploy({ strategy_id: id! }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["strategy", id] });
      queryClient.invalidateQueries({ queryKey: ["strategies"] });
    },
  });

  const undeployMutation = useMutation({
    mutationFn: () => orchestratorApi.undeploy(id!),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["strategy", id] });
      queryClient.invalidateQueries({ queryKey: ["strategies"] });
    },
  });

  const pauseMutation = useMutation({
    mutationFn: () => orchestratorApi.pause(id!),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["strategy", id] });
      queryClient.invalidateQueries({ queryKey: ["strategies"] });
    },
  });

  const strategy: Strategy | null = strategyRes?.data ?? null;
  const positions: Position[] = positionsRes?.data ?? [];

  const strategyPositions = strategy
    ? positions.filter(
        (p) =>
          Array.isArray(strategy.symbols) &&
          strategy.symbols.includes(p.symbol)
      )
    : [];

  if (!id) {
    return (
      <div className="p-6">
        <p className="text-red-500">Invalid strategy ID</p>
        <Button variant="secondary" onClick={() => navigate("/strategies")}>
          Back to Strategies
        </Button>
      </div>
    );
  }

  if (isLoading || !strategy) {
    return (
      <div className="min-h-screen bg-surface-900 p-6">
        <p className="text-slate-400">
          {isLoading ? "Loading…" : "Strategy not found"}
        </p>
        <Button
          variant="secondary"
          className="mt-4"
          onClick={() => navigate("/strategies")}
        >
          <ArrowLeft className="h-4 w-4" aria-hidden />
          Back to Strategies
        </Button>
      </div>
    );
  }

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
      key: "avg_price",
      label: "Avg Entry",
      render: (r: Position) => (
        <span className="font-mono-price">{r.avg_price}</span>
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
  ];

  return (
    <div className="min-h-screen bg-surface-900">
      <header className="flex items-center justify-between border-b border-slate-700/50 px-6 py-4">
        <div className="flex items-center gap-4">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate("/strategies")}
            aria-label="Back"
          >
            <ArrowLeft className="h-5 w-5" />
          </Button>
          <h1 className="text-xl font-semibold text-slate-100">{strategy.name}</h1>
          <Badge variant={strategy.enabled ? "active" : "stopped"}>
            {strategy.enabled ? "Active" : "Stopped"}
          </Badge>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="primary"
            size="sm"
            onClick={() => deployMutation.mutate()}
            loading={deployMutation.isPending}
          >
            <Play className="h-4 w-4" aria-hidden />
            Deploy
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => pauseMutation.mutate()}
            loading={pauseMutation.isPending}
          >
            <Pause className="h-4 w-4" aria-hidden />
            Pause
          </Button>
          <Button
            variant="danger"
            size="sm"
            onClick={() => undeployMutation.mutate()}
            loading={undeployMutation.isPending}
          >
            <Square className="h-4 w-4" aria-hidden />
            Undeploy
          </Button>
        </div>
      </header>

      <main className="p-6 space-y-6">
        <Card title="Config">
          <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <dt className="text-xs font-medium uppercase text-slate-400">
                Type
              </dt>
              <dd className="mt-0.5 text-slate-200 capitalize">
                {strategy.strategy_type?.replace(/_/g, " ") ?? "—"}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium uppercase text-slate-400">
                Symbols
              </dt>
              <dd className="mt-0.5 text-slate-200">
                {Array.isArray(strategy.symbols)
                  ? strategy.symbols.join(", ")
                  : "—"}
              </dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-xs font-medium uppercase text-slate-400">
                Parameters
              </dt>
              <dd className="mt-0.5">
                <pre className="overflow-x-auto rounded-lg bg-surface-700/50 p-3 text-sm text-slate-300">
                  {JSON.stringify(strategy.params ?? {}, null, 2)}
                </pre>
              </dd>
            </div>
          </dl>
        </Card>

        <Card title="P&L">
          <div className="flex h-32 items-center justify-center rounded-lg bg-surface-700/30 text-slate-500">
            Chart placeholder — connect to analytics when available
          </div>
        </Card>

        <Card title="Active Positions">
          <Table
            columns={positionColumns}
            data={strategyPositions}
            emptyMessage="No active positions for this strategy"
          />
        </Card>

        <Card title="Signal Log">
          <div className="flex h-24 items-center justify-center rounded-lg bg-surface-700/30 text-slate-500">
            Signal log placeholder — connect when available
          </div>
        </Card>
      </main>
    </div>
  );
}
