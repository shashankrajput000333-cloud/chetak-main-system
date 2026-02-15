import { useState, useCallback } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { orchestratorApi } from "@/lib/api";
import type {
  OrchestratorSession,
  SubscriptionMapping,
  ConflictLog,
} from "@/lib/types";
import { Card, Badge, Table, Button } from "@/components/ui";
import type { BadgeVariant } from "@/components/ui";
import { Radio, Link2, AlertTriangle, Pause, Play, Square } from "lucide-react";
import PinChallenge from "@/components/forms/PinChallenge";

function mapStateBadge(state: string): BadgeVariant {
  const s = state?.toLowerCase() ?? "";
  if (s === "active" || s === "running") return "active";
  if (s === "paused") return "paused";
  if (s === "stopped" || s === "stopping") return "stopped";
  if (s === "error") return "error";
  if (s === "deploying" || s === "pending") return "pending";
  return "info";
}

function formatUptime(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return `${h}h ${m}m`;
}

export default function OrchestratorPage() {
  const queryClient = useQueryClient();

  // PIN challenge
  const [pinOpen, setPinOpen] = useState(false);
  const [pinAction, setPinAction] = useState<{
    type: "undeploy";
    strategyId: string;
  } | null>(null);

  const { data: statusRes } = useQuery({
    queryKey: ["orchestrator-status"],
    queryFn: () => orchestratorApi.status(),
    refetchInterval: 5000,
  });

  const sessions: OrchestratorSession[] = statusRes?.data?.sessions ?? [];
  const subscriptions: SubscriptionMapping[] =
    statusRes?.data?.subscriptions ?? [];
  const conflicts: ConflictLog[] = statusRes?.data?.conflicts ?? [];

  const pauseMutation = useMutation({
    mutationFn: (sid: string) => orchestratorApi.pause(sid),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["orchestrator-status"] }),
  });

  const resumeMutation = useMutation({
    mutationFn: (sid: string) => orchestratorApi.resume(sid),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["orchestrator-status"] }),
  });

  const undeployMutation = useMutation({
    mutationFn: ({ id, pin }: { id: string; pin: string }) =>
      orchestratorApi.undeploy(id, pin),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["orchestrator-status"] }),
  });

  const requestUndeployPin = useCallback((strategyId: string) => {
    setPinAction({ type: "undeploy", strategyId });
    setPinOpen(true);
  }, []);

  const handlePinSubmit = useCallback(
    (pin: string) => {
      setPinOpen(false);
      if (pinAction?.type === "undeploy") {
        undeployMutation.mutate({ id: pinAction.strategyId, pin });
      }
      setPinAction(null);
    },
    [pinAction, undeployMutation],
  );

  const sessionColumns = [
    {
      key: "strategy_id",
      label: "Strategy",
      render: (r: OrchestratorSession) => (
        <span className="font-medium text-slate-200">{r.strategy_id}</span>
      ),
    },
    {
      key: "session_id",
      label: "Session",
      render: (r: OrchestratorSession) => (
        <span className="font-mono-price text-xs text-slate-400">
          {r.session_id?.slice(0, 8)}
        </span>
      ),
    },
    {
      key: "state",
      label: "State",
      render: (r: OrchestratorSession) => (
        <Badge variant={mapStateBadge(r.state)}>{r.state}</Badge>
      ),
    },
    {
      key: "symbols",
      label: "Symbols",
      render: (r: OrchestratorSession) => r.symbols?.join(", ") ?? "—",
    },
    {
      key: "broker",
      label: "Broker",
      render: (r: OrchestratorSession) => r.broker ?? "—",
    },
    {
      key: "uptime",
      label: "Uptime",
      render: (r: OrchestratorSession) =>
        formatUptime(r.uptime_seconds ?? 0),
    },
    {
      key: "actions",
      label: "Actions",
      render: (r: OrchestratorSession) => {
        const state = r.state?.toLowerCase() ?? "";
        return (
          <div className="flex items-center gap-1">
            {state === "active" && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => pauseMutation.mutate(r.strategy_id)}
                disabled={pauseMutation.isPending}
                title="Pause"
              >
                <Pause className="h-3.5 w-3.5" />
              </Button>
            )}
            {state === "paused" && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => resumeMutation.mutate(r.strategy_id)}
                disabled={resumeMutation.isPending}
                title="Resume"
              >
                <Play className="h-3.5 w-3.5 text-emerald-400" />
              </Button>
            )}
            {(state === "active" || state === "paused") && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => requestUndeployPin(r.strategy_id)}
                disabled={undeployMutation.isPending}
                title="Undeploy"
              >
                <Square className="h-3.5 w-3.5 text-red-400" />
              </Button>
            )}
          </div>
        );
      },
    },
  ];

  const conflictColumns = [
    {
      key: "symbol",
      label: "Symbol",
      render: (r: ConflictLog) => r.symbol,
    },
    {
      key: "strategies",
      label: "Strategies",
      render: (r: ConflictLog) => r.strategies?.join(", ") ?? "—",
    },
    {
      key: "resolution",
      label: "Resolution",
      render: (r: ConflictLog) => r.resolution,
    },
    {
      key: "resolved_at",
      label: "Time",
      render: (r: ConflictLog) => {
        if (!r.resolved_at) return "—";
        try {
          return new Date(r.resolved_at).toLocaleTimeString("en-IN");
        } catch {
          return "—";
        }
      },
    },
  ];

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-slate-100">
        Orchestrator Status
      </h1>

      {/* Live Sessions */}
      <Card
        title="Live Sessions"
        actions={
          <div className="flex items-center gap-2 text-sm text-slate-400">
            <Radio className="h-4 w-4 text-emerald-500 animate-pulse" />
            {sessions.length} active
          </div>
        }
      >
        <Table
          columns={sessionColumns}
          data={sessions}
          emptyMessage="No active sessions"
        />
      </Card>

      {/* Subscription Overview */}
      <Card
        title="Subscriptions"
        actions={
          <span className="text-sm text-slate-400">
            <Link2 className="mr-1 inline h-4 w-4" />
            {subscriptions.length} symbols
          </span>
        }
      >
        {subscriptions.length === 0 ? (
          <p className="text-sm text-slate-400">No active subscriptions</p>
        ) : (
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {subscriptions.map((sub) => (
              <div
                key={sub.symbol}
                className="flex items-center justify-between rounded-lg border border-slate-700/50 bg-surface-900 px-4 py-2"
              >
                <span className="font-medium text-slate-200">
                  {sub.symbol}
                </span>
                <div className="flex gap-1">
                  {sub.strategies.map((s) => (
                    <Badge key={s} variant="info">
                      {s}
                    </Badge>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Conflict Log */}
      <Card
        title="Conflict Log"
        actions={
          <span className="text-sm text-slate-400">
            <AlertTriangle className="mr-1 inline h-4 w-4 text-amber-500" />
            {conflicts.length} conflicts
          </span>
        }
      >
        <Table
          columns={conflictColumns}
          data={conflicts}
          emptyMessage="No conflicts recorded"
        />
      </Card>

      <PinChallenge
        open={pinOpen}
        onClose={() => { setPinOpen(false); setPinAction(null); }}
        onSubmit={handlePinSubmit}
        title="Enter Trading PIN to Undeploy"
        length={4}
      />
    </div>
  );
}
