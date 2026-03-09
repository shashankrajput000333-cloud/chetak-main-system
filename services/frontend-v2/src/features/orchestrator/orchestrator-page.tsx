import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  Play,
  Square,
  Pause,
  Cog,
  AlertTriangle,
  Server,
} from "lucide-react";
import { orchestratorApi } from "@/api/endpoints/orchestrator";
import type { OrchestratorSession } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/feedback/empty-state";

/** Map session state to a Badge variant + label. */
function stateDisplay(state: string): {
  label: string;
  className: string;
} {
  switch (state) {
    case "running":
    case "deployed":
    case "active":
      return { label: "Deployed", className: "bg-[var(--color-profit)] text-white" };
    case "paused":
      return { label: "Paused", className: "bg-yellow-500 text-black" };
    case "stopped":
    case "undeployed":
      return { label: "Undeployed", className: "bg-[var(--color-text-muted)] text-white" };
    case "error":
      return { label: "Error", className: "bg-[var(--color-loss)] text-white" };
    default:
      return { label: state, className: "bg-[var(--color-text-muted)] text-white" };
  }
}

function SessionCard({
  session,
  onUndeploy,
  onPause,
  onResume,
  isPending,
}: {
  session: OrchestratorSession;
  onUndeploy: (id: string) => void;
  onPause: (id: string) => void;
  onResume: (id: string) => void;
  isPending: boolean;
}) {
  const display = stateDisplay(session.state);
  const isRunning = ["running", "deployed", "active"].includes(session.state);
  const isPaused = session.state === "paused";

  return (
    <Card className="border-[var(--color-border)] bg-[var(--color-surface-1)]">
      <CardContent className="p-4 space-y-3">
        {/* Header row: strategy name + badge */}
        <div className="flex items-center justify-between">
          <div className="space-y-0.5">
            <p className="text-sm font-medium text-[var(--color-text-primary)]">
              {session.strategy_id}
            </p>
            {session.broker && (
              <p className="text-xs text-[var(--color-text-muted)]">
                Broker: {session.broker}
              </p>
            )}
          </div>
          <Badge className={display.className}>{display.label}</Badge>
        </div>

        {/* Symbols */}
        {session.symbols.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {session.symbols.map((sym) => (
              <Badge key={sym} variant="outline" className="text-[10px]">
                {sym}
              </Badge>
            ))}
          </div>
        )}

        {/* Session ID */}
        <p className="text-[10px] text-[var(--color-text-muted)] font-mono truncate">
          Session: {session.session_id}
        </p>

        {/* Actions */}
        <div className="flex gap-2">
          {isRunning && (
            <>
              <Button
                variant="outline"
                size="sm"
                disabled={isPending}
                onClick={() => onPause(session.strategy_id)}
              >
                <Pause size={14} />
                Pause
              </Button>
              <Button
                variant="destructive"
                size="sm"
                disabled={isPending}
                onClick={() => onUndeploy(session.strategy_id)}
              >
                <Square size={14} />
                Undeploy
              </Button>
            </>
          )}
          {isPaused && (
            <>
              <Button
                size="sm"
                disabled={isPending}
                onClick={() => onResume(session.strategy_id)}
              >
                <Play size={14} />
                Resume
              </Button>
              <Button
                variant="destructive"
                size="sm"
                disabled={isPending}
                onClick={() => onUndeploy(session.strategy_id)}
              >
                <Square size={14} />
                Undeploy
              </Button>
            </>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

export default function OrchestratorPage() {
  const queryClient = useQueryClient();

  const {
    data: status,
    isLoading,
    isError,
  } = useQuery({
    queryKey: ["orchestrator-status"],
    queryFn: () => orchestratorApi.getStatus().then((r) => r.data),
    refetchInterval: 5000,
  });

  const undeployMutation = useMutation({
    mutationFn: (strategyId: string) => orchestratorApi.undeploy(strategyId),
    onSuccess: (_data, strategyId) => {
      queryClient.invalidateQueries({ queryKey: ["orchestrator-status"] });
      toast.success(`Strategy ${strategyId} undeployed`);
    },
    onError: (_err, strategyId) => {
      toast.error(`Failed to undeploy ${strategyId}`);
    },
  });

  const pauseMutation = useMutation({
    mutationFn: (strategyId: string) => orchestratorApi.pause(strategyId),
    onSuccess: (_data, strategyId) => {
      queryClient.invalidateQueries({ queryKey: ["orchestrator-status"] });
      toast.success(`Strategy ${strategyId} paused`);
    },
    onError: (_err, strategyId) => {
      toast.error(`Failed to pause ${strategyId}`);
    },
  });

  const resumeMutation = useMutation({
    mutationFn: (strategyId: string) => orchestratorApi.resume(strategyId),
    onSuccess: (_data, strategyId) => {
      queryClient.invalidateQueries({ queryKey: ["orchestrator-status"] });
      toast.success(`Strategy ${strategyId} resumed`);
    },
    onError: (_err, strategyId) => {
      toast.error(`Failed to resume ${strategyId}`);
    },
  });

  const isPending =
    undeployMutation.isPending ||
    pauseMutation.isPending ||
    resumeMutation.isPending;

  const sessions = status?.sessions ?? [];
  const activeSessions = status?.active_sessions ?? 0;
  const totalSessions = status?.total_sessions ?? 0;
  const conflicts = status?.conflicts ?? [];

  return (
    <div className="p-4 space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
          Orchestrator
        </h1>
        <div className="flex items-center gap-2 text-xs text-[var(--color-text-muted)]">
          <Cog size={14} />
          System Control
        </div>
      </div>

      {/* System Status Card */}
      <Card className="border-[var(--color-border)] bg-[var(--color-surface-1)]">
        <CardHeader className="py-3">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <Server size={16} />
            System Status
          </CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="space-y-2">
              <Skeleton className="h-6 w-48" />
              <Skeleton className="h-4 w-32" />
            </div>
          ) : isError ? (
            <div className="flex items-center gap-2 text-sm text-[var(--color-loss)]">
              <AlertTriangle size={16} />
              Failed to fetch orchestrator status
            </div>
          ) : (
            <div className="flex items-center gap-6 text-sm">
              <div>
                <span className="text-[var(--color-text-secondary)]">Active Sessions: </span>
                <strong className="text-[var(--color-profit)]">{activeSessions}</strong>
              </div>
              <div>
                <span className="text-[var(--color-text-secondary)]">Total Sessions: </span>
                <strong className="text-[var(--color-text-primary)]">{totalSessions}</strong>
              </div>
              {conflicts.length > 0 && (
                <div className="flex items-center gap-1 text-[var(--color-loss)]">
                  <AlertTriangle size={14} />
                  {conflicts.length} conflict{conflicts.length !== 1 ? "s" : ""}
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Conflicts Banner */}
      {conflicts.length > 0 && (
        <div className="rounded-lg border border-[var(--color-loss)]/30 bg-[var(--color-loss)]/10 p-3">
          <div className="flex items-center gap-2 mb-2">
            <AlertTriangle size={14} className="text-[var(--color-loss)]" />
            <span className="text-sm font-medium text-[var(--color-loss)]">Conflicts</span>
          </div>
          <ul className="list-disc list-inside text-xs text-[var(--color-text-secondary)] space-y-0.5">
            {conflicts.map((c, i) => (
              <li key={i}>{c}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Sessions Grid */}
      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-[160px] rounded-xl" />
          ))}
        </div>
      ) : sessions.length === 0 ? (
        <EmptyState
          icon={<Server size={32} />}
          title="No active sessions"
          description="Deploy strategies from the Strategies page to see them here."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {sessions.map((session) => (
            <SessionCard
              key={session.session_id}
              session={session}
              onUndeploy={(id) => undeployMutation.mutate(id)}
              onPause={(id) => pauseMutation.mutate(id)}
              onResume={(id) => resumeMutation.mutate(id)}
              isPending={isPending}
            />
          ))}
        </div>
      )}
    </div>
  );
}