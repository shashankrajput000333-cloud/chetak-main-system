import { useState, useCallback } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { orchestratorApi } from "@/lib/api";
import type {
  OrchestratorSession,
  SubscriptionMapping,
  ConflictLog,
} from "@/lib/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Radio, Link2, AlertTriangle, Pause, Play, Square } from "lucide-react";
import PinChallenge from "@/components/forms/PinChallenge";

function mapStateBadge(state: string): "default" | "secondary" | "destructive" | "outline" {
  const s = state?.toLowerCase() ?? "";
  if (s === "active" || s === "running") return "default";
  if (s === "paused" || s === "deploying" || s === "pending") return "secondary";
  if (s === "stopped" || s === "stopping" || s === "error") return "destructive";
  return "outline";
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
  const [pinOpen, setPinOpen] = useState(false);
  const [pinAction, setPinAction] = useState<{ type: "undeploy"; strategyId: string } | null>(null);

  const { data: statusRes } = useQuery({
    queryKey: ["orchestrator-status"],
    queryFn: () => orchestratorApi.status(),
    refetchInterval: 5000,
  });

  const sessions: OrchestratorSession[] = statusRes?.data?.sessions ?? [];
  const subscriptions: SubscriptionMapping[] = statusRes?.data?.subscriptions ?? [];
  const conflicts: ConflictLog[] = statusRes?.data?.conflicts ?? [];

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["orchestrator-status"] });

  const pauseMutation = useMutation({ mutationFn: (sid: string) => orchestratorApi.pause(sid), onSuccess: invalidate });
  const resumeMutation = useMutation({ mutationFn: (sid: string) => orchestratorApi.resume(sid), onSuccess: invalidate });
  const undeployMutation = useMutation({
    mutationFn: ({ id, pin }: { id: string; pin: string }) => orchestratorApi.undeploy(id, pin),
    onSuccess: invalidate,
  });

  const requestUndeployPin = useCallback((strategyId: string) => {
    setPinAction({ type: "undeploy", strategyId });
    setPinOpen(true);
  }, []);

  const handlePinSubmit = useCallback(
    (pin: string) => {
      setPinOpen(false);
      if (pinAction?.type === "undeploy") undeployMutation.mutate({ id: pinAction.strategyId, pin });
      setPinAction(null);
    },
    [pinAction, undeployMutation],
  );

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Orchestrator Status</h1>

      {/* Sessions */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="text-sm font-medium">Live Sessions</CardTitle>
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Radio className="h-4 w-4 animate-pulse text-profit" />
            {sessions.length} active
          </div>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Strategy</TableHead>
                <TableHead>Session</TableHead>
                <TableHead>State</TableHead>
                <TableHead>Symbols</TableHead>
                <TableHead>Broker</TableHead>
                <TableHead>Uptime</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {sessions.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={7} className="py-8 text-center text-muted-foreground">
                    No active sessions
                  </TableCell>
                </TableRow>
              ) : sessions.map((s) => {
                const state = s.state?.toLowerCase() ?? "";
                return (
                  <TableRow key={s.strategy_id}>
                    <TableCell className="font-medium">{s.strategy_id}</TableCell>
                    <TableCell className="font-mono text-xs text-muted-foreground">{s.session_id?.slice(0, 8)}</TableCell>
                    <TableCell><Badge variant={mapStateBadge(s.state)}>{s.state}</Badge></TableCell>
                    <TableCell className="text-sm">{s.symbols?.join(", ") ?? "—"}</TableCell>
                    <TableCell className="text-sm">{s.broker ?? "—"}</TableCell>
                    <TableCell className="font-mono text-sm">{formatUptime(s.uptime_seconds ?? 0)}</TableCell>
                    <TableCell className="text-right">
                      <div className="flex items-center justify-end gap-1">
                        {state === "active" && (
                          <Button variant="ghost" size="icon" onClick={() => pauseMutation.mutate(s.strategy_id)} disabled={pauseMutation.isPending} title="Pause">
                            <Pause className="h-3.5 w-3.5" />
                          </Button>
                        )}
                        {state === "paused" && (
                          <Button variant="ghost" size="icon" onClick={() => resumeMutation.mutate(s.strategy_id)} disabled={resumeMutation.isPending} title="Resume">
                            <Play className="h-3.5 w-3.5 text-profit" />
                          </Button>
                        )}
                        {(state === "active" || state === "paused") && (
                          <Button variant="ghost" size="icon" onClick={() => requestUndeployPin(s.strategy_id)} disabled={undeployMutation.isPending} title="Undeploy">
                            <Square className="h-3.5 w-3.5 text-loss" />
                          </Button>
                        )}
                      </div>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* Subscriptions */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="text-sm font-medium">Subscriptions</CardTitle>
          <span className="flex items-center gap-1 text-sm text-muted-foreground">
            <Link2 className="h-4 w-4" /> {subscriptions.length} symbols
          </span>
        </CardHeader>
        <CardContent>
          {subscriptions.length === 0 ? (
            <p className="py-4 text-center text-sm text-muted-foreground">No active subscriptions</p>
          ) : (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {subscriptions.map((sub) => (
                <div key={sub.symbol} className="flex items-center justify-between rounded-lg border px-4 py-2">
                  <span className="font-medium">{sub.symbol}</span>
                  <div className="flex gap-1">
                    {sub.strategies.map((s) => (
                      <Badge key={s} variant="secondary" className="text-xs">{s}</Badge>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Conflicts */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="text-sm font-medium">Conflict Log</CardTitle>
          <span className="flex items-center gap-1 text-sm text-muted-foreground">
            <AlertTriangle className="h-4 w-4 text-amber-400" /> {conflicts.length} conflicts
          </span>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Symbol</TableHead>
                <TableHead>Strategies</TableHead>
                <TableHead>Resolution</TableHead>
                <TableHead>Time</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {conflicts.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={4} className="py-8 text-center text-muted-foreground">No conflicts recorded</TableCell>
                </TableRow>
              ) : conflicts.map((c, i) => (
                <TableRow key={i}>
                  <TableCell className="font-medium">{c.symbol}</TableCell>
                  <TableCell className="text-sm">{c.strategies?.join(", ") ?? "—"}</TableCell>
                  <TableCell className="text-sm">{c.resolution}</TableCell>
                  <TableCell className="text-sm text-muted-foreground">
                    {c.resolved_at ? new Date(c.resolved_at).toLocaleTimeString("en-IN") : "—"}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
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
