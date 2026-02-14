import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { strategiesApi } from "@/lib/api";
import type { Strategy } from "@/lib/types";
import { Button, Card, Badge, Table } from "@/components/ui";
import { Plus, Pencil, Trash2 } from "lucide-react";
import CreateStrategyModal from "./components/CreateStrategyModal";
import type { BadgeVariant } from "@/components/ui";

function mapStatusToBadge(enabled: boolean): BadgeVariant {
  return enabled ? "active" : "stopped";
}

function formatPnl(pnl?: number): { text: string; className: string } {
  if (pnl == null) return { text: "—", className: "text-slate-400" };
  const n = Number(pnl);
  if (Number.isNaN(n)) return { text: "—", className: "text-slate-400" };
  const formatted = n >= 0 ? `+${n.toFixed(2)}` : n.toFixed(2);
  return {
    text: formatted,
    className: n >= 0 ? "text-emerald-500" : "text-red-500",
  };
}

export default function StrategiesPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [createModalOpen, setCreateModalOpen] = useState(false);

  const { data: strategiesRes, isLoading } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => strategiesApi.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["strategies"] });
    },
  });

  const strategies: Strategy[] = strategiesRes?.data ?? [];

  const columns = [
    {
      key: "name",
      label: "Name",
      render: (row: Strategy) => (
        <button
          type="button"
          onClick={() => navigate(`/strategies/${row.id}`)}
          className="text-left font-medium text-indigo-400 hover:text-indigo-300"
        >
          {row.name}
        </button>
      ),
    },
    {
      key: "strategy_type",
      label: "Type",
      render: (row: Strategy) => (
        <span className="capitalize">
          {row.type?.replace(/_/g, " ") ?? "—"}
        </span>
      ),
    },
    {
      key: "symbols",
      label: "Symbols",
      render: (row: Strategy) =>
        Array.isArray(row.symbols)
          ? row.symbols.slice(0, 3).join(", ") +
            (row.symbols.length > 3 ? "…" : "")
          : "—",
    },
    {
      key: "status",
      label: "Status",
      render: (row: Strategy) => (
        <Badge variant={mapStatusToBadge(row.enabled ?? false)}>
          {row.enabled ? "active" : "stopped"}
        </Badge>
      ),
    },
    {
      key: "pnl",
      label: "P&L",
      render: (row: Strategy) => {
        const pnl = (row.parameters as Record<string, unknown>)?.["pnl"] as
          | number
          | undefined;
        const { text, className } = formatPnl(pnl);
        return <span className={`font-mono-price ${className}`}>{text}</span>;
      },
    },
    {
      key: "actions",
      label: "Actions",
      render: (row: Strategy) => (
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => navigate(`/strategies/${row.id}`)}
            className="rounded p-1.5 text-slate-400 transition-colors hover:bg-surface-700 hover:text-slate-200"
            aria-label="Edit strategy"
          >
            <Pencil className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => {
              if (window.confirm("Delete this strategy?")) {
                deleteMutation.mutate(row.id);
              }
            }}
            className="rounded p-1.5 text-slate-400 transition-colors hover:bg-red-500/20 hover:text-red-400"
            aria-label="Delete strategy"
          >
            <Trash2 className="h-4 w-4" />
          </button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-slate-100">Strategies</h1>
        <Button onClick={() => setCreateModalOpen(true)}>
          <Plus className="h-4 w-4" aria-hidden />
          Create Strategy
        </Button>
      </div>

      <Card>
        {isLoading ? (
          <p className="py-8 text-center text-slate-400">Loading strategies…</p>
        ) : (
          <Table
            columns={columns}
            data={strategies}
            emptyMessage="No strategies yet. Create one to get started."
            onRowClick={(row) => navigate(`/strategies/${(row as Strategy).id}`)}
          />
        )}
      </Card>

      <CreateStrategyModal
        open={createModalOpen}
        onClose={() => setCreateModalOpen(false)}
      />
    </div>
  );
}
